"""Camp rule versions and authenticated access to their PDF attachments."""

import re
from typing import TYPE_CHECKING, Any, TypedDict, cast

from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import BooleanField, Count, Exists, ExpressionWrapper, Max, OuterRef, Q, QuerySet, Subquery
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from config.views import access_denied

from .consent_requirements import (
    current_guardian_submission,
    get_consent_requirements,
    get_consent_requirements_for_subjects,
    guardian_submission_is_effective,
)
from .consent_uploads import (
    ConsentCampAttachmentQuotaExceeded,
    enforce_camp_attachment_quota,
    lock_camp_attachment_quota,
    validate_consent_upload,
)
from .feature_controls import feature_enabled
from .models import (
    Camp,
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentSubmission,
    Participant,
    ParticipantFamilyMember,
)
from .permissions import admin_required, is_admin
from .profile_views import _active_identity
from .upload_validation import validate_document_bytes

if TYPE_CHECKING:
    from django_stubs_ext import WithAnnotations

MAX_PDF_BYTES = 10 * 1024 * 1024


class _ReviewVersion(TypedDict):
    is_current: bool


def camp_consent_review_submissions(camp: Camp) -> "QuerySet[WithAnnotations[ConsentSubmission, _ReviewVersion]]":
    """Select the latest revision per profile and definition and flag current versions.

    Both the review page and its navigation badge use this query so stale
    revisions and submissions for superseded published rules are treated alike.
    """
    latest_submission = (
        ConsentSubmission.objects.filter(profile_id=OuterRef("profile_id"), definition_id=OuterRef("definition_id"))
        .order_by("-revision")
        .values("pk")[:1]
    )
    newer_version = CampConsentDefinitionVersion.objects.filter(
        camp=camp, key=OuterRef("definition__key"), status="published", version__gt=OuterRef("definition__version")
    )
    return ConsentSubmission.objects.filter(definition__camp=camp, pk=Subquery(latest_submission)).annotate(
        is_current=~Exists(newer_version)
    )


def _submission_answer_fields(submission: ConsentSubmission) -> list[dict[str, str]]:
    """Pair saved values with labels from the immutable submitted definition."""
    answers = submission.answers
    fields = []
    for field in submission.definition.form_schema:
        key = field["key"]
        if key not in answers:
            continue
        value = answers[key]
        fields.append(
            {
                "label": field["label"],
                "value": ("Ja" if value else "Nein") if isinstance(value, bool) else str(value),
            }
        )
    return fields


def definition_initial(definition: CampConsentDefinitionVersion | None) -> dict:
    """Return editable values for an existing draft or a published copy."""
    if definition is None:
        return {}
    values = {
        "title": definition.title,
        "text": definition.text,
        "kind": definition.kind,
        "key": definition.key,
        "target_group": definition.target_group,
        "declarant_role": definition.declarant_role,
        "required": definition.required,
        "input_mode": definition.input_mode,
        "field_count": len(definition.form_schema),
    }
    for index, field in enumerate(definition.form_schema):
        for name in ("key", "type", "label", "required"):
            values[f"field_{index}_{name}"] = field[name]
    return values


class RuleVersionForm(forms.Form):
    """Validate a new rule draft with text, a PDF, or both."""

    title = forms.CharField(label="Titel", max_length=160)
    text = forms.CharField(label="Regeltext", required=False, widget=forms.Textarea)
    pdf = forms.FileField(label="Lagerregeln als PDF", required=False, help_text="PDF bis 10 MiB")

    def clean_pdf(self):
        upload = self.cleaned_data.get("pdf")
        if upload is None:
            return None
        if upload.size > MAX_PDF_BYTES:
            raise ValidationError("Die PDF darf höchstens 10 MiB groß sein.")
        data = upload.read(MAX_PDF_BYTES + 1)
        upload.seek(0)
        if (
            len(data) > MAX_PDF_BYTES
            or not upload.name.lower().endswith(".pdf")
            or upload.content_type not in ("application/pdf", "application/octet-stream")
            or not data.startswith(b"%PDF-")
            or not data.rstrip().endswith(b"%%EOF")
        ):
            raise ValidationError("Bitte eine vollständige PDF-Datei hochladen.")
        validate_document_bytes(data, "pdf")
        return data

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("text") and not cleaned.get("pdf"):
            raise ValidationError("Bitte Regeltext oder PDF hinterlegen.")
        return cleaned


