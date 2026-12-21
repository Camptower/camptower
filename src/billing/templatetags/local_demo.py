"""Public, synthetic fixture values for the loopback test launcher only."""

from urllib.parse import urlsplit

from django import template
from django.conf import settings
from django.db import connection

register = template.Library()
_LOOPBACK = {"127.0.0.1", "::1"}


@register.inclusion_tag("includes/local_demo_logins.html", takes_context=True)
def local_demo_logins(context, screen):
    request = context.get("request")
    if (
        not settings.DEBUG
        or not settings.LOCAL_TEST_INSTANCE
        or not request
        or request.META.get("REMOTE_ADDR") not in _LOOPBACK
        or urlsplit("//" + request.get_host()).hostname not in _LOOPBACK | {"localhost"}
        or connection.vendor != "sqlite"
    ):
        return {}

    # Never read an account's current password, PIN or configuration from the database.
    from billing.management.commands import seed_local_test_db as demo

    if screen == "admin":
        return {
            "rows": [
                ("Adam Admin · Verwaltung", "local-admin", demo.ADMIN_PASSWORD),
                ("Lina Leitung · Lagerleitung", "local-lead", demo.VISUAL_DEMO_PASSWORD),
                ("Eva Einsatz · Bearbeitung", "local-editor", demo.EDITOR_PASSWORD),
                ("Hanna Hübers · Verpflegung", "local-huebers", demo.HUEBERS_PASSWORD),
                ("Gerd Gast · ohne Verwaltungsrechte", "local-visitor", demo.VISUAL_DEMO_PASSWORD),
                ("Ivo Inaktiv · Anmeldung gesperrt", "local-inactive", demo.INACTIVE_PASSWORD),
            ]
        }
    if screen == "access":
        return {"rows": [("Gemeinsame Lager-PIN", "", demo.SHARED_KIOSK_PIN)]}
    camp = context.get("camp")
    if screen != "person" or not camp:
        return {}
    return {
        "rows": {
            demo.ACTIVE_CAMP_NAME: [("Nora Nordwind", "", "2468"), ("Ben Nordwind · Begleitperson", "", "9753")],
            demo.VISUAL_DEMO_CAMP: [
                ("Mira Morgen", "", "2468"),
                ("Maximilian-Alexander Sonnenberg-Westerhagen-Rheinaue", "", "2468"),
            ],
            "Demo: Lagerregeln und Unterlagen": [("Paul Vater", "", "2468")],
        }.get(camp.name, [])
    }
