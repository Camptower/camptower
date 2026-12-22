from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.backends.base import SessionBase
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from .kiosk_security import _recent_attempts, kiosk_client_key
from .models import PasskeyAuthenticationAttempt
from .passkeys import AUTHENTICATION_CHALLENGE_SESSION_KEY

PASSKEY_GLOBAL_CLIENT_KEY = "global"
_CHALLENGE_EXPIRY = "passkey_challenge_expiry"


def limit_anonymous_challenge_session(session: SessionBase) -> None:
    """Cap anonymous sessions without extending a shorter existing deadline."""
    ttl = max(1, int(settings.PASSKEY_ANONYMOUS_SESSION_TTL_SECONDS))
    if session.get_expiry_age() <= ttl:
        return
    # Preserve Django's original expiry policy, including browser close and absolute dates.
    previous = session.get("_session_expiry")
    limit = session.get(_CHALLENGE_EXPIRY)
    if limit is not None and previous == limit["ttl"]:
        previous = limit["previous"]
    session[_CHALLENGE_EXPIRY] = {"previous": previous, "ttl": ttl}
    session.set_expiry(ttl)


def finish_challenge_session(session: SessionBase) -> None:
    """Discard any pending challenge and undo only its own expiry after successful login."""
    session.pop(AUTHENTICATION_CHALLENGE_SESSION_KEY, None)
    limit = session.pop(_CHALLENGE_EXPIRY, None)
    if limit is not None and session.get("_session_expiry") == limit["ttl"]:
        session.set_expiry(limit["previous"])


def _save_attempt(attempt: PasskeyAuthenticationAttempt, timestamps: list[float], *, marker: float) -> None:
    timestamps.append(marker)
    attempt.request_timestamps = timestamps
    attempt.save(update_fields=["request_timestamps", "updated_at"])


def consume_passkey_authentication_challenge_budget(request: HttpRequest) -> bool:
    """Reserve one persistent global and client-bound challenge issuance."""
    now = timezone.now()
    window_seconds = max(1, int(settings.PASSKEY_AUTHENTICATION_REQUEST_WINDOW_SECONDS))
    cutoff = now.timestamp() - window_seconds
    PasskeyAuthenticationAttempt.objects.exclude(client_key=PASSKEY_GLOBAL_CLIENT_KEY).filter(
        updated_at__lt=now - timedelta(seconds=window_seconds)
    ).delete()

    with transaction.atomic():
        global_attempt, _created = PasskeyAuthenticationAttempt.objects.select_for_update().get_or_create(
            client_key=PASSKEY_GLOBAL_CLIENT_KEY
        )
        global_recent = _recent_attempts(global_attempt.request_timestamps, cutoff=cutoff)
        if len(global_recent) >= max(1, int(settings.PASSKEY_AUTHENTICATION_GLOBAL_MAX_REQUESTS)):
            return False

        client_attempt, _created = PasskeyAuthenticationAttempt.objects.select_for_update().get_or_create(
            client_key=kiosk_client_key(request)
        )
        client_recent = _recent_attempts(client_attempt.request_timestamps, cutoff=cutoff)
        if len(client_recent) >= max(1, int(settings.PASSKEY_AUTHENTICATION_CLIENT_MAX_REQUESTS)):
            return False

        marker = now.timestamp()
        _save_attempt(global_attempt, global_recent, marker=marker)
        _save_attempt(client_attempt, client_recent, marker=marker)
    return True
