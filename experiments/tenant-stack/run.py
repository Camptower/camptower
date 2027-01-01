"""Run only on a disposable local Linux Docker host. No user DSN, remote Docker or published ports."""

import argparse
import contextlib
import hashlib
import http.client
import json
import math
import os
import secrets
import socket
import subprocess
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from io import BytesIO
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlencode
from zipfile import ZipFile

import psycopg
from cryptography import x509
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from runtime import LANES

ROOT = Path(__file__).resolve().parents[2]
APP = "localhost/camptower-stack-lab:local"
PG = "postgres:16-alpine"
NAME = "ctlab-" + secrets.token_hex(6)
CLUBS = ("a", "b")
WEB_WORKERS = 2
DOCKER = ["docker", "--host=unix:///var/run/docker.sock"]
ENV = {
    k: v
    for k, v in os.environ.items()
    if not k.startswith(("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS", "DOCKER_CERT_PATH", "PG"))
}


class Health(NamedTuple):
    poll_age_s: float
    overdue_s: float
    success_age_s: float | None
    max_attempts: int
    dead: int
    unknown: int


def docker(*args, stdin=None, env=None, timeout=150) -> bytes:
    proc = subprocess.run([*DOCKER, *args], input=stdin, capture_output=True, timeout=timeout, env=ENV | (env or {}))
    if proc.returncode:
        raise RuntimeError(args[0], proc.stderr.decode(errors="replace")[-1600:])
    return proc.stdout


def wait(check, limit=30):
    until = time.monotonic() + limit
    while time.monotonic() < until:
        if check():
            return
        time.sleep(0.1)
    raise TimeoutError(check.__name__)


def both(fn, values=CLUBS):
    with ThreadPoolExecutor(max_workers=len(values)) as pool:
        return list(pool.map(fn, values))


