import logging

from django.db import DatabaseError, connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache

from billing import branding

logger = logging.getLogger(__name__)


def healthcheck(request: HttpRequest) -> JsonResponse:
    """Report application readiness without exposing operational details."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Healthcheck database query failed")
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


@never_cache
def platform_icon(_request: HttpRequest, *, tab_icon: bool = False) -> HttpResponse:
    """Redirect conventional platform icon paths to the installed app icon."""
    brand = branding.current()
    if brand.digest:
        return redirect(branding.icon_url(brand))
    asset = "billing/camptower-logo.svg" if tab_icon else "billing/icons/camptower-icon-192.png"
    return redirect(static(asset), permanent=True)


def page_not_found(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    """Render the custom page for unknown URLs."""
    return render(request, "404.html", status=404)


@never_cache
def access_denied(
    request: HttpRequest,
    exception: Exception | None = None,
    *,
    detail: str = "Du hast keine Berechtigung für diese Aktion.",
    stale_form: bool = False,
    profile: bool = False,
) -> HttpResponse:
    """Offer a fixed way back without echoing exception, request or referrer data."""
    if (
        request.content_type == "application/json"
        or request.get_preferred_type(["text/html", "application/json"]) == "application/json"
    ):
        return JsonResponse({"error": detail}, status=403)
    mode = request.resolver_match.kwargs.get("kiosk_mode") if request.resolver_match else None
    context = {
        "detail": detail,
        "stale_form": stale_form,
        "profile_return": profile,
        "messages": (),
        "error_base": "base.html",
    }
    if stale_form:
        # CSRF failures can precede any database-backed view or authentication.
        context["brand"] = branding.template_branding()
    if mode in {"private", "central"}:
        from billing.views import kiosk_denial_context

        context.update(kiosk_denial_context(request, mode, stale_form=stale_form))
    return render(request, "403.html", context, status=403)


def csrf_failure(request: HttpRequest, reason: str = "") -> HttpResponse:
    """Reject the stale submission without sending it again or exposing the reason."""
    response = access_denied(request, detail="Bitte öffne das Formular erneut.", stale_form=True)
    # CSRF checks run before token confirmation views can protect their own paths.
    response["Referrer-Policy"] = "strict-origin"
    return response
