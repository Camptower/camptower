"""Self-service login email change workflow and thin HTTP views."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import BACKEND_SESSION_KEY, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST
from webauthn.helpers.exceptions import WebAuthnException

from config.sso import validate_authelia_account_url

from .email_delivery import (
    has_valid_recipient_email,
    is_email_configuration_usable,
    queue_login_email_change_confirmation_email,
    queue_login_email_change_notice_email,
)
from .kiosk_security import _recent_attempts
from .models import (
    AccountRecoveryToken,
    EmailConfiguration,
    EmailDelivery,
    LoginEmailChangeAttempt,
    LoginEmailChangeLock,
    LoginEmailChangeRequest,
    PasskeyCredential,
    UserProfile,
)
from .passkeys import (
    LOGIN_EMAIL_CHANGE_REAUTH_SESSION_KEY,
    PasskeyCeremonyError,
    begin_passkey_reauthentication,
    finish_passkey_reauthentication,
)

logger = logging.getLogger(__name__)

UserModel = get_user_model()
LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER = "LOGIN_EMAIL_CHANGE_TOKEN"
AUTHELIA_BACKEND_PATH = "billing.auth.AutheliaEmailBackend"
MAX_PASSKEY_REAUTH_REQUEST_BYTES = 64 * 1024
_GLOBAL_LOCK_PK = 1
_CONFIRM_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "strict-origin",
}


@dataclass(frozen=True)
class LoginEmailChangeEligibility:
    """Describe whether an account may change its login email locally."""

    allowed: bool
    reason: str = ""
    external_managed: bool = False
    idp_account_url: str = ""
    can_reauth_password: bool = False
    can_reauth_passkey: bool = False
    email_delivery_available: bool = False


class LoginEmailChangeForm(forms.Form):
    """Collect the desired login email address and optional password re-authentication."""

    new_email = forms.EmailField(
        label="Neue E-Mail-Adresse",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    current_password = forms.CharField(
        label="Aktuelles Passwort",
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def clean_new_email(self) -> str:
        raw_value = self.cleaned_data.get("new_email", "")
        return normalize_login_email(raw_value)


def normalize_login_email(value: str) -> str:
    """Return a trimmed, case-folded, validated email address."""
    normalized = value.strip().casefold()
    validate_email(normalized)
    return normalized


def login_email_change_token_digest(raw_token: str) -> str:
    """Return the SHA-256 lookup digest persisted for one confirmation token."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def target_email_digest(normalized_email: str) -> str:
    """Return a keyed HMAC digest for a normalized target email address."""
    return salted_hmac(
        "billing.login-email-change-target",
        normalized_email,
        secret=settings.SECRET_KEY,
        algorithm="sha256",
    ).hexdigest()


def _safe_idp_account_url() -> str:
    raw_url = getattr(settings, "AUTHELIA_SSO_ACCOUNT_URL", "")
    if not isinstance(raw_url, str):
        return ""
    try:
        return validate_authelia_account_url(raw_url, allow_localhost_http=bool(settings.DEBUG))
    except ImproperlyConfigured:
        return ""


def _is_external_profile_managed(user: User) -> bool:
    return UserProfile.objects.filter(user=user, external_identity_managed=True).exists()


def account_state_fingerprint(user: User) -> str:
    """Snapshot mutable account identity state without persisting reusable credentials."""
    normalized_email = (user.email or "").strip().casefold()
    external_managed = int(_is_external_profile_managed(user))
    payload = f"{user.pk}:{normalized_email}:{user.password}:{user.username}:{external_managed}"
    return salted_hmac(
        "billing.login-email-change-state",
        payload,
        secret=settings.SECRET_KEY,
        algorithm="sha256",
    ).hexdigest()


