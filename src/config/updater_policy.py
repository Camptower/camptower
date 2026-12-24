"""Atomic, versioned operator overrides for bounded updater settings."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

VERSION = 1
DEFAULTS: dict[str, int | str | float] = {
    "UPDATE_ENVIRONMENT": "prod",
    "UPDATE_HEALTH_TIMEOUT": 180,
    "LOG_LEVEL": "INFO",
    "MAX_AGENT_CONCURRENT_REQUESTS": 8,
    "AGENT_READ_TIMEOUT_SECONDS": 10.0,
    "MAX_AGENT_BODY_BYTES": 1048576,
    "PORTAINER_REQUEST_TIMEOUT_SECONDS": 10.0,
    "MAX_REGISTRY_RESPONSE_BYTES": 16777216,
    "RECOVERY_CONVERGENCE_TIMEOUT_SECONDS": 30.0,
    "RECOVERY_CONVERGENCE_INITIAL_BACKOFF_SECONDS": 1.0,
    "RECOVERY_CONVERGENCE_MAX_BACKOFF_SECONDS": 5.0,
    "PORTAINER_STARTUP_TIMEOUT_SECONDS": 30.0,
    "PORTAINER_STARTUP_INITIAL_BACKOFF_SECONDS": 1.0,
    "PORTAINER_STARTUP_MAX_BACKOFF_SECONDS": 5.0,
}
BOUNDS: dict[str, tuple[float, float]] = {
    "UPDATE_HEALTH_TIMEOUT": (10, 1800),
    "MAX_AGENT_CONCURRENT_REQUESTS": (2, 16),
    "AGENT_READ_TIMEOUT_SECONDS": (2, 30),
    "MAX_AGENT_BODY_BYTES": (65536, 2097152),
    "PORTAINER_REQUEST_TIMEOUT_SECONDS": (1, 120),
    "MAX_REGISTRY_RESPONSE_BYTES": (1048576, 33554432),
    "RECOVERY_CONVERGENCE_TIMEOUT_SECONDS": (1, 600),
    "RECOVERY_CONVERGENCE_INITIAL_BACKOFF_SECONDS": (0.1, 30),
    "RECOVERY_CONVERGENCE_MAX_BACKOFF_SECONDS": (0.1, 60),
    "PORTAINER_STARTUP_TIMEOUT_SECONDS": (1, 600),
    "PORTAINER_STARTUP_INITIAL_BACKOFF_SECONDS": (0.1, 30),
    "PORTAINER_STARTUP_MAX_BACKOFF_SECONDS": (0.1, 60),
}
ENVIRONMENTS = {"prod": ("prod",), "staging": ("prod", "staging"), "dev": ("prod", "staging", "dev")}


class PolicyStorageError(RuntimeError):
    """Persisted policy is corrupt, unsupported, or cannot be read safely."""


class StaleRevision(ValueError):
    """Submitted updater-policy revision is stale."""


@dataclass(frozen=True)
class Snapshot:
    revision: int
    values: dict[str, int | str | float]
    overrides: dict[str, int | str | float]
    can_rollback: bool


def validate_overrides(overrides: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(overrides, dict) or set(overrides) - set(DEFAULTS):
        raise ValueError("Unknown updater settings.")
    result = dict(baseline)
    for key, value in overrides.items():
        if key == "LOG_LEVEL":
            valid = isinstance(value, str) and value in {"INFO", "WARNING", "ERROR"}
        elif key == "UPDATE_ENVIRONMENT":
            valid = isinstance(value, str) and value in ENVIRONMENTS
            ceiling = baseline.get("UPDATE_ENVIRONMENT", "prod")
            valid = valid and value in ENVIRONMENTS.get(str(ceiling), ("prod",))
        else:
            minimum, maximum = BOUNDS[key]
            valid = isinstance(value, (int, float)) and not isinstance(value, bool) and minimum <= value <= maximum
            if key in {
                "UPDATE_HEALTH_TIMEOUT",
                "MAX_AGENT_CONCURRENT_REQUESTS",
                "MAX_AGENT_BODY_BYTES",
                "MAX_REGISTRY_RESPONSE_BYTES",
            }:
                valid = valid and isinstance(value, int)
        if not valid:
            raise ValueError(f"Invalid value for {key}.")
        result[key] = value
    for prefix in ("RECOVERY_CONVERGENCE", "PORTAINER_STARTUP"):
        group_keys = {f"{prefix}_TIMEOUT_SECONDS", f"{prefix}_INITIAL_BACKOFF_SECONDS", f"{prefix}_MAX_BACKOFF_SECONDS"}
        if not (set(overrides) & group_keys):
            continue
        timeout = result[f"{prefix}_TIMEOUT_SECONDS"]
        initial = result[f"{prefix}_INITIAL_BACKOFF_SECONDS"]
        maximum = result[f"{prefix}_MAX_BACKOFF_SECONDS"]
        if initial > timeout or maximum > timeout or maximum < initial:
            raise ValueError(f"Invalid {prefix} timeout/backoff relationship.")
    return result


class UpdaterPolicyStore:
    def __init__(self, path: Path, *, baseline: dict[str, Any], ceiling: str):
        self.path = path
        self.baseline = dict(baseline)
        self.ceiling = ceiling
        if ceiling not in ENVIRONMENTS:
            raise ValueError("Invalid deployment channel.")

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        """Coordinate processes sharing this Linux updater state volume."""
        import fcntl

        try:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(self.path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "r+b") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                yield
        except OSError as error:
            raise PolicyStorageError("Cannot persist updater settings.") from error

    def _read(self) -> dict[str, Any]:
        try:
            if self.path.is_symlink():
                raise ValueError
            try:
                with self.path.open("rb") as handle:
                    raw = handle.read(131073)
            except FileNotFoundError:
                return {"version": VERSION, "revision": 0, "overrides": {}, "previous": None, "audit": []}
            if len(raw) > 131072:
                raise ValueError
            document = json.loads(raw)
            if not isinstance(document, dict) or set(document) != {
                "version",
                "revision",
                "overrides",
                "previous",
                "audit",
            }:
                raise ValueError
            if type(document["version"]) is not int or document["version"] != VERSION:
                raise ValueError
            revision = document["revision"]
            if type(revision) is not int or not 1 <= revision < 2**63:
                raise ValueError
            validate_overrides(document["overrides"], self.baseline)
            validate_overrides(document["previous"], self.baseline)
            audit = document["audit"]
            if not isinstance(audit, list) or len(audit) != min(revision, 100):
                raise ValueError
            for index, item in enumerate(audit, start=revision - len(audit) + 1):
                if (
                    not isinstance(item, dict)
                    or set(item) != {"actor_id", "revision", "changed_at", "action", "changed"}
                    or type(item["actor_id"]) is not int
                    or not 0 < item["actor_id"] < 2**63
                    or type(item["revision"]) is not int
                    or item["revision"] != index
                    or item["action"] not in ("save", "reset", "rollback", "restart")
                    or (item["action"] == "restart" and item["changed"] != [])
                    or not isinstance(item["changed"], list)
                    or item["changed"] != sorted(set(item["changed"]) & DEFAULTS.keys())
                ):
                    raise ValueError
                datetime.fromisoformat(item["changed_at"])
            return document
        except (OSError, ValueError, TypeError, RecursionError) as error:
            raise PolicyStorageError("Updater settings storage is invalid or unavailable.") from error

    def snapshot(self) -> Snapshot:
        doc = self._read()
        values = validate_overrides(doc["overrides"], self.baseline)
        return Snapshot(doc["revision"], values, dict(doc["overrides"]), doc["previous"] is not None)

    def _write(self, document: dict[str, Any]) -> None:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as stream:
            temp = Path(stream.name)
            try:
                json.dump(document, stream, sort_keys=True, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(temp, self.path)
                directory = os.open(self.path.parent, os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                temp.unlink(missing_ok=True)

    def change(self, *, expected_revision: int, actor_id: int, action: str, overrides: dict[str, Any]) -> Snapshot:
        if (
            type(actor_id) is not int
            or not 0 < actor_id < 2**63
            or type(expected_revision) is not int
            or not 0 <= expected_revision < 2**63 - 1
        ):
            raise ValueError("Invalid audit actor or revision.")
        if action not in ("save", "reset", "rollback") or not isinstance(overrides, dict):
            raise ValueError("Invalid action.")
        with self._exclusive():
            doc = self._read()
            if doc["revision"] != expected_revision:
                raise StaleRevision
            old = doc["overrides"]
            if action == "save":
                if not overrides:
                    raise ValueError("No changes.")
                new = {**old, **overrides}
            elif action == "reset":
                if overrides:
                    raise ValueError("Reset requires empty values.")
                new = {}
            else:
                if overrides or doc.get("previous") is None:
                    raise ValueError("Rollback is unavailable.")
                new = doc["previous"]
            validate_overrides(new, self.baseline)
            doc.update(revision=expected_revision + 1, overrides=new, previous=old)
            doc["audit"].append(
                {
                    "revision": doc["revision"],
                    "actor_id": actor_id,
                    "action": action,
                    "changed": sorted(k for k in DEFAULTS if old.get(k) != new.get(k)),
                    "changed_at": datetime.now(UTC).isoformat(),
                }
            )
            doc["audit"] = doc["audit"][-100:]
            self._write(doc)
            return Snapshot(
                doc["revision"], validate_overrides(new, self.baseline), dict(new), doc.get("previous") is not None
            )

    def save(self, *, expected_revision: int, actor_id: int, overrides: dict[str, Any]) -> Snapshot:
        return self.change(expected_revision=expected_revision, actor_id=actor_id, action="save", overrides=overrides)

    def reset(self, *, expected_revision: int, actor_id: int) -> Snapshot:
        return self.change(expected_revision=expected_revision, actor_id=actor_id, action="reset", overrides={})

    def rollback(self, *, expected_revision: int, actor_id: int) -> Snapshot:
        return self.change(expected_revision=expected_revision, actor_id=actor_id, action="rollback", overrides={})

    def record_restart(self, *, expected_revision: int, actor_id: int) -> Snapshot:
        """Consume the confirmed revision without moving the rollback slot."""
        if (
            type(actor_id) is not int
            or not 0 < actor_id < 2**63
            or type(expected_revision) is not int
            or not 0 <= expected_revision < 2**63 - 1
        ):
            raise ValueError("Invalid audit actor or revision.")
        with self._exclusive():
            doc = self._read()
            if doc["revision"] != expected_revision:
                raise StaleRevision
            doc["revision"] += 1
            doc["audit"].append(
                {
                    "revision": doc["revision"],
                    "actor_id": actor_id,
                    "action": "restart",
                    "changed": [],
                    "changed_at": datetime.now(UTC).isoformat(),
                }
            )
            doc["audit"] = doc["audit"][-100:]
            self._write(doc)
            return Snapshot(
                doc["revision"],
                validate_overrides(doc["overrides"], self.baseline),
                dict(doc["overrides"]),
                doc.get("previous") is not None,
            )
