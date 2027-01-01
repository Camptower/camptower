"""Container side of the local lab. Only synthetic data and a tiny allowlist of HTTP paths."""

import http.client
import json
import os
import secrets
import signal
import socket
import ssl
import sys
import tempfile
import threading
import time
import uuid
from contextlib import closing
from datetime import time as clock_time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import psycopg

BOOTSTRAP = "/bootstrap.sock"
LANES = ("mail", "push", "recovery", "consent", "timer")


def identity():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(15)
        sock.connect(BOOTSTRAP)
        with sock.makefile("rb") as stream:
            return json.load(stream)


def configure(c: dict) -> None:
    import django

    os.environ.update(
        DJANGO_SETTINGS_MODULE="config.settings",
        DATABASE_URL=c["url"],
        DJANGO_DEBUG="0",
        DJANGO_SECRET_KEY=c["secret"],
        DJANGO_ALLOWED_HOSTS=c["host"],
        ACCOUNT_RECOVERY_PUBLIC_ORIGIN="https://" + c["host"],
        CAMPTOWER_EMAIL_STAGING="1",
        CAMPTOWER_EMAIL_ALLOWLIST="test@" + c["host"],
        WEB_PUSH_ENABLED="0",
        BACKUP_DIR="/tmp/backup",
    )
    django.setup()


def seed(c: dict) -> None:
    configure(c)
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.utils import timezone

    from billing.daily_settlement_backups import run_due_daily_settlement_backup, update_daily_backup_settings
    from billing.models import Camp, CampKioskAccess, EmailConfiguration, InstanceBranding, SettlementRun

    call_command("migrate", interactive=False, verbosity=0)
    call_command("bootstrap_roles")
    InstanceBranding.objects.create(pk=1, display_name="Verein " + c["host"])
    today = timezone.localdate()
    camp = Camp.objects.create(name=c["host"], year=today.year, starts_on=today, ends_on=today)
    access, _ = CampKioskAccess.objects.get_or_create(camp=camp)
    access.set_pin(c["pin"])
    access.save()
    get_user_model().objects.create_user("demo", email="test@" + c["host"], password=secrets.token_urlsafe(32))
    EmailConfiguration.objects.create(enabled=True, host="sink.invalid", from_email="from@" + c["host"])
    # Exercise the actual archive call with the same missing updater configuration as Compose.
    update_daily_backup_settings(enabled=True, run_time=clock_time.min)
    for _ in range(2):
        log = run_due_daily_settlement_backup()
        assert log is not None
        assert log.status == "failed" and "nicht konfiguriert" in log.error
    assert SettlementRun.objects.count() == 1 and camp.pk == 1
    update_daily_backup_settings(enabled=False, run_time=clock_time.min)
    print("migrated; archive failed twice as expected, one settlement run", flush=True)


def tls(c: dict, server: bool = False) -> ssl.SSLContext:
    purpose = ssl.Purpose.CLIENT_AUTH if server else ssl.Purpose.SERVER_AUTH
    ctx = ssl.create_default_context(purpose, cadata=c["ca"])
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    with tempfile.NamedTemporaryFile() as bundle:
        bundle.write(c["pem"].encode())
        bundle.flush()
        ctx.load_cert_chain(bundle.name)
    return ctx


def get(conn: http.client.HTTPSConnection, path: str, password="") -> tuple[int, bytes]:
    conn.request("GET", path, headers={"Authorization": password})
    response = conn.getresponse()
    return response.status, response.read(1024)


def request(ctx: ssl.SSLContext, dest="registry", path="/self", password="") -> tuple[int, bytes]:
    with closing(http.client.HTTPSConnection(dest, 8443, context=ctx, timeout=2)) as conn:
        return get(conn, path, password)


class Registry(threading.local):
    """Keep only the mTLS transport per thread and service identity. Never store a previous answer."""

    def __init__(self, ctx: ssl.SSLContext):
        self.conn = http.client.HTTPSConnection("registry", 8443, context=ctx, timeout=2)
        self.close_at = 0.0

    def check(self) -> tuple[int, bytes]:
        if time.monotonic() >= self.close_at:
            self.conn.close()
        while True:
            reused = self.conn.sock is not None
            if not reused:
                self.close_at = time.monotonic() + 15
            try:
                return get(self.conn, "/self")
            except (OSError, http.client.HTTPException):
                self.conn.close()
                if not reused:
                    raise  # After a stale socket, retry only the read once on a fresh connection.