def login_email_change_eligibility(
    user: Any,
    request: HttpRequest | None = None,
    *,
    session: Mapping[str, Any] | None = None,
) -> LoginEmailChangeEligibility:
    """Evaluate strict fail-closed eligibility for local login email changes.

    Args:
        user: Authenticated or candidate Django user instance.
        request: Optional HTTP request used to read the active session backend.
        session: Optional session mapping override (takes precedence over ``request.session``).

    Returns:
        Frozen eligibility descriptor with reason and allowed re-authentication methods.
    """
    idp_account_url = _safe_idp_account_url()
    if user is None or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return LoginEmailChangeEligibility(allowed=False, reason="inactive_user")

    if bool(getattr(settings, "AUTHELIA_SSO_ENABLED", False)):
        return LoginEmailChangeEligibility(
            allowed=False,
            reason="authelia_sso_enabled",
            external_managed=True,
            idp_account_url=idp_account_url,
        )

    active_session = session if session is not None else getattr(request, "session", None)
    if active_session is not None and active_session.get(BACKEND_SESSION_KEY) == AUTHELIA_BACKEND_PATH:
        return LoginEmailChangeEligibility(
            allowed=False,
            reason="authelia_session",
            external_managed=True,
            idp_account_url=idp_account_url,
        )

    typed_user = cast(User, user)
    if _is_external_profile_managed(typed_user):
        return LoginEmailChangeEligibility(
            allowed=False,
            reason="external_identity_managed",
            external_managed=True,
            idp_account_url=idp_account_url,
        )

    can_reauth_password = bool(typed_user.has_usable_password())
    can_reauth_passkey = bool(
        getattr(settings, "PASSKEY_ENABLED", False) and PasskeyCredential.objects.filter(user=typed_user).exists()
    )
    configuration = EmailConfiguration.load()
    email_delivery_available = is_email_configuration_usable(configuration)

    if not can_reauth_password and not can_reauth_passkey:
        return LoginEmailChangeEligibility(
            allowed=False,
            reason="no_local_factor",
            can_reauth_password=False,
            can_reauth_passkey=False,
            email_delivery_available=email_delivery_available,
        )

    if not email_delivery_available:
        return LoginEmailChangeEligibility(
            allowed=False,
            reason="email_delivery_unavailable",
            can_reauth_password=can_reauth_password,
            can_reauth_passkey=can_reauth_passkey,
            email_delivery_available=False,
        )

    return LoginEmailChangeEligibility(
        allowed=True,
        reason="ok",
        external_managed=False,
        idp_account_url="",
        can_reauth_password=can_reauth_password,
        can_reauth_passkey=can_reauth_passkey,
        email_delivery_available=True,
    )


def _acquire_global_lock() -> LoginEmailChangeLock:
    """Acquire the singleton row lock serializing cross-user email-change mutations."""
    LoginEmailChangeLock.objects.get_or_create(pk=_GLOBAL_LOCK_PK)
    return LoginEmailChangeLock.objects.select_for_update().get(pk=_GLOBAL_LOCK_PK)


def _has_email_conflict(user: User, normalized_email: str) -> bool:
    """Return whether another account already uses the email as email or username."""
    return (
        UserModel.objects.exclude(pk=user.pk)
        .filter(Q(email__iexact=normalized_email) | Q(username__iexact=normalized_email))
        .exists()
    )


def _attempt_scope_key(prefix: str, user_id: int) -> str:
    digest = salted_hmac(
        "billing.login-email-change-rate-limit",
        f"{prefix}:{user_id}",
        secret=settings.SECRET_KEY,
        algorithm="sha256",
    ).hexdigest()
    return f"{prefix}:{digest}"


def _check_rate_limit(prefix: str, user_id: int, *, maximum: int, window_seconds: int) -> tuple[bool, int]:
    """Check a persistent sliding-window limit without recording a new attempt."""
    now = timezone.now()
    cutoff = now.timestamp() - window_seconds
    scope_key = _attempt_scope_key(prefix, user_id)
    attempt = LoginEmailChangeAttempt.objects.filter(scope_key=scope_key).first()
    if attempt is None:
        return True, 0
    recent = _recent_attempts(attempt.attempt_timestamps, cutoff=cutoff)
    if len(recent) >= maximum:
        retry_after = max(1, int(window_seconds - (now.timestamp() - min(recent))) + 1)
        return False, retry_after
    return True, 0


