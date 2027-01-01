"""Private and central kiosk access to the signed-in person's camp declarations."""

import json
from typing import Any

from django.contrib import messages
from django.db import transaction
from django.db.models import BooleanField, ExpressionWrapper, OuterRef, Q, Subquery
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from config.views import access_denied

from .consent_access_gate import participant_consent_is_pending
from .consent_answers import bound_consent_form_values, consent_answer_fields
from .consent_payloads import ConsentPayloadValidationError, validate_consent_payload
from .consent_requirements import get_consent_requirements
from .consent_uploads import (
    MAX_CONSENT_UPLOAD_BYTES,
    ConsentCampAttachmentQuotaExceeded,
    enforce_camp_attachment_quota,
    lock_camp_attachment_quota,
)
from .feature_controls import feature_enabled
from .models import Camp, CampConsentDefinitionVersion, ConsentGuardianContact, ConsentProfile, ConsentSubmission
from .profile_views import _active_identity
from .views import _kiosk_context, _kiosk_route

MAX_CONSENT_BODY_BYTES = 128 * 1024


def _signature_strokes(raw: str) -> list:
    """Parse bounded, normalized pen strokes for a single submission."""
    if len(raw) > 32000:
        raise ValueError
    strokes = json.loads(raw)
    if not isinstance(strokes, list) or not 1 <= len(strokes) <= 64:
        raise ValueError
    for stroke in strokes:
        if not isinstance(stroke, list) or not 2 <= len(stroke) <= 256:
            raise ValueError
        for point in stroke:
            if (
                not isinstance(point, list)
                or len(point) != 2
                or not all(type(v) is int and 0 <= v <= 1000 for v in point)
            ):
                raise ValueError
    if not any(point != stroke[0] for stroke in strokes for point in stroke[1:]):
        raise ValueError
    return strokes


