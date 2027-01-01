"""Choose one camp's DATEV source and append explicitly reviewed revisions."""

import json
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.contrib.auth.models import User
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.crypto import salted_hmac

from .datev_export import DatevExportConfig
from .datev_validation import parse_profile
from .models import Camp, DatevProfileRevision

Action = DatevProfileRevision.Action
PREVIEW_SALT = "billing.datev-profile.preview"
Profile = dict[str, Any]


class ProfileConflict(Exception):
    """The operator must reload before deciding on a changed profile."""


def _unique_keys(items: list[tuple[str, Any]]) -> dict[str, Any]:
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("Doppelter Schlüssel in der DATEV-Konfiguration.")
    return values


def external_profile(camp: Camp) -> Profile:
    """Read only the selected profile. A missing key must never select another camp."""
    try:
        profiles = json.loads(settings.DATEV_EXPORT_CONFIG or "{}", object_pairs_hook=_unique_keys)
    except (json.JSONDecodeError, RecursionError):
        raise ValueError("Die DATEV-Konfiguration ist kein gültiges JSON.") from None
    if not isinstance(profiles, dict) or str(camp.pk) not in profiles:
        raise ValueError("Für dieses Lager fehlt die DATEV-Konfiguration.")
    profile = profiles[str(camp.pk)]
    if not isinstance(profile, dict):
        raise ValueError("DATEV-Konfiguration prüfen. Kopfzeile oder Kontierungsregeln sind ungültig.")
    return profile


def _digest(*values: object) -> str:
    encoded = json.dumps(values, sort_keys=True, separators=(",", ":"))
    return salted_hmac("billing.datev-profile", encoded, algorithm="sha256").hexdigest()


@dataclass(frozen=True)
class ProfileState:
    camp: Camp
    current: DatevProfileRevision | None

    @classmethod
    def load(cls, camp: Camp) -> "ProfileState":
        return cls(camp, DatevProfileRevision.objects.filter(camp=camp).first())

    @property
    def managed(self) -> bool:
        return bool(self.current and self.current.action != Action.FALLBACK)

    @property
    def revision(self) -> int:
        return self.current.revision if self.current else 0

    def profile(self) -> Profile:
        if self.current and self.managed:
            return self.current.profile
        return external_profile(self.camp)

    def export_config(self) -> DatevExportConfig:
        """Keep legacy validation for ENV. Corrupt local snapshots never fall back implicitly."""
        return parse_profile(self.profile(), strict=self.managed)

    def stamp(self) -> str:
        """Detect a changed source between displaying the form and submission."""
        try:
            source = _digest(self.profile())
        except (ValueError, RecursionError):
            source = "unavailable"
        return _digest(self.camp.pk, self.camp.name, self.camp.year, self.revision, source)

    def baseline(self, actor_id: int, session: str | None) -> str:
        return _digest(self.stamp(), actor_id, session)

    def preview(self, baseline: str, action: str, profile: Profile) -> str:
        """Sign only the validated camp snapshot, never the deployment configuration."""
        if action not in Action.values or (action == Action.FALLBACK and not self.managed):
            raise ValueError("Diese Aktion ist für das Profil nicht verfügbar.")
        parse_profile(profile)
        return signing.dumps([baseline, action, profile], salt=PREVIEW_SALT, compress=True)


def read_preview(ticket: str, baseline: str) -> tuple[str, Profile]:
    try:
        expected, action, profile = signing.loads(ticket, salt=PREVIEW_SALT, max_age=300)
    except signing.BadSignature:
        raise ProfileConflict from None
    if baseline != expected:
        raise ProfileConflict
    return action, profile


@transaction.atomic
def activate_profile(*, camp_id: int, actor_id: int, session: str | None, ticket: str, password: str) -> None:
    """Lock the actor and the camp, including the first write when no revision exists."""
    actor = User.objects.select_for_update().filter(pk=actor_id, is_active=True, is_superuser=True).first()
    if actor is None:
        raise PermissionDenied
    if not actor.has_usable_password() or not actor.check_password(password):
        raise ValueError("Bitte bestätige mit deinem aktuellen lokalen Passwort.")
    camp = Camp.objects.select_for_update().filter(pk=camp_id).first()
    if camp is None:
        raise ProfileConflict
    state = ProfileState.load(camp)
    action, profile = read_preview(ticket, state.baseline(actor_id, session))
    if action in (Action.IMPORT, Action.FALLBACK):
        try:
            current_source = _digest(external_profile(camp))
        except (ValueError, RecursionError):
            raise ProfileConflict from None
        if current_source != _digest(profile):
            raise ProfileConflict
    parse_profile(profile)
    DatevProfileRevision.objects.create(
        camp=camp,
        actor_id=actor_id,
        revision=state.revision + 1,
        action=action,
        profile={} if action == Action.FALLBACK else profile,
    )