def _record_rate_limit_attempt(prefix: str, user_id: int, *, maximum: int, window_seconds: int) -> tuple[bool, int]:
    """Atomically check and record one sliding-window attempt."""
    now = timezone.now()
    cutoff = now.timestamp() - window_seconds
    scope_key = _attempt_scope_key(prefix, user_id)
    with transaction.atomic():
        attempt, _created = LoginEmailChangeAttempt.objects.select_for_update().get_or_create(scope_key=scope_key)
        recent = _recent_attempts(attempt.attempt_timestamps, cutoff=cutoff)
        if len(recent) >= maximum:
            attempt.attempt_timestamps = recent
            attempt.save(update_fields=["attempt_timestamps", "updated_at"])
            retry_after = max(1, int(window_seconds - (now.timestamp() - min(recent))) + 1)
            return False, retry_after
        recent.append(now.timestamp())
        attempt.attempt_timestamps = recent
        attempt.save(update_fields=["attempt_timestamps", "updated_at"])
    return True, 0


def _request_limit_config() -> tuple[int, int]:
    return (
        max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_MAX_REQUESTS", 5))),
        max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_REQUEST_WINDOW_SECONDS", 900))),
    )


def _reauth_limit_config() -> tuple[int, int]:
    return (
        max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_REAUTH_MAX_FAILURES", 5))),
        max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_REAUTH_WINDOW_SECONDS", 300))),
    )


def _consume_passkey_reauth_proof(user: User, session: Any) -> bool:
    """Consume and validate a single-use session proof created by passkey re-auth."""
    proof = session.pop(LOGIN_EMAIL_CHANGE_REAUTH_SESSION_KEY, None)
    if not isinstance(proof, dict):
        return False
    if proof.get("user_id") != user.pk or proof.get("method") != "passkey":
        return False
    verified_at = proof.get("verified_at")
    if not isinstance(verified_at, int) or isinstance(verified_at, bool):
        return False
    ttl = max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_REAUTH_TTL_SECONDS", 300)))
    age = int(time.time()) - verified_at
    if age < 0 or age > ttl:
        return False
    credential_id = proof.get("credential_id")
    state_fingerprint = proof.get("account_state_fingerprint")
    if (
        not isinstance(credential_id, int)
        or isinstance(credential_id, bool)
        or not isinstance(state_fingerprint, str)
        or not constant_time_compare(state_fingerprint, account_state_fingerprint(user))
    ):
        return False
    return bool(
        getattr(settings, "PASSKEY_ENABLED", False)
        and PasskeyCredential.objects.filter(pk=credential_id, user=user).exists()
    )


