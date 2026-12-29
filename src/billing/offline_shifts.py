"""One private, non-financial shift request. No general form replay or offline authority."""

import hashlib
import hmac
import json
import re
import secrets
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from math import ceil
from typing import Protocol

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpRequest, JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .consent_requirements import get_consent_requirements
from .feature_controls import feature_enabled
from .kiosk_access import (
    KIOSK_FAMILY_MEMBER_SESSION_KEY,
    KIOSK_MODE_SESSION_KEY,
    KIOSK_PARTICIPANT_SESSION_KEY,
    kiosk_access_from_request,
)
from .kiosk_security import KIOSK_PIN_FINGERPRINT_SESSION_KEY, kiosk_pin_fingerprint
from .models import Camp, CampKioskAccess, OfflineShiftOperation, Participant, ParticipantPin, Shift, ShiftAssignment

# Only these exact public labels and times can appear after a cold start.
CATEGORIES = ("Küche", "Abwasch", "Spüldienst", "Reinigung", "Platzdienst", "Aufbau", "Abbau")
State = OfflineShiftOperation.State


@dataclass(frozen=True)
class Grant:
    """Trusted tenant + restore generation, current authorization revision and upper time limit."""

    tenant: str
    generation: str
    revision: str
    camp_id: int
    participant_id: int
    until: datetime


@dataclass(frozen=True)
class Claim(Grant):
    operation: str
    digest: str


class Authority(Protocol):
    """No production adapter until tenant isolation and serialized admission are available."""

    def current(self, camp_id: int, participant_id: int) -> Grant | None:
        """Return the live authority for this exact actor, denying access by default."""
        return None

    def admit(self, claim: Claim) -> Claim | None:
        """Authorize this single claim or refuse it, even with an existing grant."""
        return None


def authority() -> Authority | None:
    adapter = getattr(settings, "OFFLINE_SHIFT_AUTHORITY", None)
    if isinstance(adapter, type) or not all(callable(getattr(adapter, name, None)) for name in ("current", "admit")):
        return None
    return adapter


def _digest(purpose: str, *parts: object) -> str:
    return salted_hmac(
        "billing.offline-shifts.v1." + purpose,
        json.dumps(parts, separators=(",", ":"), default=str),
        algorithm="sha256",
    ).hexdigest()


def logout_tag(request: HttpRequest) -> str:
    """Local cleanup only, never accepted as a credential or used to select a claim."""
    return _digest("logout", request.session.session_key)


def eligible(actor: Participant, today: date) -> bool:
    if actor.is_child or actor.is_companion or not actor.birth_date or actor.birth_date > today:
        return False
    return (actor.age_on(today) or 0) >= 18


@dataclass(frozen=True)
class Identity:
    actor: Participant
    owner: str
    authorization: str
    grant: Grant
    until: datetime


