"""Administrative views for KJFP export overview, workbook, and receipt bundle downloads."""

from django.http import Http404, HttpRequest
from django.http.response import HttpResponseBase
from django.shortcuts import get_object_or_404, render
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .feature_controls import feature_enabled
from .kjfp import build_kjfp_report
from .kjfp_export import kjfp_bundle_response, kjfp_workbook_response
from .models import Camp
from .permissions import admin_required


def _export_camp(camp_id: int) -> Camp:
    camp = get_object_or_404(Camp, pk=camp_id)
    if not feature_enabled(camp, "kjfp"):
        raise Http404
    return camp


def _private_response(response: HttpResponseBase) -> HttpResponseBase:
    """Prevent sensitive KJFP participant data from entering shared caches."""
    patch_cache_control(response, private=True, no_store=True)
    patch_vary_headers(response, ("Cookie",))
    return response


@never_cache
@admin_required
@require_GET
def camp_kjfp_export_overview(request: HttpRequest, camp_id: int) -> HttpResponseBase:
    """Render the administrator-only KJFP pre-check and export preview for one camp."""
    camp = _export_camp(camp_id)
    report = build_kjfp_report(camp)
    response = render(
        request,
        "billing/camp_kjfp_export.html",
        {
            "camp": camp,
            "report": report,
        },
    )
    return _private_response(response)


@never_cache
@admin_required
@require_GET
def camp_kjfp_export_workbook(request: HttpRequest, camp_id: int) -> HttpResponseBase:
    """Download the administrator-only KJFP Excel workbook for one camp."""
    camp = _export_camp(camp_id)
    return _private_response(kjfp_workbook_response(camp))


@never_cache
@admin_required
@require_GET
def camp_kjfp_export_bundle(request: HttpRequest, camp_id: int) -> HttpResponseBase:
    """Download the administrator-only KJFP ZIP archive with workbook and receipts."""
    camp = _export_camp(camp_id)
    return _private_response(kjfp_bundle_response(camp))
