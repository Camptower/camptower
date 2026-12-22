"""Server side access checks for participants with outstanding camp declarations."""

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden

from .feature_controls import feature_enabled
from .models import Camp, Participant, ParticipantFamilyMember

CONSENT_ACCESS_ROUTES = frozenset(
    {
        "consent-guardian-code",
        "consent-guardian-confirm",
        "consent-guardian-link",
        "consent-guardian-portal",
        "consent-guardian-submit",
        "kiosk-consent",
        "kiosk-consent-settings",
        "central-kiosk-consent",
        "central-kiosk-consent-settings",
        "kiosk-consent-pdf",
        "central-kiosk-consent-pdf",
        "kiosk-consent-submission-attachment",
        "central-kiosk-consent-submission-attachment",
        "kiosk-profile",
        "central-kiosk-profile",
        "kiosk-family-member-profile",
        "central-kiosk-family-member-profile",
        "kiosk-login",
        "central-kiosk-login",
        "kiosk-register",
        "central-kiosk-self-register",
        "kiosk-logout",
        "central-kiosk-logout",
        "kiosk-access",
        "central-kiosk-access",
        "kiosk-pin-recovery-request",
        "kiosk-pin-recovery-sent",
        "kiosk-pin-recovery-confirm",
        "central-kiosk-pin-recovery-request",
        "central-kiosk-pin-recovery-sent",
        "central-kiosk-pin-recovery-confirm",
        "user-guide",
        "kiosk-legal-page",
        "central-kiosk-legal-page",
    }
)


def participant_consent_is_pending(subject: Participant | ParticipantFamilyMember) -> bool:
    """Return whether any required current declaration is unresolved or unapproved."""
    camp = subject.guardian.camp if isinstance(subject, ParticipantFamilyMember) else subject.camp
    if not feature_enabled(camp, "consent"):
        return False
    from .consent_requirements import get_consent_requirements

    return any(
        requirement.status not in {"not_required", "approved"}
        for requirement in get_consent_requirements(subject)
        if requirement.definition.required
    )


def _session_identity(request: HttpRequest, kiosk_mode: str) -> tuple[Participant, Any] | None:
    """Resolve only an authenticated identity already bound to this kiosk mode."""
    from .kiosk_access import KIOSK_MODE_SESSION_KEY
    from .views import _kiosk_family_member, _kiosk_participant

    if request.session.get(KIOSK_MODE_SESSION_KEY) != kiosk_mode:
        return None
    participant = _kiosk_participant(request)
    if participant is None:
        return None
    family_member = _kiosk_family_member(request, participant)
    if request.session.get("kiosk_family_member_id") and family_member is None:
        return None
    return participant, family_member or participant


def restricted_kiosk_response(request: HttpRequest, route_name: str | None) -> HttpResponse | None:
    """Redirect page requests or deny writes when the active participant has open requirements."""
    if not route_name or not route_name.startswith(("kiosk-", "central-kiosk-")):
        return None
    identity = _session_identity(request, "central" if route_name.startswith("central-") else "private")
    if identity is None:
        return None
    participant, subject = identity
    if not participant_consent_is_pending(subject):
        return None
    if route_name in CONSENT_ACCESS_ROUTES:
        # The home menu cannot supply links while required rules block it.
        request.kiosk_consent_pending = True  # type: ignore[attr-defined]
        return None
    if route_name in {"kiosk-home", "central-kiosk-home"} and request.method == "POST":
        if request.POST.get("action") == "pin_change":
            return None
    if request.method in {"GET", "HEAD"}:
        from django.shortcuts import redirect

        return redirect("central-kiosk-consent" if route_name.startswith("central-") else "kiosk-consent")
    return HttpResponseForbidden("Bitte erledige zuerst die erforderlichen Lagerregeln und Unterlagen.")


def consent_gate_transaction(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
    """Lock the camp first and recheck consent before processing a participant mutation."""

    @wraps(view)
    def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if request.method != "POST":
            return view(request, *args, **kwargs)
        route_name = request.resolver_match.url_name if request.resolver_match else None
        if route_name in {"kiosk-home", "central-kiosk-home"} and request.POST.get("action") == "pin_change":
            return view(request, *args, **kwargs)
        identity = _session_identity(request, "central" if (route_name or "").startswith("central-") else "private")
        if identity is None:
            return view(request, *args, **kwargs)
        participant, subject = identity
        if not feature_enabled(participant.camp, "consent"):
            return view(request, *args, **kwargs)
        with transaction.atomic():
            try:
                camp = Camp.objects.select_for_update().get(pk=participant.camp_id, is_active=True)
            except Camp.DoesNotExist:
                return HttpResponseForbidden("Das Lager ist nicht mehr aktiv.")
            # Reload the subject after locking the shared camp publication boundary.
            try:
                if isinstance(subject, ParticipantFamilyMember):
                    subject = ParticipantFamilyMember.objects.select_related("guardian", "guardian__camp").get(
                        pk=subject.pk, guardian_id=participant.pk, is_active=True
                    )
                else:
                    subject = Participant.objects.select_related("camp").get(
                        pk=participant.pk, camp_id=camp.pk, camp__is_active=True, archived_at__isnull=True
                    )
            except (Participant.DoesNotExist, ParticipantFamilyMember.DoesNotExist):
                return HttpResponseForbidden("Die eingeloggte Lageridentität ist nicht mehr aktiv.")
            if participant_consent_is_pending(subject):
                return HttpResponseForbidden("Bitte erledige zuerst die erforderlichen Lagerregeln und Unterlagen.")
            return view(request, *args, **kwargs)

    return wrapped