def _identity(request: HttpRequest, provider: Authority) -> Identity:
    """Re-read the database session and current rights under the same locks as the claim."""
    access = getattr(request, "kiosk_access", None)
    actor_id = request.session.get(KIOSK_PARTICIPANT_SESSION_KEY)
    if not access or not request.session.session_key or not isinstance(actor_id, int):
        raise PermissionDenied
    camp = Camp.objects.select_for_update().get(pk=access.camp_id, is_active=True, kiosk_maintenance_enabled=False)
    CampKioskAccess.objects.select_for_update().get(camp=camp, generation=access.generation)
    actor = Participant.objects.select_for_update().get(pk=actor_id, camp=camp, archived_at__isnull=True)
    pin = ParticipantPin.objects.select_for_update().get(participant=actor)
    session = Session.objects.select_for_update().get(session_key=request.session.session_key)
    values = session.get_decoded()
    device = getattr(request, "kiosk_grant_key", "")
    today = timezone.localdate()
    if (
        not device
        or not kiosk_access_from_request(request)
        or not camp.starts_on
        or not camp.ends_on
        or not camp.starts_on <= today <= camp.ends_on
        or values.get(KIOSK_MODE_SESSION_KEY) != "private"
        or values.get(KIOSK_FAMILY_MEMBER_SESSION_KEY)
        or values.get(KIOSK_PARTICIPANT_SESSION_KEY) != actor.pk
        or pin.is_locked
        or pin.must_set_pin
        or not pin.pin_hash
        or values.get(KIOSK_PIN_FINGERPRINT_SESSION_KEY) != kiosk_pin_fingerprint(pin.pin_hash)
        or not eligible(actor, today)
        or not feature_enabled(camp, "shifts")
    ):
        raise PermissionDenied
    consent = feature_enabled(camp, "consent")
    requirements = get_consent_requirements(actor) if consent else []
    if any(r.definition.required and r.status not in {"approved", "not_required"} for r in requirements):
        raise PermissionDenied
    grant = provider.current(camp.pk, actor.pk)
    if (
        not grant
        or not grant.tenant
        or not grant.generation
        or not grant.revision
        or grant.camp_id != camp.pk
        or grant.participant_id != actor.pk
        or timezone.is_naive(grant.until)
    ):
        raise PermissionDenied
    day_end = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min))
    until = min(day_end.astimezone(UTC), session.expire_date, grant.until.astimezone(UTC))
    if until <= timezone.now():
        raise PermissionDenied
    owner = _digest("owner", grant.tenant, grant.generation, camp.pk, access.generation, actor.pk, device, "private")
    authorization = _digest(
        "authorization",
        owner,
        grant.revision,
        request.session.session_key,
        pin.pin_hash,
        list(
            camp.feature_overrides.select_for_update()
            .filter(feature_id__in=["shifts", "consent"])
            .order_by("pk")
            .values_list("pk", "enabled", "updated_at")
        ),
        consent,
        [(r.definition.pk, r.status, r.submission.pk if r.submission else None) for r in requirements],
    )
    return Identity(actor, owner, authorization, grant, until)


def _version(shift: Shift) -> str:
    return _digest(
        "offer",
        shift.pk,
        shift.camp_id,
        shift.date,
        shift.start_time,
        shift.end_time,
        shift.name,
        shift.description,
        shift.required_slots,
        shift.assignment_revision,
        shift.updated_at,
    )


def _key(op: OfflineShiftOperation, purpose: str) -> str:
    return _digest(purpose, op.pk, op.owner, op.authorization)


def _reply(*, status: int = 200, **fields: object) -> JsonResponse:
    return JsonResponse({"schema": 1, **fields}, status=status)


def _unique_local_minute(day: date, clock: time) -> bool:
    """The short view cannot disambiguate skipped/repeated hours or show seconds."""
    local = timezone.make_aware(datetime.combine(day, clock))
    return (
        not clock.second
        and not clock.microsecond
        and local.replace(fold=0).utcoffset() == local.replace(fold=1).utcoffset()
    )


def _prepare(request: HttpRequest, identity: Identity) -> JsonResponse:
    # Ten elapsed minutes, even when the local clock moves back an hour.
    now = timezone.now().astimezone(UTC)
    local = timezone.localtime(now)
    today = local.date()
    window = timedelta(minutes=10)
    recent = OfflineShiftOperation.objects.filter(owner=identity.owner, created_at__gt=now - window)
    if recent.count() >= 10:
        retry = recent.earliest("created_at").created_at + window - now
        response = _reply(error="rate_limit", status=429)
        response["Retry-After"] = str(max(1, ceil(retry.total_seconds())))
        return response
    schedule = []
    offers = []
    versions = {}
    shifts = (
        Shift.objects.filter(
            camp_id=identity.actor.camp_id,
            date=today,
            name__in=CATEGORIES,
            start_time__gt=local.time(),
            end_time__isnull=False,
        )
        .order_by("start_time", "pk")
        .prefetch_related("assignments")
    )
    counts = Counter((s.name, s.start_time, s.end_time) for s in shifts)
    for shift in shifts:
        if not shift.start_time or not shift.end_time or shift.end_time <= shift.start_time:
            continue
        key = (shift.name, shift.start_time, shift.end_time)
        if (
            counts[key] != 1
            or shift.name not in CATEGORIES
            or shift.description
            or not _unique_local_minute(today, shift.start_time)
            or not _unique_local_minute(today, shift.end_time)
        ):
            continue
        # A cold start must not reveal a person's assignments by omission.
        slot = {
            "category": shift.name,
            "start": shift.start_time.isoformat(timespec="minutes"),
            "end": shift.end_time.isoformat(timespec="minutes"),
        }
        schedule.append(slot)
        assignments = list(shift.assignments.all())
        if len(assignments) >= shift.required_slots or any(
            a.offered_for_exchange or a.participant_id == identity.actor.pk for a in assignments
        ):
            continue
        ref = secrets.token_hex(16)
        versions[ref] = [shift.pk, _version(shift)]
        offers.append({"choice": ref, **slot})
    if not offers:
        return _reply(
            state="empty", owner=identity.owner, logout_tag=logout_tag(request), schedule=schedule, server_time=now
        )
    # Never accept a client-created journal ID. Expired, unused preparations cannot be recreated.
    OfflineShiftOperation.objects.filter(
        owner=identity.owner, state=State.PREPARED, expires_at__lt=now - timedelta(days=1)
    ).delete()
    op = OfflineShiftOperation.objects.create(
        owner=identity.owner,
        authorization=identity.authorization,
        offers=versions,
        expires_at=min(identity.until, now + window),
    )
    return _reply(
        owner=op.owner,
        logout_tag=logout_tag(request),
        schedule=schedule,
        server_time=now,
        operation=op.pk.hex,
        offers=offers,
        expires_at=op.expires_at,
        device_key=_key(op, "proof"),
        data_key=_key(op, "data"),
    )


