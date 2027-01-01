"""Compare the same PostgreSQL workload in isolated, supervised and multi-queue processes."""

import contextlib
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from io import StringIO
from unittest.mock import patch

import psycopg
from runtime import BOOTSTRAP, Registry, configure, identity, permit, tls

STOP = threading.Event()
CLAIM = """
WITH due AS (
    SELECT id FROM outbox WHERE lane=%s AND state IN ('ready','running')
        AND due_at<=clock_timestamp()
    ORDER BY due_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
)
UPDATE outbox o SET state=CASE WHEN attempts<3 THEN 'running'
    WHEN EXISTS (SELECT FROM receipt r WHERE r.op=o.op AND r.lane=o.lane) THEN 'done' ELSE 'dead' END,
    attempts=least(3,attempts+1), claim=gen_random_uuid(), due_at=clock_timestamp()+interval '3 seconds',
    worker=%s, finished=CASE WHEN attempts>=3 THEN clock_timestamp() END
FROM due WHERE o.id=due.id
RETURNING o.id, o.op, o.claim, o.attempts, o.tenant::text, o.generation, o.revision, o.state
"""


def native(lane: str, host: str) -> None:
    """Exercise existing one-pass commands only in a process bound to that single role."""
    from django.core import mail
    from django.core.mail.backends.locmem import EmailBackend
    from django.core.management import call_command
    from django.db import connections

    commands = dict(
        mail="email_worker",
        push="push_worker",
        recovery="account_recovery_worker",
        consent="consent_publication_notice_worker",
        timer="daily_settlement_backup",
    )
    with (
        patch("billing.email_delivery._smtp_connection", return_value=EmailBackend()),
        patch("billing.consent_publication_notifications._smtp_connection", return_value=EmailBackend()),
    ):
        errors = StringIO()
        call_command("run_" + commands[lane], stderr=errors)
        assert not errors.getvalue(), f"{lane} reported an error"
        if lane == "mail":
            assert len(mail.outbox) == 1 and mail.outbox[0].to == ["test@" + host]
            assert "Verein " + host in mail.outbox[0].body
            assert "https://" + host + "/account/recovery/confirm/" in mail.outbox[0].body
            mail.outbox.clear()
    connections.close_all()


def step(db, ctx, c: dict) -> bool:
    lane = c["lane"]
    job = db.execute(CLAIM, (lane, c["instance"])).fetchone()
    if not job:
        return False
    key, op, claim, attempt, tenant, generation, revision, state = job
    if state != "running":
        return True
    if op == "drain":
        time.sleep(1)
    if op in ("held", "revoke"):
        db.execute("SELECT pg_advisory_xact_lock_shared(42)")  # Fixture pauses after the claim.
    # Hold a short row lock in the lab, then recheck the grant after any wait.
    # Only local stubs run here. Real provider calls need their own durable hand-off.
    with db.transaction():
        # SKIP LOCKED belongs only in CLAIM. Skipping our own row would strand it until lease expiry.
        locked = db.execute("SELECT claim FROM outbox WHERE id=%s AND state='running' FOR UPDATE", (key,)).fetchone()
        if locked != (claim,):
            return True
        valid = (tenant, generation, revision) == (c["tenant"], c["generation"], c["revision"])
        with db.cursor() as cur:
            until = permit(ctx, c, cur) if valid else 0
        if until is None:
            db.execute(
                """UPDATE outbox SET state=CASE WHEN checks>=7 THEN 'unknown' ELSE 'ready' END,
                   checks=checks+1,attempts=attempts-1,due_at=clock_timestamp()+least(8,2^checks)*interval '1 second'
                   WHERE id=%s AND claim=%s""",
                (key, claim),
            )
            return True
        if not until:
            state = "denied"
        elif op == "poison" or (op == "transient" and attempt == 1) or (op == "last-ack" and attempt < 3):
            state = "dead" if attempt >= 3 else "ready"
        elif op == "uncertain" or (op == "native-" + lane and attempt > 1):
            state = "unknown"  # No automatic resubmission to a non-idempotent provider.
        else:
            if op == "native-" + lane:
                assert c["single"]
                if not db.execute(
                    """SELECT 1 FROM outbox WHERE id=%s AND due_at>clock_timestamp()
                       AND clock_timestamp()<to_timestamp(%s)""",
                    (key, until),
                ).fetchone():
                    return True
                native(lane, c["host"])
            db.execute(
                """INSERT INTO receipt(lane,op) SELECT lane,op FROM outbox o JOIN binding b
                   USING (tenant,generation,revision) WHERE o.id=%s AND b.active AND state='running'
                   AND due_at>clock_timestamp() AND clock_timestamp()<to_timestamp(%s)
                   ON CONFLICT DO NOTHING""",
                (key, until),
            )
            state = (
                "done"
                if db.execute("SELECT 1 FROM receipt WHERE lane=%s AND op=%s", (lane, op)).fetchone()
                else "denied"
            )
    # The receiver has committed independently of the following queue acknowledgement.
    if state == "done" and ((op == "lost-ack" and attempt == 1) or (op == "last-ack" and attempt == 3)):
        os._exit(75)
    db.execute(
        """UPDATE outbox SET state=%s,finished=clock_timestamp(),
           due_at=clock_timestamp()+%s*interval '200 milliseconds' WHERE id=%s AND claim=%s""",
        (state, 2 ** (attempt - 1), key, claim),
    )
    return True


