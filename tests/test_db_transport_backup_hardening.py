from __future__ import annotations

import gzip
import hashlib
import importlib
import io
import os
import re
import shutil
import stat
import struct
import subprocess
import tarfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import yaml

from config.persistence_migration import prepare_runtime_permissions

os.environ.setdefault("UPDATE_AGENT_TOKEN", "test-agent-token")

import deployment_agent  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VALID_BACKUP_KEY = "test-backup-encryption-key-with-at-least-32-chars"
BOUNDARY_32_CHAR_KEY = "a" * 32


def _incompressible_payload(block_count: int = 150) -> bytes:
    """Return deterministic pseudo-random bytes that stay multi-chunk after gzip."""
    return b"".join(hashlib.sha256(index.to_bytes(4, "big")).digest() for index in range(block_count))


def _parse_encrypted_backup(raw: bytes) -> tuple[bytes, list[bytes]]:
    """Split an encrypted backup blob into its 32-byte header and length-prefixed frames."""
    magic = deployment_agent.BACKUP_ENCRYPTION_MAGIC
    assert raw.startswith(magic)
    header_size = len(magic) + 16 + 8
    assert len(raw) > header_size
    header = raw[:header_size]
    frames: list[bytes] = []
    offset = header_size
    while offset < len(raw):
        assert offset + 5 <= len(raw)
        ct_len, is_final = struct.unpack(">IB", raw[offset : offset + 5])
        assert is_final in (0, 1)
        frame_end = offset + 5 + ct_len
        assert frame_end <= len(raw)
        frames.append(raw[offset:frame_end])
        offset = frame_end
    assert offset == len(raw)
    return header, frames


def test_settings_django_db_ssl_require_enables_and_disables_postgres_sslmode() -> None:
    import config.settings as settings_module

    saved_env = {key: os.environ.get(key) for key in ("DATABASE_URL", "DJANGO_DB_SSL_REQUIRE", "DJANGO_DEBUG")}
    try:
        os.environ["DJANGO_DEBUG"] = "1"
        os.environ["DATABASE_URL"] = "postgres://user:pass@db.example.test:5432/appdb"
        os.environ["DJANGO_DB_SSL_REQUIRE"] = "1"
        reloaded = importlib.reload(settings_module)

        assert reloaded.DJANGO_DB_SSL_REQUIRE is True
        assert reloaded.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
        assert reloaded.DATABASES["default"]["OPTIONS"]["sslmode"] == "require"

        os.environ["DJANGO_DB_SSL_REQUIRE"] = "0"
        reloaded = importlib.reload(settings_module)

        assert reloaded.DJANGO_DB_SSL_REQUIRE is False
        assert "sslmode" not in reloaded.DATABASES["default"].get("OPTIONS", {})

        os.environ.pop("DATABASE_URL", None)
        reloaded = importlib.reload(settings_module)

        assert reloaded.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
        assert "sslmode" not in reloaded.DATABASES["default"].get("OPTIONS", {})
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        os.environ.setdefault("DJANGO_DEBUG", "1")
        importlib.reload(settings_module)


def test_parse_database_url_extracts_validated_tls_parameters() -> None:
    parsed = deployment_agent.parse_database_url(
        "postgres://u:p@db.example.test:5432/camp"
        "?sslmode=verify-full"
        "&sslrootcert=/certs/ca.pem"
        "&sslcert=/certs/c.pem"
        "&sslkey=/certs/k.pem"
        "&sslcrl=/certs/crl.pem"
    )

    assert parsed["host"] == "db.example.test"
    assert parsed["port"] == "5432"
    assert parsed["user"] == "u"
    assert parsed["password"] == "p"
    assert parsed["database"] == "camp"
    assert parsed["sslmode"] == "verify-full"
    assert parsed["sslrootcert"] == "/certs/ca.pem"
    assert parsed["sslcert"] == "/certs/c.pem"
    assert parsed["sslkey"] == "/certs/k.pem"
    assert parsed["sslcrl"] == "/certs/crl.pem"