def _result(op: OfflineShiftOperation) -> JsonResponse:
    return _reply(
        operation=op.pk.hex,
        state=op.state,
        resolved_at=op.resolved_at.astimezone(UTC) if op.resolved_at else None,
        choice=op.choice,
    )


def _finish(op: OfflineShiftOperation, state: State, choice: str = "") -> JsonResponse:
    op.state = state
    op.choice = choice
    op.offers = {}
    op.resolved_at = timezone.now()
    op.save()
    return _result(op)


def _admission(request: HttpRequest, provider: Authority, data: dict[str, str]) -> Claim | None:
    """Release all local locks before asking for the one-shot admission. Revalidate on use."""
    with transaction.atomic():
        identity = _identity(request, provider)
        op = OfflineShiftOperation.objects.get(pk=data["operation"], owner=identity.owner)
        if not _valid_proof(op, "claim", data):
            raise PermissionDenied
        choice = data["choice"]
        if (
            op.state != State.PREPARED
            or op.authorization != identity.authorization
            or choice not in op.offers
            or timezone.now() >= op.expires_at
        ):
            return None
        claim = Claim(
            identity.grant.tenant,
            identity.grant.generation,
            identity.grant.revision,
            identity.actor.camp_id,
            identity.actor.pk,
            min(op.expires_at, identity.until, timezone.now() + timedelta(seconds=30)),
            op.pk.hex,
            _digest("claim", op.authorization, choice, op.offers[choice]),
        )
    if provider.admit(claim) != claim or timezone.now() >= claim.until:
        raise PermissionDenied
    return claim


def _claim(
    request: HttpRequest,
    provider: Authority,
    op: OfflineShiftOperation,
    identity: Identity,
    choice: str,
    claim: Claim | None,
) -> JsonResponse:
    from .views import _book_open_kiosk_shifts

    if choice not in op.offers:
        return _reply(error="unknown_choice", status=422)
    if not claim or claim.digest != _digest("claim", op.authorization, choice, op.offers[choice]):
        raise PermissionDenied
    pk, version = op.offers[choice]
    shift = Shift.objects.select_for_update().filter(pk=pk, camp_id=identity.actor.camp_id).first()
    if (
        not shift
        or _version(shift) != version
        or not shift.start_time
        or shift.date != timezone.localdate()
        or shift.start_time <= timezone.localtime().time()
        or Shift.objects.filter(
            camp_id=shift.camp_id,
            date=shift.date,
            name=shift.name,
            start_time=shift.start_time,
            end_time=shift.end_time,
        )
        .exclude(pk=shift.pk)
        .exists()
    ):
        return _finish(op, State.CONFLICT, choice)
    if (
        _identity(request, provider).authorization != op.authorization
        or timezone.now() >= claim.until
        or shift.start_time <= timezone.localtime().time()
    ):
        raise PermissionDenied
    # Reuse the open-slot command, never the interactive exchange path.
    booked, _ = _book_open_kiosk_shifts(identity.actor, [pk], shift.date)
    if not booked:
        return _finish(op, State.CONFLICT, choice)
    op.assignment_id = ShiftAssignment.objects.get(shift=shift, participant=identity.actor, family_member=None).pk
    # Roll back BOTH the assignment and journal if a wait crossed a permission boundary.
    current = _identity(request, provider)
    if (
        op.authorization != current.authorization
        or timezone.now() >= claim.until
        or shift.start_time <= timezone.localtime().time()
    ):
        raise PermissionDenied
    return _finish(op, State.COMMITTED, choice)