@never_cache
@require_http_methods(["GET", "POST"])
def consent_menu(request: HttpRequest, kiosk_mode: str, settings_page: bool = False) -> HttpResponse:
    """Display current published versions or save an explicit, identity-scoped action."""
    identity = _active_identity(request, kiosk_mode)
    if identity is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    participant, member = identity
    camp = participant.camp

    def problem(detail: str, *, status: int = 400) -> HttpResponse:
        context = _kiosk_context(kiosk_mode, camp=camp)
        return render(
            request,
            "billing/consent_problem.html",
            {
                **context,
                "problem_base": "billing/kiosk_subpage.html",
                "participant": participant,
                "kiosk_actor": member or participant,
                "detail": detail,
                "messages": (),
                "return_url": context["kiosk_urls"]["consent"],
            },
            status=status,
        )

    if not feature_enabled(camp, "consent"):
        return access_denied(request, detail="Lagerregeln und Unterlagen sind für dieses Lager ausgeschaltet.")
    uploaded_file = None
    if request.method == "POST":
        content_length = request.META.get("CONTENT_LENGTH", "")
        if content_length and (
            not content_length.isascii()
            or not content_length.isdigit()
            or int(content_length) > MAX_CONSENT_UPLOAD_BYTES + 512 * 1024
        ):
            return problem("Die Einreichung ist zu groß.")
        uploaded_file = request.FILES.get("attachment")
        if content_length and not uploaded_file and int(content_length) > MAX_CONSENT_BODY_BYTES:
            return problem("Die Einreichung ist zu groß.")
    owner: dict[str, Any] = {"family_member": member} if member else {"participant": participant}
    subject = member or participant
    requirements = get_consent_requirements(subject)
    requirement_by_id = {requirement.definition.pk: requirement for requirement in requirements}
    published = CampConsentDefinitionVersion.objects.filter(camp=camp, status="published")
    latest = published.filter(key=OuterRef("key")).order_by("-version").values("pk")[:1]
    current = published.filter(pk=Subquery(latest))
    submitted_definition_id: int | None = None
    bound_answers: dict[str, str | bool] = {}
    form_field_errors: dict[str, list[str]] = {}
    upload_error: str | None = None
    attachment_data: bytes | None = None
    attachment_content_type = ""
    guardian_signer_contact = None
    guardian_signer_name = ""
    signer_error = ""
    guardian_upload = False
    quota_exceeded = False
    if request.method == "POST":
        if settings_page and uploaded_file is not None:
            return problem("Unterlagen können nur mit der angezeigten Erklärung eingereicht werden.")
        if settings_page and "signature" not in request.POST:
            with transaction.atomic():
                ConsentProfile.objects.update_or_create(
                    **owner,
                    defaults={
                        "large_text": request.POST.get("large_text") == "on",
                        "compact": request.POST.get("compact") == "on",
                    },
                )
            messages.success(request, "Darstellung gespeichert.")
            return redirect(_kiosk_route(kiosk_mode, "consent-settings"))
        version = request.POST.get("version", "")
        if request.POST.get("accept") != "yes" or not version.isascii() or not version.isdigit() or len(version) > 18:
            return problem("Bitte bestätige die angezeigte Fassung ausdrücklich.")
        strokes = []
        if settings_page:
            try:
                strokes = _signature_strokes(request.POST.get("signature", ""))
            except (ValueError, RecursionError):
                return problem("Die Unterschrift konnte nicht gelesen werden.")
        definition = get_object_or_404(current, pk=int(version))
        requirement = requirement_by_id.get(definition.pk)
        if settings_page and definition.form_schema:
            return problem("Diese Erklärung muss über das angezeigte Online-Formular eingereicht werden.")
        answers: dict[str, str | bool] = {}
        answer_validation_failed = False
        if definition.kind == CampConsentDefinitionVersion.Kind.DECLARATION:
            if requirement is None:
                return problem("Diese Erklärung kann über den eigenen Kioskweg nicht eingereicht werden.")
            initial_requirement_status = requirement.status
            guardian_upload = (
                definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
                and uploaded_file is not None
                and requirement.role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
                and requirement.status in ("pending", "rejected")
                and definition.input_mode in ("upload", "either")
                and not settings_page
            )
            if requirement.status == "unresolved" or (requirement.status == "pending" and not guardian_upload):
                return problem("Diese Erklärung kann über den eigenen Kioskweg nicht eingereicht werden.")
            if definition.declarant_role != CampConsentDefinitionVersion.DeclarantRole.SELF and not guardian_upload:
                return problem("Diese Erklärung kann nicht auf diesem Weg eingereicht werden.")
            if guardian_upload:
                if request.POST.get("signature", "").strip():
                    return problem("Eine Vertretung kann in diesem Kioskweg nicht online unterschreiben.")
                guardian_signer_name = request.POST.get("guardian_signer_name", "").strip()
                verified_contacts = ConsentGuardianContact.objects.filter(
                    profile__in=ConsentProfile.objects.filter(**owner),
                    status=ConsentGuardianContact.Status.VERIFIED,
                    verified_by__isnull=False,
                    verified_at__isnull=False,
                ).only("pk", "name", "verification_basis")
                matches = [
                    contact
                    for contact in verified_contacts
                    if contact.name.strip().casefold() == guardian_signer_name.casefold()
                    and contact.verification_basis.strip()
                ]
                if not guardian_signer_name or len(guardian_signer_name) > 160 or len(matches) != 1:
                    signer_error = "Die Vertretungsangabe passt nicht zu einer bestätigten Zuordnung."
                    answer_validation_failed = True
                    submitted_definition_id = definition.pk
                else:
                    guardian_signer_contact = matches[0]
            if not signer_error:
                try:
                    payload = validate_consent_payload(definition, request.POST, uploaded_file)
                except ConsentPayloadValidationError as error:
                    if error.category == "mode":
                        return problem("Diese Erklärung kann über diesen Kioskweg nicht eingereicht werden.")
                    submitted_definition_id = definition.pk
                    if not guardian_upload:
                        bound_answers = bound_consent_form_values(definition, request.POST)
                    if error.category == "answers":
                        form_field_errors = error.message_dict
                    else:
                        upload_error = error.messages[0]
                    answer_validation_failed = True
                else:
                    answers = payload.answers
                    attachment_data = payload.attachment_data
                    attachment_content_type = payload.attachment_content_type
        elif uploaded_file is not None:
            return problem("Für diese Fassung ist kein persönlicher Datei-Upload vorgesehen.")
        with transaction.atomic():
            locked_camp = Camp.objects.select_for_update().get(pk=camp.pk)
            if attachment_data is not None:
                lock_camp_attachment_quota(locked_camp.pk)
            locked_identity = _active_identity(request, kiosk_mode)
            if locked_identity is None:
                return redirect(_kiosk_route(kiosk_mode, "login"))
            locked_participant, locked_member = locked_identity
            same_member = (locked_member.pk if locked_member else None) == (member.pk if member else None)
            same_participant = locked_participant.pk == participant.pk
            same_camp = locked_participant.camp_id == locked_camp.pk
            if not same_participant or not same_member or not same_camp:
                return access_denied(
                    request, detail="Die eingeloggte Lageridentität hat sich geändert.", stale_form=True
                )
            if not feature_enabled(locked_camp, "consent"):
                return access_denied(request, detail="Lagerregeln und Unterlagen sind für dieses Lager ausgeschaltet.")
            latest_definition_id = (
                CampConsentDefinitionVersion.objects.filter(
                    camp=locked_camp,
                    key=definition.key,
                    status=CampConsentDefinitionVersion.Status.PUBLISHED,
                )
                .order_by("-version")
                .values_list("pk", flat=True)
                .first()
            )
            if latest_definition_id != definition.pk:
                return problem("Die Fassung wurde geändert. Bitte neu laden.", status=409)
            if definition.kind == CampConsentDefinitionVersion.Kind.DECLARATION:
                locked_subject = locked_member or locked_participant
                locked_requirement = next(
                    (item for item in get_consent_requirements(locked_subject) if item.definition.pk == definition.pk),
                    None,
                )
                if (
                    locked_requirement is None
                    or locked_requirement.role != definition.declarant_role
                    or locked_requirement.status == "unresolved"
                    or (guardian_upload and locked_requirement.status not in ("pending", "rejected"))
                    or (not guardian_upload and locked_requirement.status == "pending")
                    or (guardian_upload and locked_requirement.status != initial_requirement_status)
                ):
                    return problem("Diese Erklärung kann über den eigenen Kioskweg nicht eingereicht werden.")
            if guardian_upload and not signer_error:
                if guardian_signer_contact is None:
                    return problem("Die Vertretungszuordnung hat sich geändert. Bitte neu laden.", status=409)
                locked_owner = (
                    {"family_member": locked_member} if locked_member else {"participant": locked_participant}
                )
                current_signer = (
                    ConsentGuardianContact.objects.select_for_update()
                    .filter(
                        pk=guardian_signer_contact.pk,
                        profile__in=ConsentProfile.objects.filter(**locked_owner),
                        status=ConsentGuardianContact.Status.VERIFIED,
                        verified_by_id__isnull=False,
                        verified_at__isnull=False,
                    )
                    .only("pk", "name", "verification_basis")
                    .first()
                )
                if (
                    current_signer is None
                    or not current_signer.verification_basis.strip()
                    or current_signer.name.strip().casefold() != guardian_signer_name.casefold()
                ):
                    return problem("Die Vertretungszuordnung hat sich geändert. Bitte neu laden.", status=409)
                guardian_signer_contact = current_signer
            if answer_validation_failed:
                # A correction must still belong to the form that was submitted, not another tab's revision.
                latest_submission_id = (
                    ConsentSubmission.objects.filter(
                        definition=definition, profile__in=ConsentProfile.objects.filter(**owner)
                    )
                    .order_by("-revision")
                    .values_list("pk", flat=True)
                    .first()
                )
                if request.POST.get("previous", "0") != str(latest_submission_id or 0):
                    return problem("Der Stand wurde geändert. Bitte neu laden.", status=409)
            else:
                submission_profile, _ = ConsentProfile.objects.get_or_create(**owner)
                last = (
                    ConsentSubmission.objects.filter(profile=submission_profile, definition=definition)
                    .defer("attachment_data")
                    .order_by("-revision")
                    .first()
                )
                if guardian_upload or last is None or last.status == "rejected":
                    if request.POST.get("previous", "0") != str(last.pk if last else 0):
                        return problem("Der Stand wurde geändert. Bitte neu laden.", status=409)
                    try:
                        if attachment_data is not None:
                            enforce_camp_attachment_quota(locked_camp.pk, len(attachment_data))
                    except ConsentCampAttachmentQuotaExceeded:
                        quota_exceeded = True
                    else:
                        ConsentSubmission.objects.create(
                            profile=submission_profile,
                            definition=definition,
                            revision=last.revision + 1 if last else 1,
                            signature_strokes=strokes,
                            answers=answers,
                            attachment_data=attachment_data,
                            attachment_content_type=attachment_content_type,
                            guardian_signer_contact=guardian_signer_contact,
                            guardian_signer_name=(guardian_signer_contact.name if guardian_signer_contact else ""),
                            intake_source=(
                                ConsentSubmission.IntakeSource.KIOSK_UPLOAD
                                if guardian_signer_contact
                                else ConsentSubmission.IntakeSource.ONLINE
                            ),
                            paper_declarant_role=(
                                CampConsentDefinitionVersion.DeclarantRole.GUARDIAN if guardian_signer_contact else ""
                            ),
                        )
        if not answer_validation_failed:
            if quota_exceeded:
                messages.error(
                    request,
                    "Das Speicherbudget für Unterlagen dieses Lagers ist erreicht. "
                    "Bitte wende dich an die Lagerleitung.",
                )
            else:
                messages.success(
                    request,
                    "Die offline unterschriebene Vertretungsunterlage wurde zur Prüfung eingereicht."
                    if guardian_signer_contact
                    else "Deine Bestätigung wurde eingereicht.",
                )
            return redirect(_kiosk_route(kiosk_mode, "consent"))

    profile = ConsentProfile.objects.filter(**owner).first()
    has_verified_guardian = False
    if profile is not None:
        has_verified_guardian = any(
            contact.verification_basis.strip()
            for contact in ConsentGuardianContact.objects.filter(
                profile=profile,
                status=ConsentGuardianContact.Status.VERIFIED,
                verified_by__isnull=False,
                verified_at__isnull=False,
            ).only("verification_basis")
        )
    context = {
        **_kiosk_context(kiosk_mode, camp=camp),
        "participant": participant,
        "subject": subject,
        "kiosk_actor": subject,
        "consent_blocks_home": not settings_page and participant_consent_is_pending(subject),
        "compact": bool(profile and profile.compact),
        "large_text": bool(profile and profile.large_text),
    }
    submissions = ConsentSubmission.objects.filter(profile=profile, definition_id=OuterRef("pk")).order_by("-revision")
    rows = []
    for item in current.defer("pdf_data").annotate(
        submission_time=Subquery(submissions.values("submitted_at")[:1]),
        submission_status=Subquery(submissions.values("status")[:1]),
        submission_id=Subquery(submissions.values("pk")[:1]),
        submission_answers=Subquery(submissions.values("answers")[:1]),
        submission_attachment_type=Subquery(submissions.values("attachment_content_type")[:1]),
        submission_guardian_contact_id=Subquery(submissions.values("guardian_contact_id")[:1]),
        rejection=Subquery(submissions.values("rejection_reason")[:1]),
        has_pdf=ExpressionWrapper(Q(pdf_data__isnull=False), output_field=BooleanField()),
    ):
        requirement = requirement_by_id.get(item.pk)
        status = requirement.status if requirement else item.submission_status
        guardian_only = (
            item.kind == CampConsentDefinitionVersion.Kind.DECLARATION
            and item.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        )
        self_available = item.kind != CampConsentDefinitionVersion.Kind.DECLARATION or (
            requirement is not None
            and requirement.role == "self"
            and requirement.status in ("missing", "rejected", "not_required")
            and item.input_mode in ("online", "either", "upload")
        )
        guardian_upload_available = (
            guardian_only
            and has_verified_guardian
            and requirement is not None
            and requirement.role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
            and (
                requirement.status == "pending"
                or (
                    requirement.status == "rejected"
                    and requirement.submission is not None
                    and requirement.submission.intake_source == ConsentSubmission.IntakeSource.KIOSK_UPLOAD
                )
            )
            and item.input_mode in ("upload", "either")
        )
        available = self_available or guardian_upload_available
        can_submit = (
            not guardian_only and available and status in (None, "missing", "rejected", "not_required")
        ) or guardian_upload_available
        previous_answers = {} if guardian_only else item.submission_answers or {}
        is_invalid_post = item.pk == submitted_definition_id
        answer_fields = consent_answer_fields(
            item,
            bound_answers if is_invalid_post else previous_answers,
            form_field_errors if is_invalid_post else {},
        )
        rows.append(
            {
                "definition": item,
                "submitted_at": (
                    requirement.submission.submitted_at
                    if guardian_only
                    and requirement is not None
                    and requirement.submission is not None
                    and requirement.submission.intake_source == ConsentSubmission.IntakeSource.KIOSK_UPLOAD
                    else None
                    if guardian_only
                    else item.submission_time
                ),
                "status": status,
                "previous": (
                    requirement.submission.pk if requirement and requirement.submission else item.submission_id or 0
                ),
                "reason": (
                    ""
                    if guardian_only
                    else requirement.reason
                    if requirement and requirement.reason
                    else item.rejection
                ),
                "is_invalid": is_invalid_post,
                "form_errors": form_field_errors.get("__all__", []) if is_invalid_post else [],
                "signer_error": signer_error if is_invalid_post else "",
                "signer_name": guardian_signer_name[:160] if is_invalid_post and guardian_upload_available else "",
                "upload_error": upload_error if is_invalid_post else None,
                "can_submit": can_submit,
                "can_sign": can_submit and not item.form_schema and item.input_mode != "upload",
                "can_upload": (can_submit or guardian_upload_available)
                and item.kind == CampConsentDefinitionVersion.Kind.DECLARATION
                and item.input_mode in ("upload", "either")
                and (
                    item.declarant_role == CampConsentDefinitionVersion.DeclarantRole.SELF or guardian_upload_available
                ),
                "has_submission_attachment": not guardian_only
                and bool(item.submission_attachment_type)
                and item.submission_guardian_contact_id is None,
                "submission_id": None if guardian_only else item.submission_id,
                "attachment_extension": ""
                if guardian_only
                else {
                    "application/pdf": "pdf",
                    "image/jpeg": "jpg",
                    "image/png": "png",
                }.get(item.submission_attachment_type, ""),
                "answer_fields": answer_fields,
                "required": item.required,
                "available": available,
                "is_requirement": bool(item.required and status not in ("not_required",)),
            }
        )
    context.update(
        rows=rows,
        submitted_count=sum(row["status"] == "submitted" for row in rows),
        approved_count=sum(row["status"] == "approved" for row in rows),
        open_count=sum(1 for row in rows if row["is_requirement"] and row["status"] != "approved"),
        required_open_count=sum(1 for row in rows if row["is_requirement"] and row["status"] != "approved"),
        submit_count=sum(1 for row in rows if row["can_sign"]),
    )
    return render(
        request,
        "billing/kiosk_consent_settings.html" if settings_page else "billing/kiosk_consent.html",
        context,
        status=400 if submitted_definition_id is not None else 200,
    )