def certificates():
    """Ephemeral CA. Its private key never enters a container."""

    def issue(name, issuer=None):
        key = ec.generate_private_key(ec.SECP256R1())
        dn = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(dn)
            .issuer_name(issuer[0].subject if issuer else dn)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=2))
            .add_extension(x509.BasicConstraints(ca=issuer is None, path_length=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(
                    issuer[1].public_key() if issuer else key.public_key()
                ),
                critical=False,
            )
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=issuer is None,
                    crl_sign=issuer is None,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(issuer[1] if issuer else key, hashes.SHA256())
        )
        return cert, key

    ca = issue("lab.invalid")

    def identity(name):
        cert, key = issue(name, ca)
        pem = serialization.Encoding.PEM
        pair = cert.public_bytes(pem) + key.private_bytes(
            pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        return dict(ca=ca[0].public_bytes(pem).decode(), pem=pair.decode())

    return identity


class Lab:
    def __init__(self, root):
        self.root = root
        self.ids = {}
        self.cfg = {}
        self.issue = certificates()
        self.pw = {"postgres": secrets.token_hex(24)}
        self.stack = contextlib.ExitStack()
        self.admin = {}

    def directory(self, name):
        path = self.root / name
        path.mkdir(exist_ok=True)
        path.chmod(0o777)  # Remapped Docker uid. Parent is a private 0700 directory.
        return path

    def db(self, name="postgres", role="postgres"):
        if any(key.startswith("PG") for key in os.environ):
            raise RuntimeError("Unset libpq environment variables before starting the lab")
        return psycopg.connect(
            host=str(self.root / "pg"),
            port=5432,
            dbname=name,
            user=role,
            password=self.pw[role],
            autocommit=True,
            connect_timeout=3,
            application_name="lab-driver",
        )

    def sql(self, db, query, values=None):
        return self.admin[db].execute(query, values)

    def count(self, db, query, values=None):
        return self.sql(db, query, values).fetchone()[0]

    def start(self):
        docker("network", "create", "--internal", NAME)
        self.stack.callback(docker, "network", "rm", NAME)
        self.stack.callback(self.cleanup)
        pg = self.directory("pg")
        self.ids["db"] = (
            docker(
                "run",
                "-d",
                "--pull=never",
                "--label",
                "ctlab.run=" + NAME,
                "--name",
                NAME + "-db",
                "--network",
                NAME,
                "--network-alias",
                "db",
                "-e",
                "POSTGRES_PASSWORD",
                "-e",
                "POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=scram-sha-256",
                "-v",
                f"{pg}:/lab",
                PG,
                "-c",
                "unix_socket_directories=/var/run/postgresql,/lab",
                "-c",
                "max_connections=80",
                env={"POSTGRES_PASSWORD": self.pw["postgres"]},
            )
            .decode()
            .strip()
        )

        def ready():
            try:
                with self.db() as db:
                    return bool(db.execute("SHOW listen_addresses").fetchone()[0])
            except psycopg.OperationalError:
                return False

        wait(ready)
        self.admin["postgres"] = self.stack.enter_context(self.db())
        self.sql("postgres", "REVOKE ALL ON DATABASE postgres, template1, template0 FROM public")
        for name in ("control", *CLUBS):
            self.create_database(name)
        self.sql(
            "control",
            """CREATE TABLE registry(peer text PRIMARY KEY,tenant uuid, generation int,revision int,
            host text, active boolean DEFAULT true,starts_at timestamptz DEFAULT now(),
            until_at timestamptz DEFAULT now()+interval '1 hour');
            CREATE TABLE operators(name text PRIMARY KEY,verifier text)""",
        )
        for role, table in (("portal", "operators"), ("registry", "registry")):
            self.role("control", role)
            self.sql("control", f"GRANT SELECT ON {table} TO {role}")
            self.cfg[role].update(self.issue(role))
            self.launch(role, self.cfg[role], ["python", "runtime.py", "serve"])
        password = secrets.token_urlsafe(24)
        hasher = PBKDF2PasswordHasher()
        self.sql(
            "control", "INSERT INTO operators VALUES('demo-operator',%s)", (hasher.encode(password, hasher.salt()),)
        )
        self.launch(
            "check",
            dict(self.issue("demo-operator"), password=password),
            ["python", "runtime.py", "operator-test"],
            once=True,
        )
        both(self.provision)
        print(
            "Two original Django schemas and one portal DB ready. Operator certificate + password checked.", flush=True
        )

    def create_database(self, name):
        self.sql("postgres", f"CREATE ROLE {name}_owner NOLOGIN")
        self.sql("postgres", f"CREATE DATABASE {name} OWNER {name}_owner")
        self.sql("postgres", f"REVOKE ALL ON DATABASE {name} FROM public")
        self.admin[name] = self.stack.enter_context(self.db(name))
        self.sql(name, "REVOKE ALL ON SCHEMA public FROM public")

    def role(self, name, role):
        password = self.pw[role] = secrets.token_hex(24)
        self.sql("postgres", f"CREATE ROLE {role} LOGIN NOINHERIT CONNECTION LIMIT 8 PASSWORD '{password}'")
        self.sql(name, f"GRANT CONNECT ON DATABASE {name} TO {role}; GRANT USAGE ON SCHEMA public TO {role}")
        self.cfg[role] = dict(db=name, role=role, url=f"postgresql://{role}:{password}@db/{name}?connect_timeout=3")

    def launch(self, name, cfg, cmd, flags=(), once=False, supervisor=False, readers=1):
        # Never persist a DSN, key or PIN in the host filesystem, container arguments or Docker environment.
        payload = json.dumps(cfg).encode()
        caps = (
            ("--user", "0:0", "--cap-add", "SETGID", "--cap-add", "SETUID", "--cap-add", "KILL") if supervisor else ()
        )
        options = (
            "--pull=never",
            "--label",
            "ctlab.run=" + NAME,
            "--name",
            NAME + "-" + name,
            "--network",
            NAME,
            "--network-alias",
            name,
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=48m",
            "--security-opt",
            "no-new-privileges",
            "--cap-drop",
            "ALL",
            *caps,
            *flags,
        )
        if once:
            docker("run", "--rm", "-i", *options, APP, *cmd, stdin=payload, timeout=600)
            return
        # Only this container sees this socket. Its host parent is private (0700).
        # Close the listener before releasing the last reader, particularly the supervisor.
        path = self.root / (name + ".sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            path.chmod(0o666)  # Allow the remapped, unprivileged container UID to connect.
            listener.listen(readers)
            listener.settimeout(45)
            output = docker("run", "-d", *options, "-v", f"{path}:/bootstrap.sock:ro", APP, *cmd, timeout=600)
            self.ids[name] = output.decode().strip()
            for i in range(readers):
                conn, _ = listener.accept()
                with conn:
                    if i + 1 == readers:
                        listener.close()
                        path.unlink()
                    conn.sendall(payload)

    def cleanup(self):
        try:
            for name in list(self.ids):
                if name != "db":
                    self.logs(name, last=3)
        finally:
            ids = docker("ps", "-aq", "--no-trunc", "--filter", "label=ctlab.run=" + NAME).decode().split()
            if ids:
                docker("rm", "--force", "--volumes", *ids, timeout=600)

    def logs(self, name, last=10):
        data = subprocess.run([*DOCKER, "logs", "--tail", str(last), self.ids[name]], env=ENV, capture_output=True)
        if b"Traceback" in data.stderr or b"Error" in data.stderr:
            print(name, data.stderr.decode()[-1100:], flush=True)

    def provision(self, name):
        owner = name + "_setup"
        self.role(name, owner)
        tenant = uuid.uuid4()
        common = dict(tenant=str(tenant), host=f"{name}.test", generation=1, revision=1)
        pin = str(secrets.randbelow(900000) + 100000)
        shared = secrets.token_hex(32)
        self.sql(name, f"GRANT CREATE ON SCHEMA public TO {owner}")
        self.launch(
            owner, dict(self.cfg[owner], **common, pin=pin, secret=shared), ["python", "runtime.py", "seed"], once=True
        )
        self.sql("postgres", f"ALTER ROLE {owner} NOLOGIN")
        self.sql(name, (Path(__file__).parent / "schema.sql").read_text())
        self.sql(name, "INSERT INTO binding VALUES (%s,1,1,%s,true)", (common["tenant"], common["host"]))
        for lane in ("web", *LANES, "backup"):
            role = name + "_" + lane
            self.role(name, role)
            if lane == "backup":
                self.sql(
                    name,
                    f"""GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role};
                     GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {role};
                     CREATE POLICY backup ON outbox FOR SELECT TO {role} USING (true);
                     CREATE POLICY backup ON receipt FOR SELECT TO {role} USING (true);
                     CREATE POLICY backup ON heartbeat FOR SELECT TO {role} USING (true)""",
                )
                continue
            self.cfg[role].update(
                common,
                **self.issue(role.replace("_", "-")),
                lane=lane,
                secret=shared if lane in ("web", "recovery", "mail") else secrets.token_hex(32),
            )
            self.sql(
                "control",
                "INSERT INTO registry(peer,tenant,generation,revision,host) VALUES(%s,%s,1,1,%s)",
                (role.replace("_", "-"), common["tenant"], common["host"]),
            )
            self.sql(name, f"GRANT SELECT ON binding, billing_operatorpolicy TO {role}")
            if lane == "web":
                self.cfg[role].update(probe=secrets.token_urlsafe(24))
                self.cfg[name] = dict(pin=pin)
                self.sql(
                    name,
                    f"""GRANT SELECT ON billing_camp,billing_campkioskaccess,billing_runtimelimits TO {role};
                    GRANT SELECT,INSERT,UPDATE,DELETE ON billing_accountrecoveryattempt,
                    billing_accountrecoveryidentifierattempt,billing_campkioskaccessattempt,django_session TO {role};
                    GRANT INSERT,SELECT ON billing_accountrecoverydeliveryrequest,intent TO {role};
                    GRANT INSERT(op,lane,tenant,generation,revision) ON outbox TO {role};
                    CREATE POLICY producer ON outbox FOR INSERT TO {role} WITH CHECK (EXISTS(
                        SELECT FROM binding b WHERE b.active AND b.tenant=outbox.tenant
                        AND b.generation=outbox.generation AND b.revision=outbox.revision))""",
                )
            else:
                self.sql(
                    name,
                    f"""GRANT SELECT,UPDATE(state,attempts,checks,claim,due_at,finished,worker) ON outbox TO {role};
                    GRANT SELECT,INSERT ON receipt TO {role};
                    CREATE POLICY {lane} ON outbox TO {role} USING(lane='{lane}');
                    CREATE POLICY {lane} ON receipt TO {role} USING(lane='{lane}');
                    GRANT SELECT,INSERT,UPDATE(checked) ON heartbeat TO {role};
                    CREATE POLICY {lane} ON heartbeat TO {role} USING(lane='{lane}')""",
                )
        self.sql(name, (Path(__file__).parent / "grants.sql").read_text().replace("club_", name + "_"))
        media = self.root / (name + "-media")
        media.mkdir()
        (media / "1.bin").write_bytes(tenant.bytes)
        (media / "1.bin").chmod(0o444)
        (media / "records").mkdir()
        (media / "records" / "1.bin").write_bytes(secrets.token_bytes(4096))
        media.chmod(0o755)
        self.launch(
            name + "-web",
            self.cfg[name + "_web"],
            [
                "gunicorn",
                "runtime:web()",
                "--no-control-socket",
                "--config",
                "python:config.gunicorn_config",
                "--bind",
                "unix:/socket/web",
                "--workers",
                str(WEB_WORKERS),
                "--threads",
                "2",
                "--timeout",
                "60",
            ],
            ["-v", f"{self.directory(name)}:/socket", "-v", f"{media}:/app/media:ro"],
            readers=WEB_WORKERS,
        )
        wait(lambda: (self.root / name / "web").exists())

    def workers(self, mode, name, replica=1):
        args = []
        groups = [(lane,) for lane in LANES] if mode == "separate" else [LANES]
        for group in groups:
            ident = f"{name}-{mode}-{group[0] if len(group) == 1 else 'all'}-{replica}"
            cfg = [dict(self.cfg[name + "_" + lane], instance=ident) for lane in group]
            args.append((ident, cfg))
        both(
            lambda item: self.launch(item[0], item[1], ["python", "worker.py", mode], supervisor=mode == "supervised"),
            args,
        )
        return [item[0] for item in args]

    def stop(self, names):
        ids = [self.ids[n] for n in names]
        docker("stop", "--time", "12", *ids)
        codes = docker("inspect", "--format", "{{.State.ExitCode}}", *ids).splitlines()
        assert set(codes) == {b"0"}, (names, codes)
        docker("rm", "--volumes", *ids, timeout=600)
        for n in names:
            del self.ids[n]

    def http(self, name, path, form=None, headers=None, expected=200):
        host = self.cfg[name + "_web"]["host"]
        h = {"Host": host, **(headers or {})}
        if form is not None:
            csrf = self.cfg[name]["csrf"]
            h.update(
                {
                    "X-Probe": self.cfg[name + "_web"]["probe"],
                    "Cookie": "csrftoken=" + csrf,
                    "X-CSRFToken": csrf,
                    "Content-Type": "application/x-www-form-urlencoded",
                }
            )
        with contextlib.closing(http.client.HTTPConnection(host, timeout=8)) as conn:
            conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            conn.sock.settimeout(8)
            conn.sock.connect(str(self.root / name / "web"))
            conn.request(
                "GET" if form is None else "POST", path, headers=h, body=urlencode(form) if form is not None else None
            )
            response = conn.getresponse()
            body = response.read()
            assert response.status == expected, (name, path, expected, response.status)
            if path == "/login/" and expected == 200:
                assert f"<title>Anmelden | Verein {host}</title>".encode() in body
            return response

    def enqueue(self, name, op, value="demo", expected=201):
        self.http(name, "/probe/", dict(op=op, value=value), expected=expected)

    def enter(self, name):
        assert self.http(name, "/healthz/").status == 200
        page = self.http(name, "/login/")
        self.cfg[name]["csrf"] = SimpleCookie(page.getheader("Set-Cookie"))["csrftoken"].value
        self.http(name, "/kiosk/access/")
        result = self.http(name, "/kiosk/access/", dict(pin=self.cfg[name]["pin"]), expected=302)
        assert "fliegerlager_kiosk_access" in result.getheader("Set-Cookie")
        self.http(name, "/account/recovery/")
        result = self.http(name, "/account/recovery/", dict(identifier="demo"), expected=302)
        assert result.getheader("Location") == "/account/recovery/sent/"
        self.http(name, "/login/", headers={"Host": "b.test" if name == "a" else "a.test"}, expected=403)
        self.http(name, "/login/", headers={"X-Tenant": "other"}, expected=403)
        self.http(name, "/login/", headers={"X-Forwarded-Host": "other.test"}, expected=403)
        assert self.count(name, "SELECT count(*) FROM billing_accountrecoverydeliveryrequest") == 1

    def permissions(self):
        denied = 0
        for role, c in self.cfg.items():
            if role in CLUBS or role.endswith("_setup"):
                continue
            home = c["db"]
            with self.db(home, role) as db:
                assert db.execute("""SELECT NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication
                    OR rolbypassrls OR has_schema_privilege('public','CREATE')
                    OR has_database_privilege(current_database(),'TEMP')
                    OR pg_has_role(current_user,'pg_read_all_data','MEMBER'))
                    FROM pg_roles WHERE rolname=current_user""").fetchone() == (True,)
                queries = [f"SET ROLE {home}_owner", "CREATE TABLE public.danger(x int)"]
                if home == "control":
                    queries.append("SELECT * FROM " + ("registry" if role == "portal" else "operators"))
                else:
                    queries.append("UPDATE binding SET active=false")
                for query in queries:
                    try:
                        db.execute(query)
                    except psycopg.errors.InsufficientPrivilege:
                        denied += 1
                    else:
                        raise AssertionError(role)
                if "lane" in c:  # Web and worker logins, excluding the separate backup reader.
                    columns = db.execute("""SELECT attname FROM pg_attribute
                        WHERE attrelid='billing_instancebranding'::regclass AND attnum>0 AND NOT attisdropped
                        AND has_column_privilege(attrelid,attnum,'SELECT')""")
                    metadata = {"id", "revision", "display_name", "digest"}
                    assert {r[0] for r in columns} == (metadata if c["lane"] in ("web", "recovery") else set())
                    assert db.execute("""SELECT NOT has_any_column_privilege('billing_instancebranding','INSERT,UPDATE')
                        AND NOT has_table_privilege('billing_instancebranding','DELETE,TRUNCATE')""").fetchone()[0]
                if c.get("lane") in LANES:
                    assert db.execute("SELECT DISTINCT lane FROM outbox").fetchall() == [(c["lane"],)]
                    assert db.execute("UPDATE outbox SET state='dead' WHERE lane<>%s", (c["lane"],)).rowcount == 0
                elif c.get("lane") == "web":
                    assert db.execute("""SELECT NOT has_column_privilege('outbox','state','INSERT')
                            AND NOT has_table_privilege('receipt','INSERT')""").fetchone() == (True,)
            for target in ("control", "a", "b", "postgres", "template1"):
                if home == target:
                    continue
                try:
                    with self.db(target, role):
                        raise AssertionError((role, target))
                except psycopg.OperationalError as error:
                    assert "permission denied for database" in str(error), type(error)
                    denied += 1
        print("DB denials", denied, "+ ten queue scopes", flush=True)

    def expect_jobs(self, name, op, state="done", attempts=1):
        def finished():
            return self.count(
                name, "SELECT count(*) FROM outbox WHERE op=%s AND state=%s AND attempts=%s", (op, state, attempts)
            ) == len(LANES)

        try:
            wait(finished, 25)
        except TimeoutError:
            print(op, self.sql(name, "SELECT lane,state,attempts FROM outbox WHERE op=%s", (op,)).fetchall())
            for key in self.ids:
                if key.startswith(name + "-"):
                    self.logs(key, last=30)
            raise
        assert self.count(name, "SELECT count(*) FROM receipt WHERE op=%s", (op,)) == (
            len(LANES) if state == "done" else 0
        )

    def verify(self):
        self.stop(["portal"])
        both(self.enter)
        both(lambda t: self.enqueue(t, "same-key"))
        self.enqueue("a", "same-key", expected=200)
        self.enqueue("a", "same-key", "changed", expected=409)
        self.permissions()
        group = both(lambda n: self.workers("supervised", n))
        for name in CLUBS:
            self.expect_jobs(name, "same-key")
            for lane in ("recovery", "mail", "push", "consent", "timer"):
                self.enqueue(name, "native-" + lane)
                self.expect_jobs(name, "native-" + lane)
            assert self.count(name, "SELECT count(*) FROM billing_emaildelivery WHERE status='sent'") == 1
            assert self.count(name, "SELECT count(*) FROM billing_accountrecoverydeliveryrequest") == 0
        print("Portal down, authority live: kiosk, recovery, mail sink and all five commands passed", flush=True)
        for change in (
            "active=false",
            "generation=2",
            "revision=2",
            "until_at=now()",
            "starts_at=now()+interval '1 day'",
        ):
            self.sql("control", f"UPDATE registry SET {change} WHERE peer='a-web'")
            self.enqueue("a", "must-not-exist", expected=503)
            self.http("b", "/login/")
            self.sql(
                "control",
                """UPDATE registry SET generation=1,revision=1,active=true,
               starts_at=now(),until_at=now()+interval '1 hour' WHERE peer='a-web'""",
            )
        self.sql("a", "UPDATE binding SET generation=2")
        self.http("a", "/login/", expected=503)
        self.sql("a", "UPDATE binding SET generation=1")
        for op in ("held", "revoke"):
            with self.db("a") as lock, lock.transaction():
                with self.db("a") as gate, gate.transaction():
                    gate.execute("SELECT pg_advisory_xact_lock(42)")
                    self.enqueue("a", op)
                    wait(
                        lambda op=op: (
                            self.count("a", "SELECT count(*) FROM outbox WHERE op=%s AND state='running'", (op,)) == 5
                        )
                    )
                    lock.execute("SELECT id FROM outbox WHERE op=%s FOR UPDATE", (op,))
                # All five owners must wait on their own row, without abandoning it or acting early.
                wait(
                    lambda pid=lock.info.backend_pid: (
                        self.count(
                            "a", "SELECT count(*) FROM pg_stat_activity WHERE %s=ANY(pg_blocking_pids(pid))", (pid,)
                        )
                        == 5
                    ),
                    2,
                )
                assert not self.count("a", "SELECT count(*) FROM receipt WHERE op=%s", (op,))
                if op == "revoke":
                    self.sql("control", "UPDATE registry SET active=false WHERE peer LIKE 'a-%'")
            self.expect_jobs("a", op, "done" if op == "held" else "denied")
        self.sql("control", "UPDATE registry SET active=true WHERE peer LIKE 'a-%'")
        self.sql(
            "a",
            """INSERT INTO intent VALUES ('deferred','demo'), ('check-limit','demo');
            INSERT INTO outbox(op,lane,tenant,generation,revision,due_at,checks)
            SELECT fixture.label,lane,tenant,generation,revision,now()+interval '1 hour',fixture.checked
            FROM outbox CROSS JOIN (VALUES ('deferred',0),('check-limit',7)) fixture(label,checked)
            WHERE op='same-key'""",
        )
        self.stop(["registry"])
        for n in CLUBS:
            self.enqueue(n, "must-not-exist", expected=503)
            self.http(n, "/login/", expected=503)
            self.http(n, "/kiosk/access/", dict(pin=self.cfg[n]["pin"]), expected=503)
            self.http(n, "/healthz/")
            assert self.count(n, "SELECT count(*) FROM intent WHERE op='must-not-exist'") == 0
        self.sql("a", "UPDATE outbox SET due_at=now() WHERE op IN ('deferred','check-limit')")
        wait(lambda: self.count("a", "SELECT count(*) FROM outbox WHERE op='deferred' AND checks>0") == 5)
        assert not self.count("a", "SELECT count(*) FROM receipt WHERE op='deferred'")
        self.expect_jobs("a", "check-limit", "unknown", 0)
        self.launch("registry", self.cfg["registry"], ["python", "runtime.py", "serve"])
        wait(lambda: self.count("postgres", "SELECT count(*) FROM pg_stat_activity WHERE usename='registry'") == 1)
        self.expect_jobs("a", "deferred")
        self.expect_jobs("a", "check-limit", "unknown", 0)
        self.http("a", "/login/")
        self.launch("portal", self.cfg["portal"], ["python", "runtime.py", "serve"])
        print(
            "Authority down: probes and kiosk denied, health available, five jobs resumed after fresh grants",
            flush=True,
        )
        self.sql(
            "a",
            """INSERT INTO intent VALUES ('foreign','x'),('stale','x');
            INSERT INTO outbox(op,lane,tenant,generation,revision)
            SELECT 'stale',lane,tenant,0,1 FROM outbox WHERE op='same-key'""",
        )
        self.sql(
            "a",
            """INSERT INTO outbox(op,lane,tenant,generation,revision)
            SELECT 'foreign',lane,%s,1,1 FROM outbox WHERE op='same-key'""",
            (self.cfg["b_web"]["tenant"],),
        )
        self.monitor()
        self.expect_jobs("a", "foreign", "denied")
        self.expect_jobs("a", "stale", "denied")
        print("mTLS, expiry, owned-row wait, in-flight revocation, revision and identity passed", flush=True)
        for op, state, tries in (
            ("transient", "done", 2),
            ("poison", "dead", 3),
            ("uncertain", "unknown", 1),
            ("lost-ack", "done", 2),
            ("last-ack", "done", 3),
        ):
            self.enqueue("a", op)
            self.expect_jobs("a", op, state, tries)
        assert docker("logs", self.ids[group[0][0]]).count(b"exit 75") == 10
        wait(lambda: all(row.poll_age_s < 2 and row[3:] == (3, 1, 2) for row in self.health("a").values()))
        print("Retry and quarantine per lane", self.health("a"), flush=True)
        extra = self.workers("supervised", "a", replica=2)
        wait(lambda: self.count("a", "SELECT count(*) FROM heartbeat WHERE worker=%s", (extra[0],)) == 5)
        for i in range(25):
            self.enqueue("a", f"race-{i}")
        wait(lambda: self.count("a", "SELECT count(*) FROM outbox WHERE op LIKE 'race-%' AND state='done'") == 125)
        assert self.count("a", "SELECT count(*) FROM receipt WHERE op LIKE 'race-%'") == 125
        assert self.count("a", "SELECT count(DISTINCT worker) FROM outbox WHERE op LIKE 'race-%'") == 2
        attempts = self.sql(
            "a", "SELECT attempts,count(*) FROM outbox WHERE op LIKE 'race-%' GROUP BY attempts"
        ).fetchall()
        assert attempts == [(1, 125)], attempts
        self.stop(extra)
        self.enqueue("a", "drain")
        wait(lambda: self.count("a", "SELECT count(*) FROM outbox WHERE op='drain' AND state='running'") == 5)
        self.stop(group[0])
        self.expect_jobs("a", "drain")
        self.enqueue("a", "restart")
        assert not self.count("a", "SELECT count(*) FROM receipt WHERE op='restart'")
        new = self.workers("supervised", "a")
        self.expect_jobs("a", "restart")
        print("Lost ACK, bounded retry, quarantine, 2 replicas, SIGTERM and replacement passed", flush=True)
        self.stop(new + group[1])

    def inventory(self, name):
        """Compare all application and lab rows, including journals, plus sequence state."""
        from psycopg import sql

        result = {}
        for table, kind in self.sql(
            name,
            """SELECT relname,relkind FROM pg_class
                WHERE relnamespace='public'::regnamespace AND relkind IN ('r','S')""",
        ).fetchall():
            query = (
                "SELECT to_jsonb(t)::text FROM {} t ORDER BY 1"
                if kind == "r"
                else "SELECT last_value,is_called FROM {}"
            )
            rows = self.sql(name, sql.SQL(query).format(sql.Identifier(table))).fetchall()
            result[table] = (len(rows), hashlib.sha256(json.dumps(rows).encode()).hexdigest())
        return result

    def restore(self):
        """Keep B writing. A's snapshot only enters a new offline target, never an existing database."""
        import threading

        workers = self.workers("supervised", "b")
        self.enqueue("b", "before-restore")
        self.expect_jobs("b", "before-restore")
        self.stop(["a-web"])
        stop = threading.Event()

        def writes():
            i = inside = 0
            while not stop.is_set():
                op = f"restore-{i}"
                self.enqueue("b", op)
                # The restored DB and B share the same PostgreSQL clock. Count only committed
                # B writes started after the restore transaction began and visible before it ended.
                inside += self.count(
                    "b",
                    """SELECT EXISTS(SELECT FROM pg_stat_activity
                   WHERE usename='restorer' AND datname='isolated'
                   AND xact_start <= (SELECT min(created) FROM outbox WHERE op=%s))""",
                    (op,),
                )
                i += 1
                stop.wait(0.05)
            return i, inside

        def files(folder):
            return {name: (folder / name).read_bytes() for name in ("1.bin", "records/1.bin")}

        with ThreadPoolExecutor(1) as pool:
            progress = pool.submit(writes)
            try:
                expected = self.inventory("a")
                media = files(self.root / "a-media")
                other = files(self.root / "b-media")
                dump = docker(
                    "exec",
                    "-e",
                    "PGPASSWORD",
                    self.ids["db"],
                    "pg_dump",
                    "-U",
                    "a_backup",
                    "-d",
                    "a",
                    "-Fc",
                    "-O",
                    "-x",
                    "--enable-row-security",
                    env={"PGPASSWORD": self.pw["a_backup"]},
                )
                aad = uuid.UUID(self.cfg["a_web"]["tenant"]).bytes
                b_id = other["1.bin"]
                assert media["1.bin"] == aad and all(media[n] != other[n] for n in media)
                buffer = BytesIO()
                with ZipFile(buffer, "w") as bundle:
                    bundle.writestr("database.dump", dump)
                    for name, value in media.items():
                        bundle.writestr(name, value)
                key, nonce = AESGCM.generate_key(256), secrets.token_bytes(12)
                sealed = AESGCM(key).encrypt(nonce, buffer.getvalue(), aad)
                for wrong, identity in ((sealed[:-1] + bytes([sealed[-1] ^ 1]), aad), (sealed, b_id)):
                    try:
                        AESGCM(key).decrypt(nonce, wrong, identity)
                    except InvalidTag:
                        pass
                    else:
                        raise AssertionError("corrupted archive accepted")
                restored = AESGCM(key).decrypt(nonce, sealed, aad)
                self.create_database("isolated")
                self.role("isolated", "restorer")
                self.sql("isolated", "GRANT CREATE ON SCHEMA public TO restorer")
                dest = self.root / "restored"
                dest.mkdir()
                with ZipFile(BytesIO(restored)) as bundle:
                    assert bundle.namelist() == ["database.dump", *media]
                    restored_dump = bundle.read("database.dump")
                    for name in media:
                        (dest / name).parent.mkdir(exist_ok=True)
                        (dest / name).write_bytes(bundle.read(name))
                before = self.count("b", "SELECT count(*) FROM intent")
                start = time.monotonic()
                docker(
                    "exec",
                    "-i",
                    "-e",
                    "PGPASSWORD",
                    self.ids["db"],
                    "pg_restore",
                    "--exit-on-error",
                    "--single-transaction",
                    "-O",
                    "-x",
                    "-U",
                    "restorer",
                    "-d",
                    "isolated",
                    stdin=restored_dump,
                    env={"PGPASSWORD": self.pw["restorer"]},
                )
                seconds = time.monotonic() - start
                during = self.count("b", "SELECT count(*) FROM intent") - before
                assert during > 0 and self.inventory("isolated") == expected
                assert files(dest) == media and files(self.root / "b-media") == other
                self.sql("isolated", "UPDATE binding SET active=false,generation=generation+1")
                self.sql("postgres", "ALTER ROLE restorer NOLOGIN")
                assert self.count("isolated", "SELECT count(*) FROM binding WHERE NOT active AND generation=2") == 1
                for role in self.pw:
                    if role not in ("restorer", "postgres"):
                        assert not self.count(
                            "isolated", "SELECT has_database_privilege(%s,'isolated','CONNECT')", (role,)
                        )
            finally:
                stop.set()
            count, inside = progress.result()
        assert inside > 0, "No B commit observed inside the pg_restore transaction"
        wait(lambda: self.count("b", "SELECT count(*) FROM receipt WHERE op LIKE 'restore-%'") == count * len(LANES))
        wait(
            lambda: (
                self.count("b", "SELECT count(*) FROM outbox WHERE op LIKE 'restore-%' AND state='done'")
                == count * len(LANES)
            )
        )
        self.stop(workers)
        print(
            "Restore OK",
            dict(
                objects=len(expected),
                files=len(media),
                archive_bytes=len(sealed),
                pg_restore_s=round(seconds, 3),
                b_during_pg_restore=during,
                b_inside_transaction=inside,
                b_writes=count,
                b_effects=count * len(LANES),
            ),
            flush=True,
        )

    def health(self, name):
        rows = self.sql(
            name,
            """SELECT lane,extract(epoch FROM now()-last_poll)::float,
              greatest(0,extract(epoch FROM now()-oldest))::float,
              extract(epoch FROM now()-last_ok)::float,attempts,dead,unknown
            FROM (SELECT lane,max(checked) last_poll FROM heartbeat GROUP BY lane) h
            JOIN (SELECT lane,min(due_at) FILTER(WHERE state IN ('ready','running')) oldest,
              max(finished) FILTER(WHERE state='done') last_ok,max(attempts) attempts,
              count(*) FILTER(WHERE state='dead') dead,count(*) FILTER(WHERE state='unknown') unknown
              FROM outbox GROUP BY lane) q USING(lane) ORDER BY lane""",
        ).fetchall()
        return {row[0]: Health(*row[1:]) for row in rows}

    def monitor(self):
        self.sql(
            "a",
            """INSERT INTO intent VALUES ('monitor','demo');
            INSERT INTO outbox(op,lane,tenant,generation,revision,due_at)
            SELECT 'monitor',lane,tenant,generation,revision,now()+interval '1 second'
            FROM outbox WHERE op='same-key'""",
        )
        with self.db("a") as lock, lock.transaction():
            lock.execute("SELECT id FROM outbox WHERE op='monitor' AND lane='mail' FOR UPDATE")
            wait(lambda: self.count("a", "SELECT count(*) FROM receipt WHERE op='monitor'") == 4)
            wait(lambda: self.health("a")["mail"].overdue_s > 0.7)
            report = self.health("a")
            assert set(report) == set(LANES)
            assert all(row.poll_age_s < 2 and row.success_age_s is not None for row in report.values())
            assert [k for k, v in report.items() if v.overdue_s > 0.7] == ["mail"]
            print("5 active polls, only mail overdue", report, flush=True)
        self.expect_jobs("a", "monitor")

    def sample(self, roots):
        # The rootless Docker host has no cgroup driver. Track only the trees rooted at inspect.State.Pid.
        proc = {}
        for stat in Path("/proc").glob("[0-9]*/stat"):
            try:
                fields = stat.read_bytes().rsplit(b") ", 1)[1].split()
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            proc[int(stat.parent.name)] = (int(fields[1]), int(fields[21]), sum(map(int, fields[11:15])))
        groups: dict[str, list[tuple[int, int, int]]] = {"a": [], "b": [], "shared": []}
        for pid, item in proc.items():
            parent = pid
            while parent in proc:
                if parent in roots:
                    groups[roots[parent]].append(item)
                    break
                parent = proc[parent][0]
        assert roots.keys() <= proc.keys(), "Docker host PIDs must be visible from this Linux process"
        groups["total"] = sum(groups.values(), [])
        counts = dict(
            self.sql(
                "postgres",
                """SELECT datname,count(*) FROM pg_stat_activity
                     WHERE backend_type='client backend' GROUP BY datname""",
            ).fetchall()
        )
        groups_db = {n: counts.get(n, 0) - 1 for n in CLUBS}  # One observer connection in each DB.
        groups_db["shared"] = counts.get("control", 0) - 1
        groups_db["total"] = sum(counts.values())  # Conservative, includes the four observers.
        return {
            k: (
                len(v),
                sum(p[1] for p in v) * os.sysconf("SC_PAGE_SIZE") / 2**20,
                sum(p[2] for p in v) / os.sysconf("SC_CLK_TCK"),
                groups_db[k],
            )
            for k, v in groups.items()
        }

    def window(self, roots, seconds, tag=None):
        host = Path("/sys/fs/cgroup")
        memory = host / "memory.current"
        high_water = active_peak = 0

        def counters(filename):
            file = host / filename
            return dict(line.split() for line in file.read_text().splitlines()) if file.is_file() else {}

        def traffic(name):
            replies = []
            for i in range(100):
                due = start + max(i - 20, 0) / 10
                time.sleep(max(due - time.monotonic(), 0))
                self.enqueue(name, f"{tag}-{i}")
                now = time.monotonic()
                replies.append((now <= start + seconds, (now - due) * 1000))
            return replies

        begin = self.sample(roots)
        samples = [begin]
        cpu = counters("cpu.stat")
        deadline = self.count("postgres", "SELECT clock_timestamp()") + timedelta(seconds=seconds)
        start = time.monotonic()
        with ThreadPoolExecutor(2) as pool:
            tasks = {t: pool.submit(traffic, t) for t in CLUBS} if tag else {}
            while True:
                time.sleep(0.2)
                samples.append(self.sample(roots))
                if memory.is_file():
                    used = int(memory.read_text())
                    high_water = max(high_water, used)
                    active_peak = max(active_peak, used - int(counters("memory.stat").get("inactive_file", 0)))
                elapsed = time.monotonic() - start
                if elapsed > seconds + 60:
                    summary = {
                        n: self.sql(
                            n,
                            """SELECT lane,state,attempts,checks,count(*) FROM outbox
                        WHERE op LIKE %s GROUP BY lane,state,attempts,checks ORDER BY lane,state""",
                            (tag + "-%",),
                        ).fetchall()
                        for n in tasks
                    }
                    raise TimeoutError("outbox did not drain", summary)
                if elapsed < seconds or not all(job.done() for job in tasks.values()):
                    continue
                for job in tasks.values():
                    job.result()
                if all(
                    self.count(t, "SELECT count(*) FROM outbox WHERE op LIKE %s AND state='done'", (tag + "-%",)) == 500
                    for t in tasks
                ):
                    break
        samples.append(self.sample(roots))
        elapsed = time.monotonic() - start
        end = counters("cpu.stat")
        results: dict[str, Any] = {}
        times: list[float] = []
        replies = []
        for k in begin:
            runs = [s[k] for s in samples]
            group = dict(
                processes=max(r[0] for r in runs),
                rss_mib=round(max(r[1] for r in runs), 1),
                cpu_pct=round(100 * (runs[-1][2] - runs[0][2]) / elapsed, 2),
                connections=max(r[3] for r in runs),
            )
            if tag and k in CLUBS:
                rows = self.sql(
                    k,
                    """SELECT extract(epoch FROM r.accepted-o.created)::float*1000, r.accepted<=%s
                    FROM outbox o JOIN receipt r USING(lane,op)
                    WHERE o.op LIKE %s AND o.state='done' AND o.attempts=1 AND o.checks=0""",
                    (deadline, tag + "-%"),
                ).fetchall()
                assert len(rows) == 500
                times.extend(r[0] for r in rows)
                group.update(latencies([r[0] for r in rows]))
                posts = tasks[k].result()
                replies.extend(posts)
                group["on_time_posts"] = sum(p[0] for p in posts)
                group["on_time_jobs"] = sum(r[1] for r in rows)
                group["post_p95_ms"] = latencies([p[1] for p in posts])["p95_ms"]
            results[k] = group
        if tag:
            results["total"].update(latencies(times))
            for field in ("on_time_posts", "on_time_jobs"):
                results["total"][field] = sum(results[n][field] for n in CLUBS)
            results["total"]["post_p95_ms"] = latencies([p[1] for p in replies])["p95_ms"]
        results["seconds"] = round(elapsed, 2)
        if high_water:
            results["host_mib"] = round(high_water / 2**20, 1)
            results["host_minus_inactive_file_mib"] = round(active_peak / 2**20, 1)
        if cpu:
            results["host_cpu_pct"] = round((int(end["usage_usec"]) - int(cpu["usage_usec"])) / (elapsed * 10000), 2)
        return results

    def measure(self, mode, repeats):
        names = [item for group in both(lambda n: self.workers(mode, n)) for item in group]
        wait(
            lambda: (
                self.count(
                    "postgres",
                    """SELECT count(*) FROM pg_stat_activity
            WHERE usename IN ('a_mail','a_push','a_consent','a_recovery','a_timer',
                              'b_mail','b_push','b_consent','b_recovery','b_timer')""",
                )
                == 10
            )
        )
        before = docker("inspect", "--format", "{{.State.Pid}}", *self.ids.values()).splitlines()
        roots = {
            int(pid): name[0] if name.startswith(("a-", "b-")) else "shared"
            for name, pid in zip(self.ids, before, strict=True)
        }
        assert 0 not in roots and len(roots) == len(self.ids)
        for i in range(repeats):
            for n in CLUBS:
                for table in ("receipt", "outbox", "intent"):
                    self.sql(n, f"DELETE FROM {table} WHERE op LIKE 'series-%' OR op LIKE 'warm-%'")
            both(lambda n: self.enqueue(n, "warm-" + mode))
            for n in CLUBS:
                self.expect_jobs(n, "warm-" + mode)
            tag = f"series-{mode}-{i}"
            result = dict(
                mode=mode,
                run=i + 1,
                containers=len(roots),
                per_club=(len(roots) - 3) // 2,
                idle=self.window(roots, 4),
                load=self.window(roots, 8, tag),
            )
            for n in CLUBS:
                assert result["load"][n]["processes"] == {"supervised": 9, "multi": 4, "separate": 8}[mode]
                health = self.health(n)
                assert set(health) == set(LANES) and all(h.poll_age_s < 2 and h.overdue_s == 0 for h in health.values())
            print(json.dumps(result), flush=True)
        self.stop(names)


def latencies(values):
    return {f"p{p}_ms": round(sorted(values)[math.ceil(len(values) * p / 100) - 1], 1) for p in (50, 95, 99)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", action="store_true", help="also compare the three layouts, three rounds each")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Assertions required")
    with tempfile.TemporaryDirectory(prefix="ctlab-", dir=ROOT.parent) as directory:
        lab = Lab(Path(directory))
        with lab.stack:
            lab.start()
            lab.verify()
            if args.measure:
                for mode in ("separate", "supervised", "multi"):
                    lab.measure(mode, 3)
            lab.restore()
    print("PASS, disposable cluster removed")