def _valid_proof(op: OfflineShiftOperation, action: str, data: dict[str, str]) -> bool:
    if (
        not op.challenge
        or op.challenge != data["challenge"]
        or op.challenge_until is None
        or timezone.now() >= op.challenge_until
    ):
        return False
    message = f"1:{op.pk.hex}:{op.challenge}:{action}:{data['choice']}"
    expected = hmac.new(bytes.fromhex(_key(op, "proof")), message.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, data["proof"])


def _operate(
    request: HttpRequest, provider: Authority, action: str, data: dict[str, str], claim: Claim | None
) -> JsonResponse:
    identity = _identity(request, provider)
    if action == "context":
        return _reply(owner=identity.owner, csrf=get_token(request), server_time=timezone.now())
    if action == "prepare":
        return _prepare(request, identity)

    op = OfflineShiftOperation.objects.select_for_update().get(pk=data["operation"], owner=identity.owner)
    if action == "challenge":
        op.challenge = secrets.token_hex(16)
        op.challenge_until = timezone.now() + timedelta(seconds=60)
        op.save(update_fields=["challenge", "challenge_until"])
        return _reply(operation=op.pk.hex, challenge=op.challenge)
    if not _valid_proof(op, action, data):
        raise PermissionDenied
    op.challenge = ""
    op.challenge_until = None
    op.save(update_fields=["challenge", "challenge_until"])

    choice = data["choice"]
    if op.state != State.PREPARED:
        if action == "claim" and choice != op.choice:
            return _reply(error="key_reused", status=409)
        return _result(op)
    if action == "abort":
        return _finish(op, State.ABORTED)
    if op.authorization != identity.authorization or timezone.now() >= op.expires_at:
        return _reply(operation=op.pk.hex, state="review")
    if action == "status":
        return _reply(operation=op.pk.hex, state="prepared", data_key=_key(op, "data"))
    return _claim(request, provider, op, identity, choice, claim)


@never_cache
@require_http_methods(["GET", "POST"])
def api(request: HttpRequest, action: str) -> JsonResponse:
    provider = authority()
    if provider is None or action not in {"context", "prepare", "challenge", "status", "claim", "abort"}:
        raise Http404
    if (action == "context") != (request.method == "GET"):
        return _reply(error="method", status=405)
    data = {}
    if request.method == "POST":
        if request.content_type != "application/json" or len(request.body) > 1024:
            return _reply(error="invalid", status=400)
        try:
            data = json.loads(request.body)
        except (ValueError, RecursionError):
            return _reply(error="invalid", status=400)
        expected = {} if action == "prepare" else {"operation": 32}
        if action not in {"prepare", "challenge"}:
            expected.update(challenge=32, proof=64, choice=32 if action == "claim" else 0)
        if (
            not isinstance(data, dict)
            or data.keys() != expected.keys()
            or any(
                not isinstance(data[k], str) or not re.fullmatch(rf"[a-f0-9]{{{length}}}", data[k])
                for k, length in expected.items()
            )
        ):
            return _reply(error="invalid", status=400)
    try:
        claim = _admission(request, provider, data) if action == "claim" else None
        with transaction.atomic():
            return _operate(request, provider, action, data, claim)
    except (
        PermissionDenied,
        Camp.DoesNotExist,
        CampKioskAccess.DoesNotExist,
        Participant.DoesNotExist,
        ParticipantPin.DoesNotExist,
        Session.DoesNotExist,
        OfflineShiftOperation.DoesNotExist,
    ):
        return _reply(error="access", status=403)
    except TimeoutError:
        return _reply(error="unavailable", status=503)
