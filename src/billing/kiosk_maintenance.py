"""Render the planned per-camp kiosk lock without relaxing access checks."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.cache import patch_cache_control, patch_vary_headers

from .models import Camp


def active_maintenance() -> Camp | None:
    """Resolve the single active camp only when maintenance is enabled."""
    return (
        Camp.objects.filter(is_active=True, kiosk_maintenance_enabled=True)
        .only("kiosk_maintenance_message", "kiosk_maintenance_until")
        .first()
    )


def maintenance_response(request: HttpRequest, camp: Camp, kiosk_mode: str) -> HttpResponse:
    """Return a cache-safe 503 containing only the explicitly public notice."""
    from .views import _kiosk_context

    response = render(
        request,
        "billing/kiosk_maintenance.html",
        {
            **_kiosk_context(kiosk_mode),
            "kiosk_autologout": False,
            "kiosk_access_prompt": True,
            "maintenance_message": camp.kiosk_maintenance_message,
            "maintenance_until": camp.kiosk_maintenance_until,
        },
        status=503,
    )
    response["X-CampTower-Notice"] = "maintenance"
    patch_cache_control(response, no_store=True, private=True)
    patch_vary_headers(response, ("Cookie",))
    return response