@pytest.mark.parametrize(
    "query",
    [
        "sslmode=bogus",
        "sslmode=verify-full&sslrootcert=/certs/ca.pem%0aevil",
        "sslmode=verify-full&sslcert=/certs/cert%00.pem",
        "sslmode=verify-full&sslkey=/certs/key%0d.pem",
        "sslmode=verify-full&sslcrl=/certs/crl%1b.pem",
    ],
    ids=["invalid-sslmode", "newline-sslrootcert", "nul-sslcert", "cr-sslkey", "esc-sslcrl"],
)
def test_parse_database_url_rejects_invalid_sslmode_and_control_chars(query: str) -> None:
    with pytest.raises(deployment_agent.AgentConfigError):
        deployment_agent.parse_database_url(f"postgres://u:p@db.example.test:5432/camp?{query}")


def test_database_dump_bytes_forwards_tls_env_vars_without_leaking_in_argv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        deployment_agent,
        "DATABASE_URL",
        "postgres://backupuser:super-secret-pass@db.example.test:5432/camp"
        "?sslmode=verify-full"
        "&sslrootcert=/certs/ca.pem"
        "&sslcert=/certs/c.pem"
        "&sslkey=/certs/k.pem"
        "&sslcrl=/certs/crl.pem",
    )
    run_mock = Mock(return_value=Mock(returncode=0, stdout=b"-- pg dump ok\n", stderr=b""))

    with patch("deployment_agent.subprocess.run", run_mock):
        output = deployment_agent.database_dump_bytes()

    assert output == b"-- pg dump ok\n"
    command = run_mock.call_args.args[0]
    env = run_mock.call_args.kwargs["env"]
    assert env["PGPASSWORD"] == "super-secret-pass"
    assert env["PGSSLMODE"] == "verify-full"
    assert env["PGSSLROOTCERT"] == "/certs/ca.pem"
    assert env["PGSSLCERT"] == "/certs/c.pem"
    assert env["PGSSLKEY"] == "/certs/k.pem"
    assert env["PGSSLCRL"] == "/certs/crl.pem"
    for sensitive_or_tls in (
        "super-secret-pass",
        "verify-full",
        "/certs/ca.pem",
        "/certs/c.pem",
        "/certs/k.pem",
        "/certs/crl.pem",
    ):
        assert all(sensitive_or_tls not in arg for arg in command)


