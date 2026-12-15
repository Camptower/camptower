"""Camp rule versions and authenticated access to their PDF attachments."""

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import BooleanField, Exists, ExpressionWrapper, Max, OuterRef, Q, Subquery
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .feature_controls import feature_enabled
from .models import Camp, CampConsentDefinitionVersion, ConsentSubmission
from .permissions import admin_required, is_admin
from .profile_views import _active_identity

MAX_PDF_BYTES = 10 * 1024 * 1024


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
        return data

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("text") and not cleaned.get("pdf"):
            raise ValidationError("Bitte Regeltext oder PDF hinterlegen.")
        return cleaned


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def rules_manage(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Create drafts and explicitly publish a selected camp rule version."""
    camp = get_object_or_404(Camp, pk=camp_id)
    form = RuleVersionForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        with transaction.atomic():
            Camp.objects.select_for_update().get(pk=camp.pk)
            if request.POST.get("action") == "publish":
                value = request.POST.get("version", "")
                if not value.isascii() or not value.isdigit() or len(value) > 18:
                    return HttpResponse(status=400)
                version_id = int(value)
                version = get_object_or_404(CampConsentDefinitionVersion, camp=camp, kind="rule", pk=version_id)
                try:
                    version.publish()
                except ValidationError as error:
                    messages.error(request, " ".join(error.messages))
                else:
                    messages.success(request, "Die Fassung wurde veröffentlicht.")
                return redirect("consent-rules-manage", camp_id=camp.pk)
            if form.is_valid():
                latest = CampConsentDefinitionVersion.objects.filter(camp=camp, key="rules").aggregate(n=Max("version"))
                CampConsentDefinitionVersion.objects.create(
                    camp=camp,
                    key="rules",
                    version=(latest["n"] or 0) + 1,
                    kind="rule",
                    title=form.cleaned_data["title"],
                    text=form.cleaned_data["text"],
                    pdf_data=form.cleaned_data["pdf"],
                )
                messages.success(request, "Entwurf gespeichert. Bitte vor der Veröffentlichung prüfen.")
                return redirect("consent-rules-manage", camp_id=camp.pk)
    versions = (
        CampConsentDefinitionVersion.objects.filter(camp=camp, kind="rule")
        .defer("pdf_data")
        .annotate(has_pdf=ExpressionWrapper(Q(pdf_data__isnull=False), output_field=BooleanField()))
    )
    latest_submission = (
        ConsentSubmission.objects.filter(profile_id=OuterRef("profile_id"), definition_id=OuterRef("definition_id"))
        .order_by("-revision")
        .values("pk")[:1]
    )
    newer_version = CampConsentDefinitionVersion.objects.filter(
        camp=camp, key=OuterRef("definition__key"), status="published", version__gt=OuterRef("definition__version")
    )
    pending_filter = request.GET.get("status", "")
    submissions = (
        ConsentSubmission.objects.filter(definition__camp=camp, pk=Subquery(latest_submission))
        .select_related("profile__participant", "profile__family_member", "definition", "reviewed_by")
        .defer("definition__pdf_data")
        .annotate(
            is_current=~Exists(newer_version),
            has_pdf=ExpressionWrapper(Q(definition__pdf_data__isnull=False), output_field=BooleanField()),
        )
        .order_by("status", "-submitted_at")
    )
    if pending_filter in ("submitted", "approved", "rejected"):
        submissions = submissions.filter(status=pending_filter)
    rows = list(submissions)
    history_by_pair: dict[tuple[int, int], list[ConsentSubmission]] = {}
    # Fetch prior attempts once; never replace a returned attempt with its successor.
    history = (
        ConsentSubmission.objects.filter(
            definition__camp=camp,
            profile_id__in=[item.profile_id for item in rows],
            definition_id__in=[item.definition_id for item in rows],
        )
        .select_related("reviewed_by")
        .order_by("-revision")
    )
    for attempt in history:
        history_by_pair.setdefault((attempt.profile_id, attempt.definition_id), []).append(attempt)
    for item in rows:
        item.history = [  # type: ignore[attr-defined]
            attempt
            for attempt in history_by_pair.get((item.profile_id, item.definition_id), [])
            if attempt.revision < item.revision
        ]
    return render(
        request,
        "billing/consent_rules_manage.html",
        {
            "camp": camp,
            "active_camp": camp,
            "form": form,
            "versions": versions,
            "submissions": rows,
            "status_filter": pending_filter,
        },
    )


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
    decision = request.POST.get("decision")
    reason = request.POST.get("reason", "").strip()
    if decision not in ("approved", "rejected") or len(reason) > 2000 or (decision == "rejected" and not reason):
        return HttpResponse("Bitte Entscheidung und bei Korrekturen eine Begründung angeben.", status=400)
    with transaction.atomic():
        get_object_or_404(Camp.objects.select_for_update(), pk=camp_id)
        item = get_object_or_404(
            ConsentSubmission.objects.select_for_update().select_related("definition"),
            pk=submission_id,
            definition__camp_id=camp_id,
        )
        newer = CampConsentDefinitionVersion.objects.filter(
            camp_id=camp_id,
            key=item.definition.key,
            status="published",
            version__gt=item.definition.version,
        ).exists()
        later_attempt = ConsentSubmission.objects.filter(
            profile_id=item.profile_id, definition_id=item.definition_id, revision__gt=item.revision
        ).exists()
        if item.status != "submitted" or newer or later_attempt:
            return HttpResponse("Dieser Prüfstand ist veraltet. Bitte die Liste neu laden.", status=409)
        item.status = decision
        item.reviewed_by_id = request.user.pk
        item.reviewed_at = timezone.now()
        item.rejection_reason = reason if decision == "rejected" else ""
        item.save(update_fields=["status", "reviewed_by", "reviewed_at", "rejection_reason"])
    messages.success(request, "Prüfentscheidung gespeichert.")
    return redirect("consent-rules-manage", camp_id=camp_id)