def _confirm_url(request: HttpRequest | None = None) -> str:
    path = reverse("account-email-change-confirm", kwargs={"token": LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER})
    origin = str(getattr(settings, "ACCOUNT_RECOVERY_PUBLIC_ORIGIN", "")).rstrip("/")
    if origin:
        return f"{origin}{path}"
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def active_login_email_change_request(user: User) -> LoginEmailChangeRequest | None:
    """Return the user's current active login email change request, if any."""
    now = timezone.now()
    return (
        LoginEmailChangeRequest.objects.filter(
            user=user,
            used_at__isnull=True,
            cancelled_at__isnull=True,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .order_by("-created_at", "-pk")
        .first()
    )


def latest_failed_login_email_change_delivery(user: User) -> EmailDelivery | None:
    """Return the latest failed confirmation delivery when no newer active request exists."""
    latest_req = LoginEmailChangeRequest.objects.filter(user=user).order_by("-created_at", "-pk").first()
    if latest_req is None or latest_req.used_at is not None:
        return None
    if latest_req.cancelled_at is None:
        return None
    return (
        EmailDelivery.objects.filter(
            login_email_change=latest_req,
            status=EmailDelivery.Status.FAILED,
        )
        .order_by("-updated_at", "-pk")
        .first()
    )


def login_email_change_profile_context(user: User, request: HttpRequest) -> dict[str, Any]:
    """Return template context for the login email section on the profile page."""
    eligibility = login_email_change_eligibility(user, request=request)
    pending_request = active_login_email_change_request(user)
    failed_delivery = None if pending_request is not None else latest_failed_login_email_change_delivery(user)
    return {
        "login_email_eligibility": eligibility,
        "login_email_pending_request": pending_request,
        "login_email_failed_delivery": failed_delivery,
    }


def _cancel_active_requests_locked(user: User, *, now: Any) -> int:
    return LoginEmailChangeRequest.objects.filter(
        user=user,
        used_at__isnull=True,
        cancelled_at__isnull=True,
    ).update(
        cancelled_at=now,
        token_digest=None,
        expires_at=None,
        updated_at=now,
    )


@transaction.atomic
def create_login_email_change_request(
    *,
    user: User,
    new_email: str,
    reauth_method: str,
    request: HttpRequest | None = None,
) -> LoginEmailChangeRequest:
    """Atomically supersede any active request, persist a new one, and queue confirmation email."""
    normalized_new_email = normalize_login_email(new_email)
    _acquire_global_lock()
    locked_user = UserModel.objects.select_for_update().get(pk=user.pk)
    eligibility = login_email_change_eligibility(locked_user, request=request)
    if not eligibility.allowed:
        raise PermissionError(eligibility.reason)
    current_normalized = (locked_user.email or "").strip().casefold()
    if normalized_new_email == current_normalized:
        raise ValidationError("Die neue E-Mail-Adresse entspricht bereits deiner aktuellen Adresse.")
    if _has_email_conflict(locked_user, normalized_new_email):
        raise ValidationError("Diese E-Mail-Adresse wird bereits von einem anderen Konto verwendet.")

    now = timezone.now()
    _cancel_active_requests_locked(locked_user, now=now)
    change_request = LoginEmailChangeRequest.objects.create(
        user=locked_user,
        previous_email=current_normalized,
        new_email=normalized_new_email,
        target_email_digest=target_email_digest(normalized_new_email),
        account_state_fingerprint=account_state_fingerprint(locked_user),
        reauth_method=reauth_method,
    )
    confirm_link = _confirm_url(request)
    display_name = locked_user.get_full_name() or locked_user.get_username()
    timeout_minutes = max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_TIMEOUT_SECONDS", 1800)) // 60)
    queue_login_email_change_confirmation_email(
        recipient_email=normalized_new_email,
        recipient_name=display_name,
        subject="Neue Anmelde-E-Mail-Adresse bestätigen",
        body=(
            f"Für dein CampTower-Konto {locked_user.get_username()} wurde eine Änderung der "
            "Anmelde-E-Mail-Adresse angefordert.\n\n"
            f"Bitte bestätige die neue Adresse innerhalb von {timeout_minutes} Minuten über diesen Link:\n"
            f"{confirm_link}\n\n"
            "Wenn du diese Änderung nicht angefordert hast, kannst du diese E-Mail ignorieren."
        ),
        login_email_change=change_request,
    )
    return change_request


@transaction.atomic
def activate_login_email_change_token(request_id: int, *, recipient_email: str | None = None) -> str | None:
    """Derive a confirmation bearer token for an active request without storing it in plaintext."""
    _acquire_global_lock()
    initial = LoginEmailChangeRequest.objects.filter(pk=request_id).values("user_id").first()
    if initial is None:
        return None
    locked_user = UserModel.objects.select_for_update().filter(pk=initial["user_id"]).first()
    if locked_user is None or not locked_user.is_active:
        return None
    if bool(getattr(settings, "AUTHELIA_SSO_ENABLED", False)) or _is_external_profile_managed(locked_user):
        return None

    change_request = LoginEmailChangeRequest.objects.select_for_update().filter(pk=request_id).first()
    now = timezone.now()
    if (
        change_request is None
        or change_request.used_at is not None
        or change_request.cancelled_at is not None
        or (change_request.expires_at is not None and change_request.expires_at <= now)
    ):
        return None

    if recipient_email is not None:
        try:
            normalized_recipient = normalize_login_email(recipient_email)
        except ValidationError:
            return None
        if normalized_recipient != change_request.new_email.casefold():
            return None

    if not constant_time_compare(change_request.account_state_fingerprint, account_state_fingerprint(locked_user)):
        return None
    if _has_email_conflict(locked_user, change_request.new_email.casefold()):
        return None

    if change_request.expires_at is None:
        timeout_seconds = max(1, int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_TIMEOUT_SECONDS", 1800)))
        change_request.expires_at = now + timedelta(seconds=timeout_seconds)

    raw_token = salted_hmac(
        "billing.login-email-change-token",
        (
            f"{change_request.pk}:{change_request.user_id}:{change_request.target_email_digest}:"
            f"{change_request.account_state_fingerprint}:{change_request.expires_at.isoformat()}"
        ),
        secret=settings.SECRET_KEY,
        algorithm="sha256",
    ).hexdigest()
    change_request.token_digest = login_email_change_token_digest(raw_token)
    change_request.save(update_fields=["token_digest", "expires_at", "updated_at"])
    return raw_token


@transaction.atomic
def invalidate_login_email_change_request(request_id: int) -> None:
    """Cancel an active request after permanent delivery failure or invalidation."""
    _acquire_global_lock()
    initial = LoginEmailChangeRequest.objects.filter(pk=request_id).values("user_id").first()
    if initial is None:
        return
    UserModel.objects.select_for_update().filter(pk=initial["user_id"]).first()
    change_request = LoginEmailChangeRequest.objects.select_for_update().filter(pk=request_id).first()
    if change_request is None or change_request.used_at is not None or change_request.cancelled_at is not None:
        return
    now = timezone.now()
    change_request.cancelled_at = now
    change_request.token_digest = None
    change_request.expires_at = None
    change_request.save(update_fields=["cancelled_at", "token_digest", "expires_at", "updated_at"])


def _find_valid_request(raw_token: str) -> LoginEmailChangeRequest | None:
    now = timezone.now()
    change_request = (
        LoginEmailChangeRequest.objects.select_related("user")
        .filter(
            token_digest=login_email_change_token_digest(raw_token),
            used_at__isnull=True,
            cancelled_at__isnull=True,
            expires_at__gt=now,
        )
        .first()
    )
    if change_request is None:
        return None
    user = change_request.user
    if not user.is_active or _is_external_profile_managed(user):
        return None
    if not constant_time_compare(change_request.account_state_fingerprint, account_state_fingerprint(user)):
        return None
    if _has_email_conflict(user, change_request.new_email.casefold()):
        return None
    return change_request


def _apply_confirm_headers(response: HttpResponse) -> HttpResponse:
    for header, value in _CONFIRM_HEADERS.items():
        response[header] = value
    return response


def _rate_limited_response(
    request: HttpRequest,
    *,
    form: LoginEmailChangeForm,
    eligibility: LoginEmailChangeEligibility,
    pending_request: LoginEmailChangeRequest | None,
    retry_after: int,
    error_message: str,
) -> HttpResponse:
    form.add_error(None, error_message)
    response = render(
        request,
        "billing/account_email_change.html",
        {
            "form": form,
            "eligibility": eligibility,
            "pending_request": pending_request,
        },
        status=429,
    )
    response["Retry-After"] = str(max(1, retry_after))
    return response


def _is_externally_blocked_for_management(request: HttpRequest, user: User) -> bool:
    if bool(getattr(settings, "AUTHELIA_SSO_ENABLED", False)):
        return True
    if request.session.get(BACKEND_SESSION_KEY) == AUTHELIA_BACKEND_PATH:
        return True
    return _is_external_profile_managed(user)


@never_cache
@login_required
@sensitive_post_parameters("current_password")
@require_http_methods(["GET", "POST"])
def account_email_change(request: HttpRequest) -> HttpResponse:
    """Display or submit a self-service login email change request for the current user."""
    user = cast(User, request.user)
    eligibility = login_email_change_eligibility(user, request=request)
    if not eligibility.allowed:
        return HttpResponseForbidden("Die Änderung der Anmelde-E-Mail-Adresse ist für dieses Konto nicht verfügbar.")

    pending_request = active_login_email_change_request(user)
    form = LoginEmailChangeForm(request.POST if request.method == "POST" else None)
    if request.method == "GET":
        return render(
            request,
            "billing/account_email_change.html",
            {
                "form": form,
                "eligibility": eligibility,
                "pending_request": pending_request,
            },
        )

    req_max, req_window = _request_limit_config()
    reauth_max, reauth_window = _reauth_limit_config()
    allowed_reauth, reauth_retry = _check_rate_limit(
        "reauth_fail", user.pk, maximum=reauth_max, window_seconds=reauth_window
    )
    if not allowed_reauth:
        return _rate_limited_response(
            request,
            form=form,
            eligibility=eligibility,
            pending_request=pending_request,
            retry_after=reauth_retry,
            error_message="Zu viele fehlgeschlagene Bestätigungsversuche. Bitte versuche es später erneut.",
        )

    allowed_req, req_retry = _check_rate_limit("request_create", user.pk, maximum=req_max, window_seconds=req_window)
    if not allowed_req:
        return _rate_limited_response(
            request,
            form=form,
            eligibility=eligibility,
            pending_request=pending_request,
            retry_after=req_retry,
            error_message="Zu viele Änderungsanfragen. Bitte versuche es später erneut.",
        )

    if not form.is_valid():
        # Consume any unused passkey proof only after explicit re-auth check path? Better not on typo.
        return render(
            request,
            "billing/account_email_change.html",
            {
                "form": form,
                "eligibility": eligibility,
                "pending_request": pending_request,
            },
        )

    password = form.cleaned_data.get("current_password") or ""
    reauth_method: str | None = None
    if password:
        if eligibility.can_reauth_password and user.check_password(password):
            reauth_method = LoginEmailChangeRequest.ReauthMethod.PASSWORD
        else:
            _record_rate_limit_attempt("reauth_fail", user.pk, maximum=reauth_max, window_seconds=reauth_window)
            form.add_error("current_password", "Das aktuelle Passwort ist nicht korrekt.")
    elif _consume_passkey_reauth_proof(user, request.session):
        reauth_method = LoginEmailChangeRequest.ReauthMethod.PASSKEY
    else:
        form.add_error(
            None,
            "Bitte bestätige die Änderung mit deinem aktuellen Passwort oder einem Passkey.",
        )

    if reauth_method is None:
        return render(
            request,
            "billing/account_email_change.html",
            {
                "form": form,
                "eligibility": eligibility,
                "pending_request": pending_request,
            },
        )

    new_email = form.cleaned_data["new_email"]
    current_normalized = (user.email or "").strip().casefold()
    if new_email == current_normalized:
        form.add_error("new_email", "Die neue E-Mail-Adresse entspricht bereits deiner aktuellen Adresse.")
        return render(
            request,
            "billing/account_email_change.html",
            {
                "form": form,
                "eligibility": eligibility,
                "pending_request": pending_request,
            },
        )
    if _has_email_conflict(user, new_email):
        form.add_error("new_email", "Diese E-Mail-Adresse wird bereits von einem anderen Konto verwendet.")
        return render(
            request,
            "billing/account_email_change.html",
            {
                "form": form,
                "eligibility": eligibility,
                "pending_request": pending_request,
            },
        )

    allowed_req, req_retry = _record_rate_limit_attempt(
        "request_create", user.pk, maximum=req_max, window_seconds=req_window
    )
    if not allowed_req:
        return _rate_limited_response(
            request,
            form=form,
            eligibility=eligibility,
            pending_request=pending_request,
            retry_after=req_retry,
            error_message="Zu viele Änderungsanfragen. Bitte versuche es später erneut.",
        )

    try:
        create_login_email_change_request(
            user=user,
            new_email=new_email,
            reauth_method=reauth_method,
            request=request,
        )
    except PermissionError:
        return HttpResponseForbidden("Die Änderung der Anmelde-E-Mail-Adresse ist für dieses Konto nicht verfügbar.")
    except ValidationError as error:
        form.add_error("new_email", error.messages[0])
        return render(
            request,
            "billing/account_email_change.html",
            {
                "form": form,
                "eligibility": eligibility,
                "pending_request": pending_request,
            },
        )

    logger.info(
        "login_email_change_requested",
        extra={"event": "login_email_change_requested", "user_id": user.pk, "reauth_method": reauth_method},
    )
    messages.success(request, "Ein Bestätigungslink wurde für die neue E-Mail-Adresse vorgemerkt.")
    return redirect("account-email-change")


@never_cache
@login_required
@require_POST
def account_email_change_cancel(request: HttpRequest) -> HttpResponse:
    """Cancel the authenticated user's active login email change request."""
    user = cast(User, request.user)
    if not user.is_active or _is_externally_blocked_for_management(request, user):
        return HttpResponseForbidden("Die Änderung der Anmelde-E-Mail-Adresse ist für dieses Konto nicht verfügbar.")

    with transaction.atomic():
        _acquire_global_lock()
        locked_user = UserModel.objects.select_for_update().get(pk=user.pk)
        _cancel_active_requests_locked(locked_user, now=timezone.now())

    logger.info(
        "login_email_change_cancelled",
        extra={"event": "login_email_change_cancelled", "user_id": user.pk},
    )
    messages.success(request, "Die offene E-Mail-Änderungsanfrage wurde abgebrochen.")
    return redirect("account-email-change")


@never_cache
@login_required
@require_POST
def account_email_change_passkey_options(request: HttpRequest) -> HttpResponse:
    """Return user-bound WebAuthn re-authentication options for login email change."""
    user = cast(User, request.user)
    eligibility = login_email_change_eligibility(user, request=request)
    if not eligibility.allowed or not eligibility.can_reauth_passkey:
        return JsonResponse({"error": "Passkey-Bestätigung ist für dieses Konto nicht verfügbar."}, status=403)
    try:
        options_json = begin_passkey_reauthentication(user, request.session)
    except (PasskeyCeremonyError, ImproperlyConfigured):
        return JsonResponse({"error": "Passkey-Bestätigung konnte nicht gestartet werden."}, status=400)
    return HttpResponse(options_json, content_type="application/json")


@never_cache
@login_required
@require_POST
def account_email_change_passkey_verify(request: HttpRequest) -> JsonResponse:
    """Verify a fresh passkey assertion and store a short-lived single-use re-auth proof."""
    user = cast(User, request.user)
    eligibility = login_email_change_eligibility(user, request=request)
    if not eligibility.allowed or not eligibility.can_reauth_passkey:
        return JsonResponse({"error": "Passkey-Bestätigung ist für dieses Konto nicht verfügbar."}, status=403)
    if request.content_type != "application/json" or len(request.body) > MAX_PASSKEY_REAUTH_REQUEST_BYTES:
        return JsonResponse({"error": "Ungültige Anfrage."}, status=400)
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Ungültige Anfrage."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"error": "Ungültige Anfrage."}, status=400)

    credential_data = payload.get("credential", payload)
    if not isinstance(credential_data, dict):
        return JsonResponse({"error": "Ungültige Passkey-Antwort."}, status=400)
    try:
        finish_passkey_reauthentication(user, request.session, credential_data)
    except (PasskeyCeremonyError, WebAuthnException, ImproperlyConfigured):
        return JsonResponse({"error": "Passkey-Bestätigung fehlgeschlagen."}, status=400)
    return JsonResponse({"verified": True})


@transaction.atomic
def _confirm_locked_request(
    *,
    raw_token: str,
    session_user_id: int | None,
) -> tuple[str, User | None]:
    """Atomically confirm a login email change token under strict lock ordering.

    Returns a ``(status, target_user)`` tuple where ``status`` is one of
    ``"confirmed"``, ``"forbidden"``, or ``"invalid"``.
    """
    if bool(getattr(settings, "AUTHELIA_SSO_ENABLED", False)):
        return "forbidden", None
    digest = login_email_change_token_digest(raw_token)
    _acquire_global_lock()
    initial = LoginEmailChangeRequest.objects.filter(token_digest=digest).values("pk", "user_id").first()
    if initial is None:
        return "invalid", None
    locked_user = UserModel.objects.select_for_update().filter(pk=initial["user_id"]).first()
    if locked_user is None or not locked_user.is_active:
        return "invalid", None
    if _is_external_profile_managed(locked_user):
        return "forbidden", None
    if session_user_id is not None and session_user_id != locked_user.pk:
        return "invalid", None

    now = timezone.now()
    change_request = (
        LoginEmailChangeRequest.objects.select_for_update()
        .filter(
            pk=initial["pk"],
            token_digest=digest,
            used_at__isnull=True,
            cancelled_at__isnull=True,
            expires_at__gt=now,
        )
        .first()
    )
    if change_request is None:
        return "invalid", None
    if not constant_time_compare(change_request.account_state_fingerprint, account_state_fingerprint(locked_user)):
        return "invalid", None
    normalized_new_email = change_request.new_email.casefold()
    if _has_email_conflict(locked_user, normalized_new_email):
        return "invalid", None

    previous_email = (locked_user.email or "").strip().casefold()
    locked_user.email = normalized_new_email
    locked_user.save(update_fields=["email"])

    change_request.used_at = now
    change_request.token_digest = None
    change_request.save(update_fields=["used_at", "token_digest", "updated_at"])

    # Invalidate pending password recovery tokens bound to the previous email address.
    recovery_ids = list(
        AccountRecoveryToken.objects.select_for_update()
        .filter(
            kind=AccountRecoveryToken.Kind.USER_PASSWORD,
            user=locked_user,
            used_at__isnull=True,
        )
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    if recovery_ids:
        AccountRecoveryToken.objects.filter(pk__in=recovery_ids).update(
            used_at=now,
            token_digest=None,
            expires_at=None,
            updated_at=now,
        )

    if previous_email and has_valid_recipient_email(previous_email):
        display_name = locked_user.get_full_name() or locked_user.get_username()
        queue_login_email_change_notice_email(
            recipient_email=previous_email,
            recipient_name=display_name,
            subject="Deine Anmelde-E-Mail-Adresse wurde geändert",
            body=(
                f"Die Anmelde-E-Mail-Adresse für dein CampTower-Konto {locked_user.get_username()} "
                f"wurde soeben auf {normalized_new_email} geändert.\n\n"
                "Falls du diese Änderung nicht selbst vorgenommen hast, wende dich umgehend an deine "
                "Administration."
            ),
        )

    return "confirmed", locked_user


@require_http_methods(["GET", "POST"])
def account_email_change_confirm(request: HttpRequest, token: str) -> HttpResponse:
    """Confirm a pending login email change token via explicit CSRF-protected POST."""
    if bool(getattr(settings, "AUTHELIA_SSO_ENABLED", False)):
        return _apply_confirm_headers(
            HttpResponseForbidden("Die Änderung der Anmelde-E-Mail-Adresse ist für dieses Konto nicht verfügbar.")
        )
    if request.user.is_authenticated and _is_externally_blocked_for_management(request, request.user):
        return _apply_confirm_headers(
            HttpResponseForbidden("Die Änderung der Anmelde-E-Mail-Adresse ist für dieses Konto nicht verfügbar.")
        )

    if request.method == "GET":
        change_request = _find_valid_request(token)
        if change_request is None:
            return _apply_confirm_headers(render(request, "billing/account_email_change_invalid.html", status=400))
        if request.user.is_authenticated and request.user.pk != change_request.user_id:
            return _apply_confirm_headers(render(request, "billing/account_email_change_invalid.html", status=400))
        return _apply_confirm_headers(
            render(
                request,
                "billing/account_email_change_confirm.html",
                {"change_request": change_request},
            )
        )

    session_user_id = request.user.pk if request.user.is_authenticated else None
    status, target_user = _confirm_locked_request(raw_token=token, session_user_id=session_user_id)
    if status == "forbidden":
        return _apply_confirm_headers(
            HttpResponseForbidden("Die Änderung der Anmelde-E-Mail-Adresse ist für dieses Konto nicht verfügbar.")
        )
    if status != "confirmed" or target_user is None:
        return _apply_confirm_headers(render(request, "billing/account_email_change_invalid.html", status=400))

    logger.info(
        "login_email_change_confirmed",
        extra={"event": "login_email_change_confirmed", "user_id": target_user.pk},
    )
    if request.user.is_authenticated and request.user.pk == target_user.pk:
        request.session.cycle_key()
        messages.success(request, "Deine Anmelde-E-Mail-Adresse wurde geändert.")
        return _apply_confirm_headers(redirect("own-profile"))
    messages.success(request, "Deine Anmelde-E-Mail-Adresse wurde geändert. Bitte melde dich mit der neuen Adresse an.")
    return _apply_confirm_headers(redirect("login"))
