"""Anonymous, narrowly scoped session exchange for guardian consent access."""

from datetime import datetime
from uuid import UUID

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .consent_answers import bound_consent_form_values, consent_answer_fields
from .consent_guardian_access import InvalidGuardianAccess, consume_guardian_access, guardian_link_is_valid
from .consent_payloads import ConsentPayloadValidationError, validate_consent_payload
from .consent_requirements import current_guardian_submission
from .consent_uploads import (
    ConsentCampAttachmentQuotaExceeded,
    enforce_camp_attachment_quota,
    lock_camp_attachment_quota,
)
from .exporters import _allow_same_origin_pdf_preview
from .feature_controls import feature_enabled
from .models import (
    Camp,
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentSubmission,
)

GRANT_SESSION_KEY = "consent_guardian_grant"
PENDING_LINK_SESSION_KEY = "consent_guardian_pending_link"


class GuardianCodeForm(forms.Form):
    ticket_id = forms.UUIDField(
        label="Einladung",
        help_text=(
            "Kopiere die Einladungskennung aus der E-Mail. "
            "Sie hat fünf Gruppen aus Buchstaben und Ziffern im Format 8-4-4-4-12."
        ),
        error_messages={
            "required": "Bitte gib die Einladungskennung ein.",
            "invalid": "Übernimm die vollständige Einladungskennung mit den Bindestrichen.",
        },
        widget=forms.TextInput(attrs={"autocapitalize": "none", "spellcheck": "false"}),
    )
    code = forms.RegexField(
        label="Einmalcode",
        regex=r"\A[0-9]{8}\Z",
        max_length=8,
        strip=False,
        help_text="Gib alle acht Ziffern aus der E-Mail ein, auch eine Null am Anfang.",
        error_messages={
            "required": "Bitte gib den Einmalcode ein.",
            "invalid": "Der Einmalcode besteht aus genau acht Ziffern ohne Leerzeichen.",
            "max_length": "Der Einmalcode besteht aus genau acht Ziffern ohne Leerzeichen.",
        },
        # A visible, pasteable text field, but never send a previous code back in HTML.
        widget=forms.PasswordInput(attrs={"type": "text", "autocomplete": "one-time-code", "inputmode": "numeric"}),
    )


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
    if not guardian_link_is_valid(ticket_id, token):
        return _secure(redirect("consent-guardian-code"))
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
    form = GuardianCodeForm(request.POST if request.method == "POST" else None)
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
            .filter(
                pk=ticket_id,
                consumed_at__isnull=False,
                revoked_at__isnull=True,
                invalidated_at__isnull=True,
            )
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
    return _render_guardian_portal(request, contact, definition)


def _render_guardian_portal(
    request: HttpRequest,
    contact: ConsentGuardianContact,
    definition: CampConsentDefinitionVersion,
    *,
    field_errors: dict[str, list[str]] | None = None,
    upload_error: str = "",
    status: int = 422,
) -> HttpResponse:
    """Render the portal after its contact and definition scope have been validated."""
    submissions = ConsentSubmission.objects.filter(profile=contact.profile, definition=definition)
    latest_submission = submissions.defer("attachment_data").order_by("-revision").first()
    visible_submission = current_guardian_submission(submissions)
    same_contact_submission = bool(visible_submission and visible_submission.guardian_contact_id == contact.pk)
    submitted_answers = visible_submission.answers if same_contact_submission and visible_submission is not None else {}
    form_values = {}
    if field_errors is not None:
        form_values = bound_consent_form_values(definition, request.POST)
    elif visible_submission is not None and visible_submission.status == ConsentSubmission.Status.REJECTED:
        form_values = submitted_answers
    errors = field_errors or {}
    form_fields = consent_answer_fields(definition, form_values, errors, portal=True)
    submitted_fields = [
        {
            "field": field,
            "value": (
                ("Ja" if submitted_answers.get(field["key"]) else "Nein")
                if field["type"] == "checkbox"
                else submitted_answers.get(field["key"], "")
            ),
        }
        for field in definition.form_schema
        if same_contact_submission
    ]
    attachment_label = None
    if same_contact_submission and visible_submission is not None:
        attachment_label = {
            "application/pdf": "PDF",
            "image/jpeg": "JPEG",
            "image/png": "PNG",
        }.get(visible_submission.attachment_content_type)
    response = render(
        request,
        "billing/consent_guardian_portal.html",
        {
            "contact": contact,
            "definition": definition,
            "subject": contact.profile.participant or contact.profile.family_member,
            "submission": visible_submission,
            "same_contact_submission": same_contact_submission,
            "can_submit": visible_submission is None or visible_submission.status == ConsentSubmission.Status.REJECTED,
            "previous_submission": latest_submission.pk if latest_submission else 0,
            "form_fields": form_fields,
            "form_errors": field_errors is not None,
            "general_errors": errors.get("__all__", []),
            "upload_error": upload_error,
            "accepted": field_errors is not None and request.POST.get("accept") == "yes",
            "submitted_fields": submitted_fields,
            "attachment_label": attachment_label,
        },
        status=status if field_errors is not None else 200,
    )
    response = _secure(response)
    # This page posts CSRF-protected forms. strict-origin retains browser Origin
    # checks while keeping the token-free path and page contents out of referrers.
    response["Referrer-Policy"] = "strict-origin"
    return response


