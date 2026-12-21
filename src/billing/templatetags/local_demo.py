"""Public, synthetic fixture values for the loopback test launcher only."""

from urllib.parse import urlsplit

from django import template
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.db import connection
from django.db.models import prefetch_related_objects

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

    # Render only fixed, public fixture values. Never expose a stored hash.
    from billing.management.commands import seed_local_test_db as demo

    if screen == "admin":
        return {
            "screen": screen,
            "rows": [
                ("Adam Admin · Verwaltung", "local-admin", demo.ADMIN_PASSWORD, ""),
                ("Lina Leitung · Lagerleitung", "local-lead", demo.VISUAL_DEMO_PASSWORD, ""),
                ("Eva Einsatz · Bearbeitung", "local-editor", demo.EDITOR_PASSWORD, ""),
                ("Hanna Hübers · Verpflegung", "local-huebers", demo.HUEBERS_PASSWORD, ""),
                ("Gerd Gast · ohne Verwaltungsrechte", "local-visitor", demo.VISUAL_DEMO_PASSWORD, ""),
                ("Ivo Inaktiv · Anmeldung gesperrt", "local-inactive", demo.INACTIVE_PASSWORD, ""),
            ],
        }
    if screen == "access":
        access = demo.CampKioskAccess.objects.filter(camp__is_active=True).first()
        if not access or not access.check_pin(demo.SHARED_KIOSK_PIN):
            return {}
        return {"screen": screen, "rows": [("Gemeinsame Lager-PIN", "", demo.SHARED_KIOSK_PIN, "")]}
    camp = context.get("camp")
    if screen != "person" or not camp:
        return {}
    rows = {
        demo.ACTIVE_CAMP_NAME: [
            ("Mara Morgenstern", "", "2468"),
            ("Nils Nebelung", "", "2468"),
            ("Oona Ostwind", "", "2468"),
            ("Nora Nordwind", "", "2468"),
            ("Ben Nordwind · Begleitperson", "", "9753"),
        ],
        demo.VISUAL_DEMO_CAMP: [
            ("Mira Morgen", "", "2468"),
            ("Maximilian-Alexander Sonnenberg-Westerhagen-Rheinaue", "", "2468"),
        ],
        "Demo: Lagerregeln und Unterlagen": [("Paul Vater", "", "2468")],
    }.get(camp.name, [])
    # Use the actual form token and seed ownership. A duplicate display name
    # must never cause us to submit the PIN for another person's account.
    targets = getattr(context.get("form"), "login_targets", ())
    owned = set(
        demo.LocalSeedOwnership.objects.filter(
            seed_key=demo.SEED_KEY,
            model_label__in=[demo.Participant._meta.label_lower, demo.ParticipantFamilyMember._meta.label_lower],
        ).values_list("model_label", "object_id")
    )
    candidates = {}
    names = {name.split(" · ", 1)[0] for name, _, _ in rows}
    for target in targets:
        person = target["family_member"] or target["participant"]
        if person.full_name in names and (person._meta.label_lower, str(person.pk)) in owned:
            candidates.setdefault(person.full_name, []).append((person, target["token"]))
    for model in (demo.Participant, demo.ParticipantFamilyMember):
        people = [person for group in candidates.values() for person, _ in group if isinstance(person, model)]
        prefetch_related_objects(people, "pin")
    accounts = []
    for name, username, pin in rows:
        matches = candidates.get(name.split(" · ", 1)[0], [])
        if len(matches) != 1:
            continue
        person, token = matches[0]
        record = getattr(person, "pin", None)
        # check_pin updates lockout counters. Rendering the page must be read-only.
        if record and not record.must_set_pin and not record.is_locked and check_password(pin, record.pin_hash):
            accounts.append((name, username, pin, token))
    return {"screen": screen, "rows": accounts}
