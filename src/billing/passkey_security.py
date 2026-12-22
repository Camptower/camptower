from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from .kiosk_security import _recent_attempts, kiosk_client_key
from .models import PasskeyAuthenticationAttempt

PASSKEY_GLOBAL_CLIENT_KEY = "global"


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