def _guardian_submission_context(
    request: HttpRequest,
    *,
    lock: bool = True,
) -> tuple[Camp, ConsentGuardianContact, CampConsentDefinitionVersion] | None:
    """Resolve the current ticket scope, optionally locking rows in write order."""
    grant = request.session.get(GRANT_SESSION_KEY)
    if not isinstance(grant, dict):
        return None
    try:
        ticket_id = UUID(grant["ticket_id"])
        camp_id = int(grant["camp_id"])
        profile_id = int(grant["profile_id"])
        contact_id = int(grant["contact_id"])
        definition_id = int(grant["definition_id"])
        session_expires_at = datetime.fromisoformat(grant["expires_at"])
    except (KeyError, TypeError, ValueError):
        return None
    if not timezone.is_aware(session_expires_at):
        return None

    initial = (
        ConsentGuardianInvite.objects.select_related(
            "contact__profile__participant", "contact__profile__family_member__guardian"
        )
        .filter(pk=ticket_id)
        .first()
    )
    if initial is None:
        return None
    profile = initial.contact.profile
    if profile.participant_id is not None:
        participant = profile.participant
        resolved_camp_id = participant.camp_id if participant is not None else None
    elif profile.family_member_id is not None:
        family_member = profile.family_member
        resolved_camp_id = (
            family_member.guardian.camp_id
            if family_member is not None and family_member.guardian_id and family_member.guardian is not None
            else None
        )
    else:
        return None
    if resolved_camp_id != camp_id:
        return None

    camp_queryset = Camp.objects.all()
    contact_queryset = ConsentGuardianContact.objects.all()
    definition_queryset = CampConsentDefinitionVersion.objects.defer("pdf_data")
    ticket_queryset = ConsentGuardianInvite.objects.all()
    if lock:
        camp_queryset = camp_queryset.select_for_update()
        contact_queryset = contact_queryset.select_for_update(of=("self",))
        definition_queryset = definition_queryset.select_for_update()
        ticket_queryset = ticket_queryset.select_for_update()
    camp = camp_queryset.filter(pk=camp_id).first()
    contact = (
        contact_queryset.select_related("profile__participant", "profile__family_member__guardian")
        .filter(pk=contact_id)
        .first()
    )
    definition = definition_queryset.filter(pk=definition_id).first()
    ticket = ticket_queryset.filter(pk=ticket_id).first()
    if camp is None or contact is None or definition is None or ticket is None:
        return None
    if (
        ticket.contact_id != contact.pk
        or ticket.definition_id != definition.pk
        or ticket.consumed_at is None
        or ticket.revoked_at is not None
        or ticket.invalidated_at is not None
        or ticket.expires_at <= timezone.now()
        or session_expires_at <= timezone.now()
        or contact.profile_id != profile_id
        or contact.status != ConsentGuardianContact.Status.VERIFIED
        or contact.verified_at is None
        or contact.verified_by_id is None
        or not contact.verification_basis.strip()
        or definition.camp_id != camp_id
        or definition.kind != CampConsentDefinitionVersion.Kind.DECLARATION
        or definition.declarant_role != CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        or definition.status != CampConsentDefinitionVersion.Status.PUBLISHED
        or not feature_enabled(camp, "consent")
    ):
        return None
    latest_definition_id = (
        CampConsentDefinitionVersion.objects.filter(
            camp_id=camp_id,
            key=definition.key,
            status=CampConsentDefinitionVersion.Status.PUBLISHED,
        )
        .order_by("-version")
        .values_list("pk", flat=True)
        .first()
    )
    if latest_definition_id != definition.pk:
        return None
    if definition.target_group == CampConsentDefinitionVersion.TargetGroup.MINORS:
        subject = contact.profile.participant or contact.profile.family_member
        try:
            age = subject.age_on(camp.starts_on) if camp.starts_on is not None and subject is not None else None
        except ValidationError:
            age = None
        if age is None or age >= 18:
            return None
    return camp, contact, definition