def work(configs: list[dict]) -> None:
    configure(configs[0])  # Same Django footprint. Multi-queue never switches Django's database.
    with contextlib.ExitStack() as stack:
        queues = []
        for c in configs:
            db = stack.enter_context(psycopg.connect(c["url"], autocommit=True, connect_timeout=3))
            db.execute("SET lock_timeout = '2s'")
            ctx = Registry(tls(c))
            with db.cursor() as cur:
                assert permit(ctx, c, cur)
            queues.append((db, ctx, dict(c, single=len(configs) == 1)))
        next_check = 0.0
        while not STOP.is_set():
            busy = False
            report = time.monotonic() >= next_check
            for queue in queues:
                if STOP.is_set():
                    break
                busy |= step(*queue)  # One job per round per queue.
                if report:
                    db, _, c = queue
                    db.execute(
                        """INSERT INTO heartbeat VALUES (%s,%s,clock_timestamp())
                                  ON CONFLICT (lane,worker) DO UPDATE SET checked=excluded.checked""",
                        (c["lane"], c["instance"]),
                    )
            if report:
                next_check = time.monotonic() + 0.5
            if not busy:
                STOP.wait(0.1)


def supervise(configs: list[dict]) -> None:
    """One child per uid, no sibling credentials in argv/env. Reap, back off and drain."""
    children: dict[int, subprocess.Popen[bytes]] = {}
    failures = dict.fromkeys(range(len(configs)), 0)
    retry = dict.fromkeys(failures, 0.0)
    try:
        while not STOP.wait(0.05):
            for n, c in enumerate(configs):
                child = children.get(n)
                if child is not None:
                    if child.poll() is None:
                        continue
                    print(c["lane"], "exit", child.returncode, flush=True)
                    del children[n]
                    failures[n] += 1
                    if failures[n] > 3:
                        raise RuntimeError("restart budget exceeded")
                    retry[n] = time.monotonic() + 0.2 * 2 ** (failures[n] - 1)
                if time.monotonic() >= retry[n]:
                    child = subprocess.Popen(
                        [sys.executable, "worker.py", "child"],
                        stdin=subprocess.PIPE,
                        user=11001 + n,
                        group=11001 + n,
                        extra_groups=[],
                    )
                    children[n] = child
                    assert child.stdin is not None
                    with child.stdin as pipe:
                        pipe.write(json.dumps(c).encode())
    finally:
        for child in children.values():
            child.terminate()
        for child in children.values():
            child.wait(timeout=6)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    if sys.argv[1] == "child":
        assert os.getuid() != 0
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            assert probe.connect_ex(BOOTSTRAP) != 0, "child can reconnect to the supervisor's credential channel"
        work([json.load(sys.stdin)])
    elif sys.argv[1] == "supervised":
        supervise(identity())
    else:
        work(identity())