class ConsentDefinitionForm(RuleVersionForm):
    """Validate one declaration's audience, signer, mode, and bounded fields."""

    FIELD_TYPES = (
        ("text", "Text"),
        ("textarea", "Mehrzeiliger Text"),
        ("date", "Datum"),
        ("checkbox", "Kontrollkästchen"),
    )

    kind = forms.ChoiceField(
        label="Art der Fassung",
        choices=CampConsentDefinitionVersion.Kind.choices,
        initial=CampConsentDefinitionVersion.Kind.RULE,
        required=False,
    )
    key = forms.CharField(label="Bezeichnung für diese Erklärung", max_length=80, required=False)
    target_group = forms.ChoiceField(
        label="Zielgruppe",
        choices=CampConsentDefinitionVersion.TargetGroup.choices,
        initial=CampConsentDefinitionVersion.TargetGroup.ALL,
        required=False,
    )
    declarant_role = forms.ChoiceField(
        label="Wer erklärt?",
        choices=CampConsentDefinitionVersion.DeclarantRole.choices,
        initial=CampConsentDefinitionVersion.DeclarantRole.SELF,
        required=False,
        help_text=(
            "Erziehungsberechtigte können die Unterlagen von zu Hause erledigen. "
            "Eine Teilnahme am Lager ist dafür nicht erforderlich."
        ),
    )
    required = forms.BooleanField(label="Erklärung ist erforderlich", required=False, initial=True)
    input_mode = forms.ChoiceField(
        label="Einreichungsweg",
        choices=CampConsentDefinitionVersion.InputMode.choices,
        initial=CampConsentDefinitionVersion.InputMode.ONLINE,
        required=False,
    )
    field_count = forms.IntegerField(
        label="Anzahl Online-Felder",
        min_value=0,
        max_value=20,
        required=False,
        initial=1,
        help_text="So viele Online-Felder sollen in der Erklärung erscheinen.",
    )

    @staticmethod
    def _row_fields(index, number):
        prefix = f"field_{index}"
        return {
            f"{prefix}_key": forms.CharField(label=f"Feld {number} · Schlüssel", max_length=40),
            f"{prefix}_type": forms.ChoiceField(
                label=f"Feld {number} · Typ",
                choices=ConsentDefinitionForm.FIELD_TYPES,
            ),
            f"{prefix}_label": forms.CharField(label=f"Feld {number} · Beschriftung", max_length=120),
            f"{prefix}_required": forms.BooleanField(label=f"Feld {number} · Pflichtfeld", required=False),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.setdefault("field_count", 1)
        raw_count = self.data.get("field_count", 0) if self.is_bound else self.initial.get("field_count", 1)
        try:
            count = int(raw_count or 0)
        except (TypeError, ValueError):
            count = 0
        self.row_count = min(max(count, 0), self.fields["field_count"].max_value)
        for index in range(self.row_count):
            self.fields.update(self._row_fields(index, index + 1))

    @property
    def definition_fields(self):
        return [self[name] for name in ("title", "text", "pdf", "kind", "key")]

    @property
    def scope_fields(self):
        return [self[name] for name in ("target_group", "declarant_role", "required", "input_mode")]

    @property
    def online_rows(self):
        return [[self[name] for name in self._row_fields(index, index + 1)] for index in range(self.row_count)]

    @property
    def new_online_row(self):
        form = forms.Form()
        form.fields = self._row_fields("__INDEX__", "__NUMBER__")
        return list(form)

    def clean(self):
        cleaned = super().clean()
        cleaned["kind"] = cleaned.get("kind") or CampConsentDefinitionVersion.Kind.RULE
        cleaned["target_group"] = cleaned.get("target_group") or CampConsentDefinitionVersion.TargetGroup.ALL
        cleaned["declarant_role"] = cleaned.get("declarant_role") or CampConsentDefinitionVersion.DeclarantRole.SELF
        cleaned["input_mode"] = cleaned.get("input_mode") or CampConsentDefinitionVersion.InputMode.ONLINE
        if cleaned["kind"] == CampConsentDefinitionVersion.Kind.RULE:
            cleaned["required"] = True
        count = cleaned.get("field_count") or 0
        schema = []
        keys = set()
        for index in range(count):
            key = cleaned.get(f"field_{index}_key", "")
            field_type = cleaned.get(f"field_{index}_type", "")
            label = cleaned.get(f"field_{index}_label", "")
            if not key or not field_type or not label:
                continue
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", key) or key in keys:
                self.add_error(None, "Feldschlüssel müssen eindeutig sein und mit einem Buchstaben beginnen.")
                continue
            keys.add(key)
            schema.append(
                {
                    "key": key,
                    "type": field_type,
                    "label": label,
                    "required": bool(cleaned.get(f"field_{index}_required")),
                }
            )
        cleaned["form_schema"] = schema
        if cleaned.get("kind") == CampConsentDefinitionVersion.Kind.RULE:
            if schema:
                self.add_error("field_count", "Regeln haben keine strukturierten Eingabefelder.")
            if cleaned["target_group"] != CampConsentDefinitionVersion.TargetGroup.ALL:
                self.add_error("target_group", "Regeln gelten für alle Teilnehmenden.")
            if cleaned["declarant_role"] != CampConsentDefinitionVersion.DeclarantRole.SELF:
                self.add_error("declarant_role", "Für Regeln ist keine Vertretungsrolle vorgesehen.")
            if cleaned["input_mode"] != CampConsentDefinitionVersion.InputMode.ONLINE:
                self.add_error("input_mode", "Für Regeln ist kein Upload-Einreichungsweg vorgesehen.")
        if cleaned.get("kind") == CampConsentDefinitionVersion.Kind.DECLARATION and not cleaned.get("key"):
            self.add_error("key", "Bitte eine eindeutige Bezeichnung für diese Erklärung angeben.")
        return cleaned


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def rules_manage(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Create drafts and explicitly publish a selected camp rule version."""
    camp = get_object_or_404(Camp, pk=camp_id)
    if (
        request.method == "GET"
        and "edit" not in request.GET
        and ({"status", "page", "history", "history_page"} & request.GET.keys())
    ):
        submission_state = {
            key: request.GET[key]
            for key in ("status", "page", "history", "history_page", "position", "reviewed")
            if key in request.GET
        }
        return redirect(reverse("consent-submissions", args=[camp.pk], query=submission_state))

    selected_version = request.POST.get("version") if request.method == "POST" else request.GET.get("edit")
    editing = None
    if selected_version:
        if not selected_version.isascii() or not selected_version.isdigit() or len(selected_version) > 18:
            return HttpResponse(status=400)
        editing = get_object_or_404(CampConsentDefinitionVersion, camp=camp, pk=int(selected_version))
    form = ConsentDefinitionForm(request.POST or None, request.FILES or None, initial=definition_initial(editing))
    if request.method == "POST":
        with transaction.atomic():
            Camp.objects.select_for_update().get(pk=camp.pk)
            action = request.POST.get("action")
            if action == "new-version":
                if editing is None or editing.status != CampConsentDefinitionVersion.Status.PUBLISHED:
                    return HttpResponse(status=400)
                latest = CampConsentDefinitionVersion.objects.filter(camp=camp, key=editing.key).aggregate(
                    n=Max("version")
                )
                CampConsentDefinitionVersion.objects.create(
                    camp=camp,
                    key=editing.key,
                    version=(latest["n"] or 0) + 1,
                    kind=editing.kind,
                    title=editing.title,
                    text=editing.text,
                    pdf_data=editing.pdf_data,
                    target_group=editing.target_group,
                    declarant_role=editing.declarant_role,
                    required=editing.required,
                    input_mode=editing.input_mode,
                    form_schema=editing.form_schema,
                )
                messages.success(request, "Neuer Entwurf wurde angelegt.")
                return redirect("consent-rules-manage", camp_id=camp.pk)
            if action == "reorder-field":
                if editing is None or editing.status != CampConsentDefinitionVersion.Status.DRAFT:
                    return HttpResponse(status=400)
                index_value = request.POST.get("index", "")
                direction = request.POST.get("direction", "")
                if not index_value.isascii() or not index_value.isdigit() or len(index_value) > 3:
                    return HttpResponse(status=400)
                index = int(index_value)
                fields = list(editing.form_schema)
                target = index - 1 if direction == "up" else index + 1 if direction == "down" else -1
                if index >= len(fields) or target < 0 or target >= len(fields):
                    return HttpResponse(status=400)
                fields[index], fields[target] = fields[target], fields[index]
                editing.form_schema = fields
                editing.save(update_fields=["form_schema", "updated_at"])
                messages.success(request, "Reihenfolge der Formularfelder gespeichert.")
                return redirect(reverse("consent-rules-manage", args=[camp.pk], query={"edit": editing.pk}))
            if request.POST.get("action") == "publish":
                value = request.POST.get("version", "")
                if not value.isascii() or not value.isdigit() or len(value) > 18:
                    return HttpResponse(status=400)
                version_id = int(value)
                version = get_object_or_404(CampConsentDefinitionVersion, camp=camp, pk=version_id)
                try:
                    version.publish()
                except ValidationError as error:
                    messages.error(request, " ".join(error.messages))
                else:
                    messages.success(request, "Die Fassung wurde veröffentlicht.")
                return redirect("consent-rules-manage", camp_id=camp.pk)
            if action == "save" and (editing is None or editing.status != CampConsentDefinitionVersion.Status.DRAFT):
                return HttpResponse(status=400)
            if form.is_valid():
                values = form.cleaned_data
                key = values["key"] or "rules"
                latest = CampConsentDefinitionVersion.objects.filter(camp=camp, key=key).aggregate(n=Max("version"))
                definition = editing or CampConsentDefinitionVersion(camp=camp)
                definition.camp = camp
                definition.key = key
                definition.version = editing.version if editing else (latest["n"] or 0) + 1
                definition.kind = values["kind"]
                definition.title = values["title"]
                definition.text = values["text"]
                definition.pdf_data = (
                    values["pdf"] if values["pdf"] is not None else (editing.pdf_data if editing else None)
                )
                definition.target_group = values["target_group"]
                definition.declarant_role = values["declarant_role"]
                definition.required = values["required"]
                definition.input_mode = values["input_mode"]
                definition.form_schema = values["form_schema"]
                definition.save()
                messages.success(request, "Entwurf gespeichert. Bitte vor der Veröffentlichung prüfen.")
                return redirect("consent-rules-manage", camp_id=camp.pk)
    newer_published_definition = CampConsentDefinitionVersion.objects.filter(
        camp=camp,
        key=OuterRef("key"),
        status=CampConsentDefinitionVersion.Status.PUBLISHED,
        version__gt=OuterRef("version"),
    )
    versions = (
        CampConsentDefinitionVersion.objects.filter(camp=camp)
        .defer("pdf_data")
        .annotate(
            has_pdf=ExpressionWrapper(Q(pdf_data__isnull=False), output_field=BooleanField()),
            superseded=Exists(newer_published_definition),
        )
    )

    return render(
        request,
        "billing/consent_rules_manage.html",
        {
            "camp": camp,
            "form": form,
            "editing": editing if editing and editing.status == CampConsentDefinitionVersion.Status.DRAFT else None,
            "versions": versions,
            "consent_enabled": feature_enabled(camp, "consent"),
        },
    )


@never_cache
@admin_required
@require_GET
def submissions_review(request: HttpRequest, camp_id: int) -> HttpResponse:
    """List current submissions and load their historical attempts only on demand."""
    camp = get_object_or_404(Camp, pk=camp_id)
    pending_filter = request.GET.get("status", "")
    submissions = (
        camp_consent_review_submissions(camp)
        .select_related(
            "profile__participant",
            "profile__family_member",
            "definition",
            "reviewed_by",
            "guardian_contact",
            "guardian_signer_contact",
        )
        .defer("definition__pdf_data", "attachment_data")
        .annotate(has_pdf=ExpressionWrapper(Q(definition__pdf_data__isnull=False), output_field=BooleanField()))
        .order_by("status", "-submitted_at", "pk")
    )
    status_totals = submissions.filter(is_current=True).aggregate(
        submitted=Count("pk", filter=Q(status="submitted")),
        approved=Count("pk", filter=Q(status="approved")),
        rejected=Count("pk", filter=Q(status="rejected")),
    )
    status_totals["contacts"] = ConsentGuardianContact.objects.filter(
        Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp)
    ).count()
    if pending_filter in ("submitted", "approved", "rejected"):
        submissions = submissions.filter(status=pending_filter, is_current=True)
    prior_attempts = ConsentSubmission.objects.filter(
        profile_id=OuterRef("profile_id"),
        definition_id=OuterRef("definition_id"),
        revision__lt=OuterRef("revision"),
    )
    submissions = submissions.annotate(has_history=Exists(prior_attempts))
    page_obj = Paginator(submissions, 50).get_page(request.GET.get("page"))
    rows = list(page_obj.object_list)
    resume_position = request.GET.get("position", "")
    resume_id = request.GET.get("reviewed", "")
    resume_submission_id = None
    resume = bool(re.fullmatch(r"[0-9]{1,2}", resume_position))
    if rows and resume:
        # If the last card on a page disappeared, Django returns the preceding page.
        position = int(resume_position) if request.GET.get("page", "1") == str(page_obj.number) else -1
        fallback = rows[min(position, len(rows) - 1)]
        resume_submission_id = next((row.pk for row in rows if str(row.pk) == resume_id), fallback.pk)
    history_page = None
    history_for_id = None
    raw_history_id = request.GET.get("history", "")
    if raw_history_id.isascii() and raw_history_id.isdigit() and len(raw_history_id) <= 18:
        selected = next((item for item in rows if str(item.pk) == raw_history_id), None)
        if selected is not None and getattr(selected, "has_history", False):
            history_for_id = selected.pk
            prior = (
                ConsentSubmission.objects.filter(
                    definition__camp=camp,
                    profile_id=selected.profile_id,
                    definition_id=selected.definition_id,
                    revision__lt=selected.revision,
                )
                .select_related("reviewed_by", "definition", "guardian_contact", "guardian_signer_contact")
                .defer("attachment_data", "definition__pdf_data")
                .order_by("-revision", "-pk")
            )
            history_page = Paginator(prior, 20).get_page(request.GET.get("history_page"))
            selected.history = list(history_page.object_list)  # type: ignore[attr-defined]
            for attempt in selected.history:  # type: ignore[attr-defined]
                attempt.answer_fields = _submission_answer_fields(attempt)
                attempt.has_attachment = bool(attempt.attachment_content_type)
    for item in rows:
        item.answer_fields = _submission_answer_fields(item)  # type: ignore[attr-defined]
        item.has_attachment = bool(item.attachment_content_type)  # type: ignore[attr-defined]
    return render(
        request,
        "billing/consent_submissions.html",
        {
            "camp": camp,
            "submissions": page_obj,
            "page_obj": page_obj,
            "history_page": history_page,
            "history_for_id": history_for_id,
            "status_filter": pending_filter,
            "resume_submission_id": resume_submission_id,
            "resume": resume,
            "status_totals": status_totals,
        },
    )


@never_cache
@admin_required
@require_GET
def definition_preview(request: HttpRequest, camp_id: int, definition_id: int) -> HttpResponse:
    camp = get_object_or_404(Camp, pk=camp_id)
    definition = get_object_or_404(
        CampConsentDefinitionVersion.objects.defer("pdf_data").annotate(
            has_pdf=ExpressionWrapper(Q(pdf_data__isnull=False), output_field=BooleanField())
        ),
        camp=camp,
        pk=definition_id,
    )
    impact = _draft_definition_impact(camp, definition)
    superseded = not impact and _newer_publication_exists(definition)
    type_labels = dict(ConsentDefinitionForm.FIELD_TYPES)
    return render(
        request,
        "billing/consent_definition_preview.html",
        {
            "camp": camp,
            "definition": definition,
            "impact": impact,
            "superseded": superseded,
            "preview_fields": [{**field, "type_label": type_labels[field["type"]]} for field in definition.form_schema],
        },
    )


def _newer_publication_exists(definition: CampConsentDefinitionVersion) -> bool:
    return CampConsentDefinitionVersion.objects.filter(
        camp_id=definition.camp_id,
        key=definition.key,
        status=CampConsentDefinitionVersion.Status.PUBLISHED,
        version__gt=definition.version,
    ).exists()


def _draft_definition_impact(camp: Camp, definition: CampConsentDefinitionVersion) -> dict[str, Any] | None:
    """Summarize the hypothetical participant effect of publishing this draft.

    Counts use the same active identities and requirement resolver as the consent
    overview. No names, submission contents, or attachment bytes leave this helper.
    """
    if definition.status != CampConsentDefinitionVersion.Status.DRAFT:
        return None

    consent_enabled = feature_enabled(camp, "consent")

    if _newer_publication_exists(definition):
        return {
            "superseded": True,
            "consent_enabled": consent_enabled,
            "affected": 0,
            "unknown": 0,
            "current": 0,
            "open": 0,
        }

    is_rule = definition.kind == CampConsentDefinitionVersion.Kind.RULE
    if not definition.required:
        return {
            "superseded": False,
            "optional": True,
            "consent_enabled": consent_enabled,
            "affected": 0,
            "unknown": 0,
            "in_scope": 0,
        }

    participants = (
        Participant.objects.filter(camp=camp, archived_at__isnull=True)
        .exclude(status=Participant.Status.CANCELLED)
        .select_related("camp")
        .only("pk", "camp_id", "status", "archived_at", "birth_date", "camp__id", "camp__starts_on")
    )
    family_members = (
        ParticipantFamilyMember.objects.filter(
            guardian__camp=camp,
            guardian__archived_at__isnull=True,
            is_active=True,
        )
        .exclude(guardian__status=Participant.Status.CANCELLED)
        .select_related("guardian__camp")
        .only(
            "pk",
            "guardian_id",
            "is_active",
            "birth_date",
            "guardian__id",
            "guardian__camp_id",
            "guardian__status",
            "guardian__archived_at",
            "guardian__camp__id",
            "guardian__camp__starts_on",
        )
    )
    subjects: list[Participant | ParticipantFamilyMember] = [*participants, *family_members]

    current_requirements = get_consent_requirements_for_subjects(subjects) if subjects else []

    affected = unknown = in_scope = open_current = satisfied_current = 0
    for subject, requirements in zip(subjects, current_requirements, strict=True):
        age = None
        if not is_rule and definition.target_group == CampConsentDefinitionVersion.TargetGroup.MINORS:
            try:
                age = subject.age_on(camp.starts_on) if camp.starts_on is not None else None
            except ValidationError:
                age = None
            if age is None:
                unknown += 1
                continue
            if age >= 18:
                continue
        in_scope += 1
        affected += 1
        latest = next((item for item in requirements if item.definition.key == definition.key), None)
        if latest is not None:
            if latest.status == "approved":
                satisfied_current += 1
            elif latest.status not in ("not_required",):
                open_current += 1

    return {
        "superseded": False,
        "optional": False,
        "rule": is_rule,
        "consent_enabled": consent_enabled,
        "affected": affected,
        "unknown": unknown,
        "in_scope": in_scope,
        "open": open_current,
        "satisfied": satisfied_current,
        "guardian": not is_rule and definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        "guardian_declarations": (
            in_scope
            if not is_rule and definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
            else 0
        ),
    }


@never_cache
@require_GET
def rules_pdf(request: HttpRequest, version_id: int, kiosk_mode: str | None = None) -> HttpResponse:
    """Deliver versioned rule bytes only to admins or the signed-in camp identity."""
    versions = CampConsentDefinitionVersion.objects.all()
    if kiosk_mode is not None:
        identity = _active_identity(request, kiosk_mode)
        if identity is None or not feature_enabled(identity[0].camp, "consent"):
            return HttpResponse(status=403)
        versions = versions.filter(camp=identity[0].camp, status="published")
    elif not is_admin(request.user):
        return HttpResponse(status=403)
    version = get_object_or_404(versions, pk=version_id, pdf_data__isnull=False)
    response = HttpResponse(bytes(version.pdf_data or b""), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="lagerregeln-v{version.version}.pdf"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


@never_cache
@admin_required
@require_http_methods(["POST"])
def review_submission(request: HttpRequest, camp_id: int, submission_id: int) -> HttpResponse:
    """Record a single decision with reviewer identity and a reason for rejection."""
    decisions = request.POST.getlist("decision")
    decision = decisions[0] if len(decisions) == 1 else ""
    reasons = request.POST.getlist("reason")
    invalid_reason = len(reasons) > 1 or any("\x00" in value for value in reasons)
    reason = "" if invalid_reason else request.POST.get("reason", "").strip()
    return_page = request.POST.get("return_page", "")
    return_position = request.POST.get("return_position", "")
    return_status = request.POST.get("return_status", "")
    query = {}
    if re.fullmatch(r"[1-9][0-9]{0,8}", return_page) and re.fullmatch(r"[0-9]{1,2}", return_position):
        query = {"page": return_page, "position": return_position}
        if return_status in {"submitted", "approved", "rejected"}:
            query["status"] = return_status
    return_url = reverse("consent-submissions", args=[camp_id], query=query)

    def conflict(detail: str) -> HttpResponse:
        return render(
            request,
            "billing/consent_problem.html",
            {
                "detail": detail,
                "return_url": return_url,
                "camp": camp,
                "messages": (),
            },
            status=409,
        )

    with transaction.atomic():
        camp = get_object_or_404(Camp.objects.select_for_update(), pk=camp_id)
        item = get_object_or_404(
            ConsentSubmission.objects.select_for_update(of=("self",))
            .select_related(
                "definition",
                "guardian_contact",
                "guardian_signer_contact",
                "profile__participant",
                "profile__family_member__guardian",
            )
            .defer("attachment_data"),
            pk=submission_id,
            definition__camp_id=camp_id,
        )
        newer = _newer_publication_exists(item.definition)
        later_attempt = ConsentSubmission.objects.filter(
            profile_id=item.profile_id, definition_id=item.definition_id, revision__gt=item.revision
        ).exists()
        if item.status != "submitted" or newer or later_attempt:
            return conflict("Dieser Prüfstand ist veraltet. Bitte die Liste neu laden.")
        error = ""
        if invalid_reason:
            error = "Bitte gib eine gültige Begründung ein."
        elif len(reason) > 2000:
            error = "Bitte kürze die Begründung auf höchstens 2.000 Zeichen."
        elif decision == "rejected" and not reason:
            error = "Bitte gib einen Grund für die Rückgabe an."
        elif decision not in ("approved", "rejected"):
            error = "Bitte wähle Freigeben oder Mit Begründung zurückgeben."
        if error:
            return render(
                request,
                "billing/consent_decision_error.html",
                {
                    "camp": camp,
                    "item": item,
                    "reason": reason,
                    "retry_decision": decision,
                    "error": error,
                    "return_url": return_url,
                    "return_page": query.get("page", "1"),
                    "return_position": query.get("position", "0"),
                    "status_filter": query.get("status", ""),
                    "messages": (),
                },
                status=400,
            )
        if (
            decision == "approved"
            and item.definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
            and not guardian_submission_is_effective(item)
        ):
            return conflict("Die Vertretungszuordnung muss erneut geprüft werden.")
        if decision == "approved" and item.intake_source == ConsentSubmission.IntakeSource.KIOSK_UPLOAD:
            signer = item.guardian_signer_contact
            profile = item.profile
            participant = profile.participant if profile.participant_id is not None else None
            family_member = profile.family_member if profile.family_member_id is not None else None
            guardian = family_member.guardian if family_member is not None else None
            camp_id_for_profile = (
                participant.camp_id if participant is not None else guardian.camp_id if guardian is not None else None
            )
            if (
                signer is None
                or signer.profile_id != item.profile_id
                or signer.status != "verified"
                or signer.verified_by_id is None
                or signer.verified_at is None
                or not signer.verification_basis.strip()
                or signer.name.strip().casefold() != item.guardian_signer_name.strip().casefold()
                or camp_id_for_profile != camp_id
                or item.definition.declarant_role != CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
            ):
                return conflict("Die Vertretungszuordnung muss erneut geprüft werden.")
        item.status = decision
        item.reviewed_by_id = request.user.pk
        item.reviewed_at = timezone.now()
        item.rejection_reason = reason if decision == "rejected" else ""
        item.save(update_fields=["status", "reviewed_by", "reviewed_at", "rejection_reason"])
        if decision == "rejected":
            from .consent_review_notifications import schedule_return_notice

            schedule_return_notice(item)
    messages.success(request, "Prüfentscheidung gespeichert.")
    if query:
        query["reviewed"] = str(submission_id)
    return redirect(reverse("consent-submissions", args=[camp_id], query=query))


@never_cache
@admin_required
@require_GET
def requirements_overview(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Show current requirements for every active camp identity, including missing submissions."""
    camp = get_object_or_404(Camp, pk=camp_id)
    statuses = {
        "missing": "Fehlt",
        "pending": "Fehlt",
        "unresolved": "Ungeklärt",
        "submitted": "In Prüfung",
        "rejected": "Korrektur erforderlich",
        "approved": "Freigegeben",
        "not_required": "Nicht erforderlich",
    }
    status_filter = request.GET.get("status", "")
    if status_filter not in {"", "missing", "unresolved", "submitted", "rejected", "approved"}:
        return HttpResponse(status=400)
    participants = (
        Participant.objects.filter(camp=camp, archived_at__isnull=True)
        .exclude(status=Participant.Status.CANCELLED)
        .select_related("camp")
    )

    family = (
        ParticipantFamilyMember.objects.filter(guardian__camp=camp, guardian__archived_at__isnull=True, is_active=True)
        .exclude(guardian__status=Participant.Status.CANCELLED)
        .select_related("guardian__camp")
    )
    subjects: list[Participant | ParticipantFamilyMember] = [*participants, *family]
    subjects.sort(
        key=lambda subject: (
            subject.last_name.casefold(),
            subject.first_name.casefold(),
            isinstance(subject, ParticipantFamilyMember),
            subject.pk,
        ),
    )
    rows = []
    for subject, requirements in zip(subjects, get_consent_requirements_for_subjects(subjects), strict=True):
        visible = [
            {"requirement": item, "label": statuses[item.status]}
            for item in requirements
            if not status_filter
            or item.status == status_filter
            or (status_filter == "missing" and item.status == "pending")
        ]
        if visible or not status_filter:
            rows.append({"subject": subject, "requirements": visible})
    page = Paginator(rows, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "billing/consent_overview.html",
        {
            "camp": camp,
            "page_obj": page,
            "status_filter": status_filter,
        },
    )


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def paper_intake(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Record an actually received paper scan as an immutable versioned submission."""
    camp = get_object_or_404(Camp, pk=camp_id)
    if not feature_enabled(camp, "consent"):
        return access_denied(request, detail="Lagerregeln und Unterlagen sind für dieses Lager ausgeschaltet.")
    active_participants = (
        Participant.objects.filter(camp=camp, archived_at__isnull=True)
        .exclude(status=Participant.Status.CANCELLED)
        .order_by("last_name", "first_name", "pk")
    )
    active_family = (
        ParticipantFamilyMember.objects.filter(guardian__camp=camp, guardian__archived_at__isnull=True, is_active=True)
        .exclude(guardian__status=Participant.Status.CANCELLED)
        .select_related("guardian")
        .order_by("last_name", "first_name", "pk")
    )
    choices = [
        (f"participant:{item.pk}", f"{item.first_name} {item.last_name} · Teilnehmende") for item in active_participants
    ] + [(f"family:{item.pk}", f"{item.first_name} {item.last_name} · Familienmitglied") for item in active_family]
    published = CampConsentDefinitionVersion.objects.filter(camp=camp, status="published")
    current = published.filter(key=OuterRef("key")).order_by("-version").values("pk")[:1]
    definitions = list(
        published.filter(
            pk=Subquery(current),
            kind=CampConsentDefinitionVersion.Kind.DECLARATION,
            input_mode__in=["upload", "either"],
        )
        .defer("pdf_data")
        .order_by("key")
    )
    contact_query = Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp)
    contacts = list(
        ConsentGuardianContact.objects.filter(
            contact_query,
            status=ConsentGuardianContact.Status.VERIFIED,
            verified_by__isnull=False,
            verified_at__isnull=False,
        ).select_related("profile__participant", "profile__family_member")
    )
    contact_choices = [
        (item.pk, f"{item.name} · {item.profile.participant or item.profile.family_member}")
        for item in contacts
        if item.verification_basis.strip()
    ]

    def paper_form(field: str = "", error: str = "", *, status: int = 400) -> HttpResponse:
        return render(
            request,
            "billing/consent_paper_intake.html",
            {
                "camp": camp,
                "subjects": choices,
                "definitions": definitions,
                "contacts": contact_choices,
                "invalid": field,
                "error": error,
            },
            status=status if field else 200,
        )

    def conflict(detail: str) -> HttpResponse:
        return render(
            request,
            "billing/consent_problem.html",
            {
                "camp": camp,
                "detail": detail,
                "messages": (),
                "return_url": reverse("consent-paper-intake", args=[camp_id]),
            },
            status=409,
        )

    if request.method == "GET":
        return paper_form()

    subject_key = request.POST.get("subject", "")
    subject_type, separator, raw_id = subject_key.partition(":")
    if not separator or subject_type not in {"participant", "family"} or not re.fullmatch(r"[0-9]{1,18}", raw_id):
        return paper_form("subject", "Bitte eine Person aus diesem Lager auswählen.")
    subject_query: QuerySet[Participant | ParticipantFamilyMember] = (
        active_participants if subject_type == "participant" else active_family
    )
    subject = get_object_or_404(subject_query, pk=int(raw_id))
    raw_definition = request.POST.get("definition", "")
    if not re.fullmatch(r"[0-9]{1,18}", raw_definition):
        return paper_form("definition", "Bitte eine aktuelle Erklärung auswählen.")
    definition = get_object_or_404(
        CampConsentDefinitionVersion.objects.defer("pdf_data"),
        pk=int(raw_definition),
        camp=camp,
        status=CampConsentDefinitionVersion.Status.PUBLISHED,
        input_mode__in=[
            CampConsentDefinitionVersion.InputMode.UPLOAD,
            CampConsentDefinitionVersion.InputMode.EITHER,
        ],
    )
    if definition not in definitions:
        return conflict("Diese Fassung ist nicht mehr aktuell. Bitte neu laden.")
    role = request.POST.get("declarant_role", "")
    if role != definition.declarant_role:
        return paper_form(
            "declarant_role",
            f"Diese Fassung verlangt „{definition.get_declarant_role_display()}“. Bitte prüfe die Rolle.",
        )

    def applies_to(person: Participant | ParticipantFamilyMember) -> bool:
        return any(
            item.definition.pk == definition.pk
            and item.role == role
            and item.status not in {"not_required", "unresolved"}
            for item in get_consent_requirements(person)
        )

    if not applies_to(subject):
        return paper_form("definition", "Diese Erklärung gehört nicht zu dieser Person und Rolle.")
    profile_owner: dict[str, Any] = (
        {"participant": subject} if isinstance(subject, Participant) else {"family_member": subject}
    )
    contact = None
    contact_id = request.POST.get("guardian_contact", "")
    if role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN:
        if not re.fullmatch(r"[0-9]{1,18}", contact_id):
            return paper_form(
                "guardian_contact", "Für eine Vertretungserklärung muss ein geprüfter Kontakt ausgewählt werden."
            )
        contact = get_object_or_404(
            ConsentGuardianContact,
            pk=int(contact_id),
            profile__in=ConsentProfile.objects.filter(**profile_owner),
            status=ConsentGuardianContact.Status.VERIFIED,
            verified_by__isnull=False,
            verified_at__isnull=False,
        )
    elif contact_id:
        return paper_form("guardian_contact", "Ein Vertretungskontakt passt nicht zu einer eigenen Erklärung.")

    upload = request.FILES.get("attachment")
    if upload is None:
        return paper_form("attachment", "Bitte einen Scan auswählen.", status=422)
    try:
        attachment_data, content_type = validate_consent_upload(upload)
    except ValidationError as exc:
        return paper_form("attachment", " ".join(exc.messages), status=422)
    try:
        with transaction.atomic():
            locked_camp = Camp.objects.select_for_update().get(pk=camp.pk)
            if not feature_enabled(locked_camp, "consent"):
                return access_denied(request, detail="Lagerregeln und Unterlagen sind für dieses Lager ausgeschaltet.")
            lock_camp_attachment_quota(locked_camp.pk)
            locked_subject = subject_query.select_for_update().filter(pk=subject.pk).first()
            if locked_subject is None or not applies_to(locked_subject):
                return conflict("Die Personenauswahl oder Zuordnung dieser Fassung ist nicht mehr aktuell.")
            current_id = (
                CampConsentDefinitionVersion.objects.filter(
                    camp=locked_camp, key=definition.key, status=CampConsentDefinitionVersion.Status.PUBLISHED
                )
                .order_by("-version")
                .values_list("pk", flat=True)
                .first()
            )
            if current_id != definition.pk:
                return conflict("Die Fassung wurde geändert. Bitte neu laden.")
            profile, _ = ConsentProfile.objects.get_or_create(**profile_owner)
            submissions = ConsentSubmission.objects.filter(profile=profile, definition=definition)
            last = submissions.defer("attachment_data").order_by("-revision").first()
            effective_submission = last
            if contact is not None:
                contact = (
                    ConsentGuardianContact.objects.select_for_update()
                    .filter(
                        pk=contact.pk,
                        profile=profile,
                        status=ConsentGuardianContact.Status.VERIFIED,
                        verified_by__isnull=False,
                        verified_at__isnull=False,
                    )
                    .first()
                )
                if contact is None or not contact.verification_basis.strip():
                    return conflict("Die Vertretungszuordnung wurde geändert. Bitte neu laden.")
                effective_submission = current_guardian_submission(submissions)
            if effective_submission is not None and effective_submission.status != ConsentSubmission.Status.REJECTED:
                return conflict("Für diese Fassung liegt bereits eine Einreichung vor.")
            enforce_camp_attachment_quota(camp.pk, len(attachment_data))
            ConsentSubmission.objects.create(
                profile=profile,
                definition=definition,
                guardian_contact=contact,
                revision=last.revision + 1 if last else 1,
                attachment_data=attachment_data,
                attachment_content_type=content_type,
                intake_source=ConsentSubmission.IntakeSource.PAPER,
                received_by=cast(User, request.user),
                paper_declarant_role=role,
            )
    except ConsentCampAttachmentQuotaExceeded:
        return paper_form("attachment", "Das Speicherbudget für Unterlagen dieses Lagers ist erreicht.", status=422)
    else:
        messages.success(request, "Papiernachweis mit Scan zur Prüfung eingereicht.")
        return redirect("consent-submissions", camp_id=camp_id)
