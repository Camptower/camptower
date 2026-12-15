"""Anonymous, narrowly scoped session exchange for guardian consent access."""

from datetime import datetime
from uuid import UUID

from django import forms
from django.conf import settings
from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .consent_guardian_access import InvalidGuardianAccess, consume_guardian_access
from .feature_controls import feature_enabled
from .models import Camp, CampConsentDefinitionVersion, ConsentGuardianContact, ConsentGuardianInvite

GRANT_SESSION_KEY = "consent_guardian_grant"
PENDING_LINK_SESSION_KEY = "consent_guardian_pending_link"


class GuardianCodeForm(forms.Form):
    ticket_id = forms.UUIDField(label="Einladung")
    code = forms.RegexField(label="Einmalcode", regex=r"\A[0-9]{8}\Z", max_length=8)


def _secure(response: HttpResponse) -> HttpResponse:
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _redeem(request: HttpRequest, ticket_id: UUID, kind: str, secret: str) -> HttpResponse:
    try:
        grant = consume_guardian_access(ticket_id, kind, secret)
    except InvalidGuardianAccess:
        request.session.pop(PENDING_LINK_SESSION_KEY, None)
        messages.error(request, "Der Zugang ist ungültig oder nicht mehr verfügbar.")
        return redirect("consent-guardian-code")
    request.session.cycle_key()
    request.session.pop(PENDING_LINK_SESSION_KEY, None)
    request.session[GRANT_SESSION_KEY] = {
        "ticket_id": str(ticket_id),
        "camp_id": grant.camp_id,
        "profile_id": grant.profile_id,
        "contact_id": grant.contact_id,
        "definition_id": grant.definition_id,
        "expires_at": ConsentGuardianInvite.objects.get(pk=ticket_id).expires_at.isoformat(),
    }
    response = HttpResponse(status=303)
    response["Location"] = "/guardian/portal/"
    return _secure(response)


@never_cache
@require_http_methods(["GET", "POST"])
def guardian_link_redemption(request: HttpRequest, ticket_id: UUID, token: str) -> HttpResponse:
    if request.method == "POST":
        return redirect("consent-guardian-code")
    # Never place the bearer token in the confirmation page or its referrer.
    # Django's default DB session is server-side; reject signed-cookie sessions
    # because they would serialize the pending bearer token into the browser.
    if settings.SESSION_ENGINE == "django.contrib.sessions.backends.signed_cookies":
        return redirect("consent-guardian-code")
    request.session[PENDING_LINK_SESSION_KEY] = {"ticket_id": str(ticket_id), "token": token}
    response = HttpResponse(status=303)
    response["Location"] = "/guardian/access/confirm/"
    return _secure(response)


@never_cache
@require_http_methods(["GET", "POST"])
def guardian_link_confirmation(request: HttpRequest) -> HttpResponse:
    pending = request.session.get(PENDING_LINK_SESSION_KEY)
    if not isinstance(pending, dict):
        return redirect("consent-guardian-code")
    try:
        ticket_id = UUID(pending["ticket_id"])
        token = pending["token"]
        if not isinstance(token, str):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        request.session.pop(PENDING_LINK_SESSION_KEY, None)
        return redirect("consent-guardian-code")
    if request.method == "POST":
        return _redeem(request, ticket_id, "link", token)
    response = render(request, "billing/consent_guardian_redeem.html", {"kind": "link"})
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "strict-origin"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@never_cache
@require_http_methods(["GET", "POST"])
def guardian_code_redemption(request: HttpRequest) -> HttpResponse:
    form = GuardianCodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return _redeem(request, form.cleaned_data["ticket_id"], "code", form.cleaned_data["code"])
    response = render(request, "billing/consent_guardian_redeem.html", {"form": form, "kind": "code"})
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "strict-origin"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@never_cache
@require_GET
def guardian_portal(request: HttpRequest) -> HttpResponse:
    grant = request.session.get(GRANT_SESSION_KEY)
    if not isinstance(grant, dict):
        return redirect("consent-guardian-code")
    try:
        ticket_id = UUID(grant["ticket_id"])
        ticket = (
            ConsentGuardianInvite.objects.select_related(
                "contact__profile__participant", "contact__profile__family_member__guardian", "definition"
            )
            .filter(pk=ticket_id, consumed_at__isnull=False, revoked_at__isnull=True)
            .first()
        )
        if ticket is None:
            request.session.pop(GRANT_SESSION_KEY, None)
            return redirect("consent-guardian-code")
        expires_at = datetime.fromisoformat(grant["expires_at"])
    except (KeyError, TypeError, ValueError):
        request.session.pop(GRANT_SESSION_KEY, None)
        return redirect("consent-guardian-code")
    contact = ticket.contact
    definition = ticket.definition
    participant = contact.profile.participant if contact.profile.participant_id else None
    family_member = contact.profile.family_member if contact.profile.family_member_id else None
    camp_id = participant.camp_id if participant else family_member.guardian.camp_id if family_member else None
    if camp_id is None or camp_id != grant.get("camp_id"):
        request.session.pop(GRANT_SESSION_KEY, None)
        return redirect("consent-guardian-code")
    latest = (
        CampConsentDefinitionVersion.objects.filter(
            camp_id=camp_id, key=definition.key, status=CampConsentDefinitionVersion.Status.PUBLISHED
        )
        .order_by("-version")
        .first()
    )
    if (
        contact.pk != grant.get("contact_id")
        or contact.status != ConsentGuardianContact.Status.VERIFIED
        or definition.pk != grant.get("definition_id")
        or latest is None
        or latest.pk != definition.pk
        or not feature_enabled(Camp.objects.get(pk=camp_id), "consent")
        or ticket.expires_at <= timezone.now()
        or expires_at <= timezone.now()
    ):
        request.session.pop(GRANT_SESSION_KEY, None)
        return redirect("consent-guardian-code")
    response = render(
        request,
        "billing/consent_guardian_portal.html",
        {"contact": contact, "definition": definition, "subject": participant or family_member},
    )
    return _secure(response)
