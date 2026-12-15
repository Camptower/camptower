"""Private and central kiosk access to the signed-in person's camp declarations."""

import json
from typing import Any

from django.contrib import messages
from django.db import transaction
from django.db.models import BooleanField, ExpressionWrapper, OuterRef, Q, Subquery
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .feature_controls import feature_enabled
from .models import Camp, CampConsentDefinitionVersion, ConsentProfile, ConsentSubmission
from .profile_views import _active_identity
from .views import _kiosk_context, _kiosk_route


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
    return strokes


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def consent_menu(request: HttpRequest, kiosk_mode: str, settings_page: bool = False) -> HttpResponse:
    """Display current published versions or save an explicit, identity-scoped action."""
    identity = _active_identity(request, kiosk_mode)
    if identity is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    participant, member = identity
    camp = participant.camp
    if request.method == "POST":
        camp = Camp.objects.select_for_update().get(pk=camp.pk)
    if not feature_enabled(camp, "consent"):
        return HttpResponseForbidden("Lagerregeln und Unterlagen sind für dieses Lager ausgeschaltet.")
    owner: dict[str, Any] = {"family_member": member} if member else {"participant": participant}
    published = CampConsentDefinitionVersion.objects.filter(camp=camp, status="published")
    latest = published.filter(key=OuterRef("key")).order_by("-version").values("pk")[:1]
    current = published.filter(pk=Subquery(latest))
    if request.method == "POST":
        if settings_page and "signature" not in request.POST:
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
            return HttpResponseBadRequest("Bitte bestätige die angezeigte Fassung ausdrücklich.")
        strokes = []
        if settings_page:
            try:
                strokes = _signature_strokes(request.POST.get("signature", ""))
            except (ValueError, RecursionError):
                return HttpResponseBadRequest("Die Unterschrift konnte nicht gelesen werden.")
        definition = get_object_or_404(current, pk=int(version))
        submission_profile, _ = ConsentProfile.objects.get_or_create(**owner)
        last = (
            ConsentSubmission.objects.filter(profile=submission_profile, definition=definition)
            .order_by("-revision")
            .first()
        )
        if last is None or last.status == "rejected":
            if request.POST.get("previous", "0") != str(last.pk if last else 0):
                return HttpResponse("Der Stand wurde geändert. Bitte neu laden.", status=409)
            ConsentSubmission.objects.create(
                profile=submission_profile,
                definition=definition,
                revision=last.revision + 1 if last else 1,
                signature_strokes=strokes,
            )
        messages.success(request, "Deine Bestätigung wurde eingereicht.")
        return redirect(_kiosk_route(kiosk_mode, "consent"))

    profile = ConsentProfile.objects.filter(**owner).first()
    context = {
        **_kiosk_context(kiosk_mode, camp=camp),
        "participant": participant,
        "subject": member or participant,
        "compact": bool(profile and profile.compact),
        "large_text": bool(profile and profile.large_text),
    }
    submissions = ConsentSubmission.objects.filter(profile=profile, definition_id=OuterRef("pk")).order_by("-revision")
    rows = []
    for item in current.defer("pdf_data").annotate(
        submission_time=Subquery(submissions.values("submitted_at")[:1]),
        submission_status=Subquery(submissions.values("status")[:1]),
        submission_id=Subquery(submissions.values("pk")[:1]),
        rejection=Subquery(submissions.values("rejection_reason")[:1]),
        has_pdf=ExpressionWrapper(Q(pdf_data__isnull=False), output_field=BooleanField()),
    ):
        rows.append(
            {
                "definition": item,
                "submitted_at": item.submission_time,
                "status": item.submission_status,
                "previous": item.submission_id or 0,
                "reason": item.rejection,
                "can_submit": item.submission_status in (None, "rejected"),
            }
        )
    context.update(
        rows=rows,
        submitted_count=sum(row["status"] == "submitted" for row in rows),
        approved_count=sum(row["status"] == "approved" for row in rows),
        open_count=sum(row["can_submit"] for row in rows),
    )
    return render(
        request, "billing/kiosk_consent_settings.html" if settings_page else "billing/kiosk_consent.html", context
    )