@never_cache
@require_http_methods(["GET", "HEAD"])
def guardian_definition_pdf(request: HttpRequest, version_id: int, download: bool = False) -> HttpResponse:
    """Serve the published PDF only to the holder of its current guardian grant."""
    context = _guardian_submission_context(request, lock=False)
    if context is None:
        return _secure(HttpResponseNotFound())
    _, _, definition = context
    if definition.pk != version_id or not definition.pdf_data:
        return _secure(HttpResponseNotFound())

    response = HttpResponse(bytes(definition.pdf_data), content_type="application/pdf")
    disposition = "attachment" if download else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="erklaerung-v{definition.version}.pdf"'
    if not download:
        # The existing PDF dialog embeds its preview in a same-origin iframe.
        _allow_same_origin_pdf_preview(response)
    return _secure(response)


@never_cache
@require_http_methods(["POST"])
def guardian_submit(request: HttpRequest) -> HttpResponse:
    """Save one guardian response or private attachment under the redeemed grant."""
    preflight = _guardian_submission_context(request, lock=False)
    if preflight is None:
        request.session.pop(GRANT_SESSION_KEY, None)
        return redirect("consent-guardian-code")
    camp, contact, definition = preflight
    if request.POST.get("version") != str(definition.pk) or request.POST.get("accept") != "yes":
        return HttpResponseNotFound()

    field_errors: dict[str, list[str]] = {}
    upload_error = ""
    error_status = 422
    try:
        payload = validate_consent_payload(definition, request.POST, request.FILES.get("attachment"))
    except ConsentPayloadValidationError as error:
        payload = None
        if error.category == "answers":
            field_errors = error.message_dict
        elif error.category in ("unsupported-upload", "mode"):
            error_status = 400
            field_errors = {"__all__": error.messages}
        else:
            if error.category == "mixed":
                error_status = 400
            upload_error = f"{error.messages[0]} Bitte wähle die Datei erneut aus."

    # Recheck the grant and revision before redisplaying bound answers as well as before writing.
    with transaction.atomic():
        if payload is not None and payload.attachment_data is not None:
            lock_camp_attachment_quota(camp.pk)
        locked = _guardian_submission_context(request)
        if locked is None:
            request.session.pop(GRANT_SESSION_KEY, None)
            return redirect("consent-guardian-code")
        locked_camp, locked_contact, locked_definition = locked
        if (
            locked_contact.pk != contact.pk
            or locked_definition.pk != definition.pk
            or request.POST.get("version") != str(locked_definition.pk)
        ):
            return HttpResponseNotFound()
        submissions = ConsentSubmission.objects.filter(profile=locked_contact.profile, definition=locked_definition)
        last_submission = (
            submissions.select_for_update(of=("self",)).defer("attachment_data").order_by("-revision").first()
        )
        current_submission = current_guardian_submission(submissions)
        expected_previous = str(last_submission.pk if last_submission else 0)
        already_submitted = (
            current_submission is not None and current_submission.status != ConsentSubmission.Status.REJECTED
        )
        if already_submitted or request.POST.get("previous", "0") != expected_previous:
            return _secure(
                render(
                    request,
                    "billing/consent_problem.html",
                    {
                        "portal": True,
                        "detail": (
                            "Diese Erklärung wurde bereits eingereicht."
                            if already_submitted
                            else "Der Prüfstand wurde geändert. Bitte neu laden."
                        ),
                        "return_url": reverse("consent-guardian-portal"),
                        "messages": (),
                    },
                    status=409,
                )
            )
        if payload is None:
            return _render_guardian_portal(
                request,
                locked_contact,
                locked_definition,
                field_errors=field_errors,
                upload_error=upload_error,
                status=error_status,
            )
        attachment_data = payload.attachment_data
        try:
            if attachment_data is not None:
                enforce_camp_attachment_quota(locked_camp.pk, len(attachment_data))
        except ConsentCampAttachmentQuotaExceeded:
            messages.error(
                request,
                "Das Speicherbudget für Unterlagen dieses Lagers ist erreicht. Bitte wende dich an die Lagerleitung.",
            )
            return redirect("consent-guardian-portal")
        submission = ConsentSubmission(
            profile=locked_contact.profile,
            definition=locked_definition,
            guardian_contact=locked_contact,
            revision=last_submission.revision + 1 if last_submission else 1,
            answers=payload.answers,
            attachment_data=attachment_data,
            attachment_content_type=payload.attachment_content_type,
            status=ConsentSubmission.Status.SUBMITTED,
        )
        submission.save()
    messages.success(request, "Deine Einreichung ist eingegangen und wird geprüft.")
    return redirect("consent-guardian-portal")