@pytest.mark.parametrize(
    "env_value",
    [None, ""],
    ids=["unset", "empty"],
)
def test_backups_stay_plaintext_when_encryption_key_unset_or_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env_value: str | None
) -> None:
    if env_value is None:
        monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    else:
        monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", env_value)
    monkeypatch.setattr(deployment_agent, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(deployment_agent, "database_dump_bytes", lambda: b"-- plain sql dump\n")

    backup_name = deployment_agent.create_backup()
    backup_path = tmp_path / backup_name
    assert backup_name.endswith(".sql.gz")
    assert not backup_name.endswith(".enc")
    assert stat.S_IMODE(backup_path.stat().st_mode) == 0o600
    assert backup_path.read_bytes().startswith(b"\x1f\x8b")
    assert gzip.decompress(backup_path.read_bytes()) == b"-- plain sql dump\n"

    staging = tmp_path / "staging" / "run"
    staging.mkdir(parents=True)
    (staging / "manifest.json").write_text('{"camp": "example.test"}', encoding="utf-8")

    archive_name = deployment_agent.create_backup_archive("staging/run", "daily-test")
    archive_path = tmp_path / archive_name
    assert archive_name.endswith(".tar.gz")
    assert not archive_name.endswith(".enc")
    assert stat.S_IMODE(archive_path.stat().st_mode) == 0o600
    with tarfile.open(archive_path, "r:gz") as archive:
        assert sorted(archive.getnames()) == ["database.sql", "exports/manifest.json"]


@pytest.mark.parametrize(
    "invalid_key",
    [
        "short-key",
        "x" * 31,
        "   ",
        " " * 40,
        " " + ("x" * 31),
        " " + ("x" * 32),
        ("x" * 32) + "\n",
    ],
    ids=[
        "short",
        "31-chars",
        "whitespace-only-short",
        "whitespace-only-long",
        "leading-ws-short",
        "leading-ws-32",
        "trailing-newline",
    ],
)
def test_backup_encryption_rejects_short_or_whitespace_keys(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, invalid_key: str
) -> None:
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", invalid_key)
    monkeypatch.setattr(deployment_agent, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(deployment_agent, "database_dump_bytes", lambda: b"-- sql dump\n")

    with pytest.raises(deployment_agent.AgentConfigError):
        deployment_agent.create_backup()

    staging = tmp_path / "staging" / "run"
    staging.mkdir(parents=True)
    (staging / "export.csv").write_text("col\nval\n", encoding="utf-8")
    with pytest.raises(deployment_agent.AgentConfigError):
        deployment_agent.create_backup_archive("staging/run", "daily-test")

    assert [path for path in tmp_path.iterdir() if path.name != "staging"] == []


def test_open_exclusive_backup_supports_encrypted_suffix_and_0600_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(deployment_agent, "BACKUP_DIR", tmp_path)

    plain_path, plain_handle = deployment_agent.open_exclusive_backup(
        deployment_agent.BackupArtifactCategory.BEFORE_UPDATE
    )
    plain_handle.close()
    enc_path, enc_handle = deployment_agent.open_exclusive_backup(
        deployment_agent.BackupArtifactCategory.ARCHIVE,
        encrypted=True,
    )
    enc_handle.close()

    assert plain_path.name.endswith(".sql.gz")
    assert stat.S_IMODE(plain_path.stat().st_mode) == 0o600
    assert enc_path.name.endswith(".tar.gz.enc")
    assert stat.S_IMODE(enc_path.stat().st_mode) == 0o600


@pytest.mark.parametrize("encryption_key", [VALID_BACKUP_KEY, BOUNDARY_32_CHAR_KEY], ids=["standard-key", "32-chars"])
def test_create_backup_encrypts_sql_dump_and_roundtrips(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, encryption_key: str
) -> None:
    plaintext_sql = b"-- CampTower SQL dump\nCREATE TABLE example_test (id INT);\n" + _incompressible_payload(150)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", encryption_key)
    monkeypatch.setattr(deployment_agent, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(deployment_agent, "BACKUP_ENCRYPTION_CHUNK_BYTES", 1024)
    monkeypatch.setattr(deployment_agent, "database_dump_bytes", lambda: plaintext_sql)

    backup_name = deployment_agent.create_backup()
    backup_path = tmp_path / backup_name
    raw = backup_path.read_bytes()

    assert backup_name.endswith(".sql.gz.enc")
    assert stat.S_IMODE(backup_path.stat().st_mode) == 0o600
    assert raw.startswith(b"\x00CTBKP\x01\x00")
    assert b"CREATE TABLE example_test" not in raw
    assert not raw.startswith(b"\x1f\x8b")
    assert not raw[len(deployment_agent.BACKUP_ENCRYPTION_MAGIC) :].startswith(b"\x1f\x8b")
    with pytest.raises((OSError, gzip.BadGzipFile)):
        gzip.decompress(raw)

    header, frames = _parse_encrypted_backup(raw)
    assert len(header) == 32
    assert len(frames) >= 4

    decrypted_gz = tmp_path / "restored.sql.gz"
    deployment_agent.decrypt_backup_file(backup_path, decrypted_gz, key=encryption_key)
    assert stat.S_IMODE(decrypted_gz.stat().st_mode) == 0o600
    assert gzip.decompress(decrypted_gz.read_bytes()) == plaintext_sql


def test_create_backup_archive_encrypts_tarball_and_roundtrips(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plaintext_sql = b"-- CampTower Archive SQL dump\nINSERT INTO demo_test VALUES (42);\n"
    export_secret_marker = "Ada Example <ada@example.test> secret export payload"
    staging = tmp_path / "staging" / "run"
    staging.mkdir(parents=True)
    (staging / "manifest.json").write_text(f'{{"note": "{export_secret_marker}"}}', encoding="utf-8")

    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", VALID_BACKUP_KEY)
    monkeypatch.setattr(deployment_agent, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(deployment_agent, "database_dump_bytes", lambda: plaintext_sql)

    archive_name = deployment_agent.create_backup_archive("staging/run", "daily-test")
    archive_path = tmp_path / archive_name
    raw = archive_path.read_bytes()

    assert archive_name.endswith(".tar.gz.enc")
    assert stat.S_IMODE(archive_path.stat().st_mode) == 0o600
    assert raw.startswith(b"\x00CTBKP\x01\x00")
    assert b"INSERT INTO demo_test" not in raw
    assert export_secret_marker.encode("utf-8") not in raw

    decrypted_tgz = tmp_path / "restored.tar.gz"
    deployment_agent.decrypt_backup_file(archive_path, decrypted_tgz, key=VALID_BACKUP_KEY)
    with tarfile.open(decrypted_tgz, "r:gz") as archive:
        assert sorted(archive.getnames()) == ["database.sql", "exports/manifest.json"]
        dump_member = archive.extractfile("database.sql")
        manifest_member = archive.extractfile("exports/manifest.json")
        assert dump_member is not None and dump_member.read() == plaintext_sql
        assert manifest_member is not None and export_secret_marker in manifest_member.read().decode("utf-8")


def test_encrypt_backup_stream_and_decrypt_multichunk_roundtrip(tmp_path: Path) -> None:
    payload = _incompressible_payload(120)  # 3840 bytes -> 4 chunks at chunk_size=1024
    assert len(payload) > 3500

    enc_buffer = io.BytesIO()
    deployment_agent.encrypt_backup_stream(
        io.BytesIO(payload),
        enc_buffer,
        VALID_BACKUP_KEY,
        chunk_size=1024,
    )
    raw = enc_buffer.getvalue()
    _header, frames = _parse_encrypted_backup(raw)
    assert len(frames) == 4
    assert [struct.unpack(">IB", frame[:5])[1] for frame in frames] == [0, 0, 0, 1]

    enc_path = tmp_path / "multichunk.bin.enc"
    enc_path.write_bytes(raw)
    out_path = tmp_path / "multichunk.bin"
    deployment_agent.decrypt_backup_file(enc_path, out_path, key=VALID_BACKUP_KEY)

    assert out_path.read_bytes() == payload


@pytest.mark.parametrize(
    "failure_mode",
    [
        "wrong_key",
        "flipped_bit",
        "swapped_chunks",
        "truncated_missing_final",
        "trailing_garbage",
    ],
)
def test_decrypt_backup_security_failures_raise_and_leave_no_partial_output(tmp_path: Path, failure_mode: str) -> None:
    payload = b"chunk-data-" * 360  # 3960 bytes -> 4 chunks at chunk_size=1024
    assert len(payload) > 3500
    enc_buffer = io.BytesIO()
    deployment_agent.encrypt_backup_stream(
        io.BytesIO(payload),
        enc_buffer,
        VALID_BACKUP_KEY,
        chunk_size=1024,
    )
    raw = enc_buffer.getvalue()
    header, frames = _parse_encrypted_backup(raw)
    assert len(frames) == 4

    decrypt_key = VALID_BACKUP_KEY
    tampered_bytes = raw
    if failure_mode == "wrong_key":
        decrypt_key = "wrong-backup-encryption-key-at-least-32-chars"
    elif failure_mode == "flipped_bit":
        mutable = bytearray(raw)
        mutable[len(header) + 5 + 10] ^= 0x01
        tampered_bytes = bytes(mutable)
    elif failure_mode == "swapped_chunks":
        tampered_bytes = header + frames[1] + frames[0] + b"".join(frames[2:])
    elif failure_mode == "truncated_missing_final":
        tampered_bytes = header + b"".join(frames[:-1])
    elif failure_mode == "trailing_garbage":
        tampered_bytes = raw + b"\x00trailing-garbage"

    enc_path = tmp_path / f"{failure_mode}.enc"
    enc_path.write_bytes(tampered_bytes)
    out_dir = tmp_path / f"out-{failure_mode}"
    out_dir.mkdir()
    out_path = out_dir / "decrypted.bin"

    with pytest.raises((RuntimeError, ValueError)):
        deployment_agent.decrypt_backup_file(enc_path, out_path, key=decrypt_key)

    assert not out_path.exists()
    assert list(out_dir.iterdir()) == []


def test_decrypt_backup_cli_writes_0600_guards_overwrite_and_never_logs_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = b"CampTower encrypted CLI backup payload\n" * 40
    enc_path = tmp_path / "backup.sql.gz.enc"
    with enc_path.open("wb") as handle:
        deployment_agent.encrypt_backup_stream(io.BytesIO(payload), handle, VALID_BACKUP_KEY, chunk_size=512)

    out_dir = tmp_path / "cli-out"
    out_dir.mkdir()
    out_path = out_dir / "backup.sql.gz"

    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", VALID_BACKUP_KEY)

    exit_code = deployment_agent.main(["decrypt-backup", "--input", str(enc_path), "--output", str(out_path)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert out_path.read_bytes() == payload
    assert stat.S_IMODE(out_path.stat().st_mode) == 0o600
    assert VALID_BACKUP_KEY not in captured.out
    assert VALID_BACKUP_KEY not in captured.err

    sentinel = b"existing-file-must-not-be-overwritten"
    out_path.write_bytes(sentinel)
    refuse_code = deployment_agent.main(["decrypt-backup", "--input", str(enc_path), "--output", str(out_path)])
    captured = capsys.readouterr()
    assert refuse_code != 0
    assert out_path.read_bytes() == sentinel
    assert VALID_BACKUP_KEY not in captured.out
    assert VALID_BACKUP_KEY not in captured.err

    force_code = deployment_agent.main(
        ["decrypt-backup", "--input", str(enc_path), "--output", str(out_path), "--force"]
    )
    captured = capsys.readouterr()
    assert force_code == 0
    assert out_path.read_bytes() == payload
    assert stat.S_IMODE(out_path.stat().st_mode) == 0o600
    assert VALID_BACKUP_KEY not in captured.out
    assert VALID_BACKUP_KEY not in captured.err

    wrong_key = "wrong-cli-backup-encryption-key-32-chars"
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", wrong_key)
    fail_dir = tmp_path / "cli-fail"
    fail_dir.mkdir()
    fail_out = fail_dir / "failed.sql.gz"
    fail_code = deployment_agent.main(["decrypt-backup", "--input", str(enc_path), "--output", str(fail_out)])
    captured = capsys.readouterr()
    assert fail_code != 0
    assert list(fail_dir.iterdir()) == []
    assert wrong_key not in captured.out
    assert wrong_key not in captured.err

    run_agent_mock = Mock()
    monkeypatch.setattr(deployment_agent, "run_agent", run_agent_mock)
    assert deployment_agent.main([]) == 0
    run_agent_mock.assert_called_once_with()


def test_persistence_migration_prepare_runtime_permissions_hardens_updater_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for rel_dir in ("postgres", "media", "backups", "secrets/webpush", "updater-state"):
        path = tmp_path / rel_dir
        path.mkdir(parents=True, mode=0o755)
        path.chmod(0o755)
    (tmp_path / "media" / "receipt.bin").write_bytes(b"receipt")
    (tmp_path / "backups" / "backup.sql.gz").write_bytes(b"backup")
    (tmp_path / "updater-state" / "status.json").write_text('{"phase":"idle"}', encoding="utf-8")

    chown_mock = Mock()
    monkeypatch.setattr("config.persistence_migration.os.chown", chown_mock)

    prepare_runtime_permissions(tmp_path)

    chowned_targets = {Path(call.args[0]) for call in chown_mock.call_args_list}
    assert all((call.args[1], call.args[2]) == (10001, 10001) for call in chown_mock.call_args_list)
    for expected in (
        tmp_path / "media",
        tmp_path / "media" / "receipt.bin",
        tmp_path / "backups",
        tmp_path / "backups" / "backup.sql.gz",
        tmp_path / "secrets",
        tmp_path / "secrets" / "webpush",
        tmp_path / "updater-state",
        tmp_path / "updater-state" / "status.json",
    ):
        assert expected in chowned_targets
    assert tmp_path / "postgres" not in chowned_targets

    for protected in ("media", "backups", "secrets", "secrets/webpush", "updater-state"):
        assert stat.S_IMODE((tmp_path / protected).stat().st_mode) == 0o700


def test_postgres_backup_script_sets_restrictive_umask_and_permissions(tmp_path: Path) -> None:
    script_path = PROJECT_ROOT / "scripts/postgres-backup.sh"
    script_text = script_path.read_text(encoding="utf-8")

    subprocess.run(["bash", "-n", str(script_path)], check=True)
    assert re.search(r"(?m)^\s*umask\s+077\b", script_text)
    assert re.search(r'chmod\s+0700\s+"\$BACKUP_DIR"', script_text)
    assert re.search(r'chmod\s+0600\s+"\$BACKUP_DIR/\$filename"', script_text)

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker_shim = fake_bin / "docker"
    docker_shim.write_text("#!/usr/bin/env bash\nprintf '%s\\n' '-- fake pg_dump'\n", encoding="utf-8")
    docker_shim.chmod(0o755)

    backup_dir = tmp_path / "backups"
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"
    env["BACKUP_DIR"] = str(backup_dir)
    subprocess.run(["bash", str(script_path)], check=True, env=env, capture_output=True, text=True)

    assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700
    created_files = list(backup_dir.glob("fliegerlager-*.sql.gz"))
    assert len(created_files) == 1
    assert stat.S_IMODE(created_files[0].stat().st_mode) == 0o600


def test_updater_requirements_and_dockerfile_enforce_non_root_and_cryptography_pin() -> None:
    requirements = (PROJECT_ROOT / "requirements-updater.txt").read_text(encoding="utf-8")
    requirement_lines = [
        line.strip() for line in requirements.splitlines() if line.strip() and not line.strip().startswith("#")
    ]
    assert "cryptography>=51.0.1,<52" in requirement_lines

    dockerfile = (PROJECT_ROOT / "Dockerfile.updater").read_text(encoding="utf-8")
    assert "10001" in dockerfile
    assert re.search(r"\b(addgroup|groupadd)\b.*\bupdater\b", dockerfile)
    assert re.search(r"\b(adduser|useradd)\b.*\bupdater\b", dockerfile)
    assert re.search(r"chown\s+-R\s+updater:updater\s+/opt/updater\b", dockerfile)
    assert re.search(r"(?m)^USER\s+updater\b", dockerfile)

    chown_pos = dockerfile.index("updater:updater")
    user_pos = dockerfile.index("USER updater")
    cmd_pos = dockerfile.index("CMD ")
    assert chown_pos < user_pos < cmd_pos


def test_worker_entrypoint_and_dockerfile_install_non_migrating_entrypoint() -> None:
    entrypoint_path = PROJECT_ROOT / "docker/worker-entrypoint.sh"
    assert entrypoint_path.is_file()
    assert stat.S_IMODE(entrypoint_path.stat().st_mode) == 0o755

    entrypoint_text = entrypoint_path.read_text(encoding="utf-8")
    assert entrypoint_text.startswith("#!/usr/bin/env sh\n") or entrypoint_text.startswith("#!/bin/sh\n")
    assert "set -eu" in entrypoint_text
    assert 'exec "$@"' in entrypoint_text
    for forbidden in ("migrate", "bootstrap_roles", "collectstatic", "webpush_keys"):
        assert forbidden not in entrypoint_text

    sh_bin = shutil.which("sh") or "/bin/sh"
    subprocess.run([sh_bin, "-n", str(entrypoint_path)], check=True)
    run_res = subprocess.run(
        [str(entrypoint_path), sh_bin, "-c", "printf '%s' worker-ok"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert run_res.stdout == "worker-ok"

    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "docker/worker-entrypoint.sh /usr/local/bin/worker-entrypoint" in dockerfile
    assert re.search(r"chmod\s+0755\b.*\/usr\/local\/bin\/worker-entrypoint", dockerfile)


@pytest.mark.parametrize("compose_path", ["docker-compose.yml", "deploy/docker-compose.example.yml"])
def test_compose_hardens_worker_mounts_entrypoints_ssl_encryption_and_role_urls(compose_path: str) -> None:
    configuration = yaml.safe_load((PROJECT_ROOT / compose_path).read_text(encoding="utf-8"))
    services = configuration["services"]

    daily_volumes = services["daily-settlement-backup"].get("volumes", [])
    assert not any("/app/src/media" in volume for volume in daily_volumes)
    assert any(":/backups" in volume for volume in daily_volumes)

    workers = ("daily-settlement-backup", "push-worker", "email-worker", "account-recovery-worker")
    for worker_name in workers:
        assert services[worker_name]["entrypoint"] == ["/usr/local/bin/worker-entrypoint"]
        assert (
            services[worker_name]["environment"]["DATABASE_URL"]
            == "${WORKER_DATABASE_URL:-${DATABASE_URL:?DATABASE_URL must be set in .env}}"
        )
        assert services[worker_name]["environment"]["DJANGO_DB_SSL_REQUIRE"] == "${DJANGO_DB_SSL_REQUIRE:-0}"

    assert (
        services["app"]["environment"]["DATABASE_URL"]
        == "${APP_DATABASE_URL:-${DATABASE_URL:?DATABASE_URL must be set in .env}}"
    )
    assert services["app"]["environment"]["DJANGO_DB_SSL_REQUIRE"] == "${DJANGO_DB_SSL_REQUIRE:-0}"

    assert (
        services["updater"]["environment"]["DATABASE_URL"]
        == "${BACKUP_DATABASE_URL:-${DATABASE_URL:?DATABASE_URL must be set in .env}}"
    )
    assert services["updater"]["environment"]["BACKUP_ENCRYPTION_KEY"] == "${BACKUP_ENCRYPTION_KEY:-}"

    for service_name, service in services.items():
        if service_name != "updater":
            assert "BACKUP_ENCRYPTION_KEY" not in service.get("environment", {})


def test_postgres_roles_example_sql_defines_least_privilege_roles() -> None:
    sql_path = PROJECT_ROOT / "deploy/postgres-roles.example.sql"
    assert sql_path.is_file()
    sql_text = sql_path.read_text(encoding="utf-8")

    for role_name in ("camptower_app", "camptower_worker", "camptower_backup"):
        assert re.search(rf"\bCREATE\s+ROLE\s+{role_name}\b", sql_text, re.IGNORECASE)

    assert re.search(r"\bGRANT\s+pg_read_all_data\s+TO\s+camptower_backup\b", sql_text, re.IGNORECASE)
    assert not re.search(
        r"\bGRANT\s+[^;]*\b(?:INSERT|UPDATE|DELETE|TRUNCATE|CREATE|ALTER|DROP|ALL)\b[^;]*\bTO\s+camptower_backup\b",
        sql_text,
        re.IGNORECASE,
    )

    passwords = re.findall(r"\bPASSWORD\s+'([^']*)'", sql_text, re.IGNORECASE)
    assert len(passwords) >= 3
    assert all(password.startswith("replace-with-") for password in passwords)


@pytest.mark.parametrize("env_path", [".env.example", "deploy/.env.example"])
def test_env_examples_document_db_ssl_backup_encryption_and_role_urls(env_path: str) -> None:
    content = (PROJECT_ROOT / env_path).read_text(encoding="utf-8")

    for expected_key in (
        "DJANGO_DB_SSL_REQUIRE=0",
        "BACKUP_ENCRYPTION_KEY=",
        "APP_DATABASE_URL",
        "WORKER_DATABASE_URL",
        "BACKUP_DATABASE_URL",
    ):
        assert expected_key in content