def serve(c: dict) -> None:
    """Two independent services. Peer identity comes exclusively from the lab CA."""
    from django.contrib.auth.hashers import PBKDF2PasswordHasher

    db = psycopg.connect(c["url"], autocommit=True)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True
        timeout = 20

        def do_GET(self) -> None:
            peer = dict(kv for pair in self.connection.getpeercert()["subject"] for kv in pair)["commonName"]
            payload = None
            if c["role"] == "registry" and self.path == "/self":
                payload = db.execute(
                    """SELECT tenant::text, generation, revision, host, extract(epoch from until_at)::float,peer
                       FROM registry WHERE peer=%s AND active AND clock_timestamp() >= starts_at
                       AND clock_timestamp() < until_at""",
                    (peer,),
                ).fetchone()
            elif c["role"] == "portal" and self.path == "/status":
                row = db.execute("SELECT verifier FROM operators WHERE name=%s", (peer,)).fetchone()
                if row and PBKDF2PasswordHasher().verify(self.headers.get("Authorization", ""), row[0]):
                    payload = ("operator", "ok")
            data = json.dumps(payload).encode()
            self.send_response(200 if payload else 403)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args: Any) -> None:
            pass

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    ThreadingHTTPServer.request_queue_size = 64
    server = ThreadingHTTPServer(("0.0.0.0", 8443), Handler)
    server.socket = tls(c, server=True).wrap_socket(server.socket, server_side=True)
    server.serve_forever()


def permit(ctx: Registry, c: dict, cur: Any) -> float | None:
    """Fresh expiry, zero for refusal, None for unavailable. Never cache a positive grant."""
    try:
        status, data = ctx.check()
        grant = json.loads(data)
    except (OSError, http.client.HTTPException, ValueError):
        return None
    if status == 403:
        return 0
    if status != 200 or not isinstance(grant, list) or len(grant) != 6 or not isinstance(grant[4], float):
        return None
    expected = [c["tenant"], c["generation"], c["revision"], c["host"]]
    if grant[:4] != expected or grant[5] != c["role"].replace("_", "-"):
        return 0
    cur.execute(
        """SELECT tenant::text,generation,revision,host FROM binding WHERE current_database()=%s
           AND current_user=%s AND active AND clock_timestamp()<to_timestamp(%s)""",
        (c["db"], c["role"], grant[4]),
    )
    return grant[4] if cur.fetchall() == [tuple(expected)] else 0


def web():
    """Gunicorn WSGI factory. Only the test runner can reach the private Unix socket."""
    c = identity()
    if Path("/app/media/1.bin").read_bytes() != uuid.UUID(c["tenant"]).bytes:
        raise RuntimeError("wrong storage")
    configure(c)
    from django.db import connection, transaction
    from django.http import HttpResponse
    from django.urls import path

    from config.urls import urlpatterns
    from config.wsgi import application

    ctx = Registry(tls(c))

    def enqueue(req):
        if req.method != "POST" or not secrets.compare_digest(req.headers.get("X-Probe", ""), c["probe"]):
            return HttpResponse(status=403)
        op, value = req.POST["op"], req.POST["value"]
        # One synthetic intent with five delivery obligations. No business posting or money.
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("INSERT INTO intent VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING op", (op, value))
            if not cur.fetchone():
                cur.execute("SELECT value FROM intent WHERE op=%s", (op,))
                return HttpResponse(status=200 if cur.fetchone() == (value,) else 409)
            cur.execute(
                """INSERT INTO outbox (op,lane,tenant,generation,revision)
                   SELECT %s,lane,tenant,generation,revision FROM binding,unnest(%s::text[]) lane
                   WHERE active AND tenant=%s AND generation=%s AND revision=%s AND host=%s
                   AND clock_timestamp()<to_timestamp(%s)""",
                (op, list(LANES), c["tenant"], c["generation"], c["revision"], c["host"], req.META["lab.until"]),
            )
            if cur.rowcount != len(LANES):
                transaction.set_rollback(True)
                return HttpResponse(status=403)
        return HttpResponse(status=201)

    urlpatterns.insert(0, path("probe/", enqueue))

    def guarded(environ, start_response):
        if (
            environ.get("HTTP_HOST") != c["host"]
            or "HTTP_X_FORWARDED_HOST" in environ
            or "HTTP_X_TENANT" in environ
            or environ["PATH_INFO"] not in {"/login/", "/kiosk/access/", "/account/recovery/", "/healthz/", "/probe/"}
        ):
            start_response("403 Forbidden", [])
            return [b""]
        if environ["PATH_INFO"] != "/healthz/":
            with connection.cursor() as cur:
                until = permit(ctx, c, cur)
            if not until:
                start_response("503 Service Unavailable", [])
                return [b""]
            environ["lab.until"] = until
        return application(environ, start_response)

    return guarded


if __name__ == "__main__":
    cfg = identity() if sys.argv[1] == "serve" else json.load(sys.stdin)
    if sys.argv[1] == "seed":
        seed(cfg)
    elif sys.argv[1] == "operator-test":
        context = tls(cfg)
        for endpoint, path in (("portal", "/status"), ("registry", "/self")):
            deadline = time.monotonic() + 15
            while True:
                try:
                    assert request(context, endpoint, path)[0] == 403
                    break
                except ConnectionRefusedError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
        try:
            request(ssl.create_default_context(cadata=cfg["ca"]), "portal", "/status", cfg["password"])
        except (ssl.SSLError, http.client.RemoteDisconnected):
            pass
        else:
            raise AssertionError("mTLS client identity required")
        assert request(context, "portal", "/status", cfg["password"])[0] == 200
        assert request(context, "registry", "/list")[0] == 403
        assert request(context, "portal", "/support", cfg["password"])[0] == 403
    else:
        serve(cfg)
