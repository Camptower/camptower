from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache

from . import branding

PWA_CACHE_VERSION = 100
PWA_SURFACE_CACHE_VERSIONS = {
    "admin": PWA_CACHE_VERSION + 4,
    "kiosk": PWA_CACHE_VERSION + 2,
    "central": PWA_CACHE_VERSION + 1,
}

PWA_SURFACES: dict[str, dict[str, str]] = {
    "admin": {
        "name": "Fliegerlager Verwaltung",
        "short_name": "Verwaltung",
        "scope": "/",
        "start_url": "/camps/",
        "icon": "camptower-icon",
    },
    "kiosk": {
        "name": "Fliegerlager",
        "short_name": "Fliegerlager",
        "scope": "/kiosk/",
        "start_url": "/kiosk/",
        "icon": "camptower-icon",
    },
    "central": {
        "name": "Fliegerlager Kiosk",
        "short_name": "Kiosk",
        "scope": "/central/kiosk/",
        "start_url": "/central/kiosk/",
        "icon": "camptower-icon",
    },
}


@never_cache
def manifest(_request: HttpRequest, surface: str) -> JsonResponse:
    """Return a surface-specific web app manifest."""
    config = PWA_SURFACES[surface]
    icon = config["icon"]
    manifest_config = {key: value for key, value in config.items() if key != "icon"}
    icons = [
        {
            "src": static(f"billing/icons/{icon}-192.png"),
            "sizes": "192x192",
            "type": "image/png",
            "purpose": "any",
        },
        {
            "src": static(f"billing/icons/{icon}-512.png"),
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "any",
        },
        {
            "src": static(f"billing/icons/{icon}-512.png"),
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "maskable",
        },
    ]
    brand = branding.current()
    if brand.display_name:
        suffix = {"admin": " Verwaltung", "kiosk": "", "central": " Zentralkiosk"}[surface]
        short_suffix = {"admin": " Admin", "kiosk": "", "central": " ZK"}[surface]
        manifest_config["name"] = brand.display_name + suffix
        manifest_config["short_name"] = brand.display_name[: 16 - len(short_suffix)].rstrip() + short_suffix
    if brand.digest:
        for entry, variant in zip(icons, branding.VARIANTS, strict=True):
            entry["src"] = branding.icon_url(brand, variant)
    return JsonResponse(
        {
            **manifest_config,
            "id": config["start_url"],
            "display": "standalone",
            "background_color": "#f7f7f5",
            "theme_color": "#1f5d42",
            "lang": "de-DE",
            "icons": icons,
        },
        content_type="application/manifest+json",
    )


def _offline_shifts_enabled(surface: str | None) -> bool:
    if surface != "kiosk":
        return False

    from .offline_shifts import authority

    return authority() is not None


def _cache_name(surface: str, shifts: bool) -> str:
    suffix = "-private-v2" if shifts else ""
    return f"fliegerlager-{surface}-v{PWA_SURFACE_CACHE_VERSIONS[surface]}{suffix}"


def service_worker(request: HttpRequest, surface: str) -> HttpResponse:
    """Serve the service worker at a URL matching its allowed scope."""
    config = PWA_SURFACES[surface]
    offline_url = f"/offline/?surface={surface}"
    shifts = _offline_shifts_enabled(surface)
    response = render(
        request,
        "billing/service_worker.js",
        {
            "cache_name": _cache_name(surface, shifts),
            "cache_prefix": f"fliegerlager-{surface}-",
            "local_live_ui": settings.LOCAL_TEST_LIVE_UI,
            "offline_url": offline_url,
            "offline_shifts": shifts,
            "notification_icon_url": static(f"billing/icons/{config['icon']}-192.png"),
            "static_assets": [
                offline_url,
                *([static("billing/offline-shifts.js"), static("billing/offline-shifts.css")] if shifts else []),
                static("billing/app-v8.css"),
                static("billing/kiosk-recovery.css"),
                static("billing/kiosk-shell-layout.css"),
                static("billing/kiosk-expense-request.css"),
                static("billing/stitch-fonts.css"),
                static("billing/fonts/archivo-400-800-latin.woff2"),
                static("billing/fonts/archivo-400-800-latin-ext.woff2"),
                static("billing/fonts/lato-400-latin.woff2"),
                static("billing/fonts/lato-400-latin-ext.woff2"),
                static("billing/fonts/lato-700-latin.woff2"),
                static("billing/fonts/lato-700-latin-ext.woff2"),
                static("billing/fonts/splinesansmono-400-700-latin.woff2"),
                static("billing/fonts/splinesansmono-400-700-latin-ext.woff2"),
                static("billing/admin-redesign.css"),
                static("billing/admin-mobile-menu.css"),
                static("billing/admin-mobile-menu.js"),
                static("billing/theme.js"),
                static("billing/pwa.js"),
                static("billing/dialog-scroll-lock.js"),
                static("billing/contextual-dialog.js"),
                static("billing/own-profile.css"),
                static("billing/passkeys.js"),
                static("billing/table_tools.js"),
                static("billing/camptower-logo.svg"),
                static(f"billing/icons/{config['icon']}-192.png"),
                static(f"billing/icons/{config['icon']}-512.png"),
            ],
        },
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = config["scope"]
    response["Cache-Control"] = "no-store" if settings.LOCAL_TEST_LIVE_UI else "no-cache"
    return response


def offline(request: HttpRequest) -> HttpResponse:
    """Render a generic offline fallback without application data."""
    surface = request.GET.get("surface")
    response = render(
        request,
        "billing/offline.html",
        {"pwa_surface": surface, "offline_shifts": _offline_shifts_enabled(surface)},
    )
    response["X-CampTower-Shell"] = "card-v1"
    return response


def pwa_template_context(surface: str) -> dict[str, Any]:
    """Return manifest and service-worker URLs for a PWA surface."""
    from django.urls import reverse

    suffix = "kiosk" if surface == "kiosk" else surface
    return {
        "pwa_surface": surface,
        "pwa_cache_version": PWA_CACHE_VERSION,
        "offline_shifts": _offline_shifts_enabled(surface),
        "offline_cache": _cache_name(surface, True) if surface == "kiosk" else "",
        "pwa_manifest_url": reverse(f"pwa-manifest-{suffix}"),
        "pwa_worker_url": reverse(f"pwa-worker-{suffix}"),
        "pwa_worker_scope": PWA_SURFACES[surface]["scope"],
        "pwa_icon_url": static(f"billing/icons/{PWA_SURFACES[surface]['icon']}-192.png"),
        "pwa_local_live_ui": settings.LOCAL_TEST_LIVE_UI,
    }
