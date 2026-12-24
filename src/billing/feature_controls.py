"""Known participant features and their per-camp overrides."""

from __future__ import annotations

from collections.abc import Mapping

from django.db.models import F
from django.utils import timezone

from .models import Camp, CampFeatureOverride, PushMessage

FEATURE_LABELS: Mapping[str, str] = {
    "consent": "Lagerregeln und Unterlagen",
    "profile": "Profil bearbeiten",
    "family": "Familienmitglieder verwalten",
    "partners": "Partnerfunktionen",
    "meals": "Essen buchen",
    "drinks": "Getränke buchen",
    "attendance": "Anwesenheit melden",
    "shifts": "Dienste verwalten",
    "donations": "Spenden buchen",
    "expenses": "Auslagen einreichen",
    "self_registration": "Selbstregistrierung",
    "notifications": "Optionale Benachrichtigungen",
    "kjfp": "KJFP-Export",
}

CAMP_FEATURE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Zugriff und Profile", ("self_registration", "consent", "profile", "family", "partners")),
    ("Angebote und Lageralltag", ("meals", "drinks", "attendance", "shifts", "notifications")),
    ("Finanzen", ("expenses", "donations")),
    ("Verwaltung", ("kjfp",)),
)


CAMP_SWITCH_LABELS = {
    "is_active": "Aktiv",
    "show_kiosk_invoices": "Rechnungen im Kiosk anzeigen",
    "allow_breakfast_prebooking_before_camp": "Frühstück vor Lagerbeginn freigeben",
    "allow_dinner_prebooking_before_camp": "Abendessen vor Lagerbeginn freigeben",
    **FEATURE_LABELS,
}

CAMP_PREORDER_SWITCH_KEYS = (
    "allow_breakfast_prebooking_before_camp",
    "allow_dinner_prebooking_before_camp",
)

CAMP_CONSENT_HELP = (
    "Bei Aktivierung ist der Kiosk für Personen mit fehlenden, ungeklärten, eingereichten oder "
    "zur Korrektur zurückgegebenen Pflicht-Erklärungen gesperrt, bis alle aktuellen Fassungen "
    "freigegeben sind. Der Teilnehmerstatus und bestehende Buchungen bleiben unverändert."
)
CAMP_INVOICE_HELP = "Lagerabrechnungen im Kiosk freigeben."

CAMP_SWITCH_CONFIRM_ON = {
    "is_active": "Dieses Lager wird zum aktiven Lager. Das bisher aktive Lager wird deaktiviert.",
    "show_kiosk_invoices": CAMP_INVOICE_HELP,
    "consent": CAMP_CONSENT_HELP,
    "profile": "Teilnehmende können ihr Profil im Kiosk bearbeiten.",
    "family": "Teilnehmende können Familienmitglieder im Kiosk verwalten.",
    "partners": "Teilnehmende können die Partnerfunktionen im Kiosk nutzen.",
    "self_registration": "Die Selbstregistrierung wird für dieses Lager verfügbar.",
}

CAMP_SWITCH_CONFIRM_OFF = {
    "consent": "Der Kiosk verlangt für dieses Lager keine Freigabe der Pflicht-Erklärungen mehr.",
    **{
        key: "Bereits geplante optionale Benachrichtigungen für diese Funktion werden verworfen."
        for key in ("shifts", "partners", "meals", "expenses")
    },
    "notifications": "Bereits geplante optionale Lagerbenachrichtigungen werden verworfen.",
}


def camp_switch_settings(camp: Camp) -> dict[str, dict]:
    states = {
        "is_active": camp.is_active,
        "show_kiosk_invoices": camp.show_kiosk_invoices,
        "allow_breakfast_prebooking_before_camp": camp.allow_breakfast_prebooking_before_camp,
        "allow_dinner_prebooking_before_camp": camp.allow_dinner_prebooking_before_camp,
        **feature_states(camp),
    }
    return {
        key: {
            "key": key,
            "label": label,
            "enabled": states[key],
            "help": {
                "allow_breakfast_prebooking_before_camp": (
                    "Ermöglicht berechtigten Teilnehmenden, Frühstück vor Lagerbeginn zu bestellen."
                ),
                "allow_dinner_prebooking_before_camp": (
                    "Ermöglicht berechtigten Teilnehmenden, Abendessen vor Lagerbeginn zu bestellen."
                ),
            }.get(key, ""),
            "confirmation_on": CAMP_SWITCH_CONFIRM_ON.get(key, ""),
            "confirmation_off": CAMP_SWITCH_CONFIRM_OFF.get(key, ""),
        }
        for key, label in CAMP_SWITCH_LABELS.items()
    }


def feature_enabled(camp: Camp, feature_id: str) -> bool:
    """Return the stored state for a known feature, defaulting new features on."""
    if feature_id not in FEATURE_LABELS:
        return False
    override = (
        CampFeatureOverride.objects.filter(camp_id=camp.pk, feature_id=feature_id)
        .values_list("enabled", flat=True)
        .first()
    )
    return feature_id != "consent" if override is None else bool(override)


def feature_states(camp: Camp | None) -> dict[str, bool]:
    """Return every catalog feature with its effective camp state."""
    states = {feature_id: feature_id != "consent" for feature_id in FEATURE_LABELS}
    if camp is None:
        return states
    states.update(
        CampFeatureOverride.objects.filter(camp=camp, feature_id__in=FEATURE_LABELS).values_list(
            "feature_id", "enabled"
        )
    )
    return states


def suppress_queued_feature_messages(camp: Camp, feature_ids: set[str]) -> int:
    """Terminally fail queued optional messages when an associated feature is turned off."""
    if not feature_ids:
        return 0
    changed = PushMessage.objects.filter(
        camp=camp,
        feature_id__in=feature_ids,
        status__in=[PushMessage.Status.PENDING, PushMessage.Status.PROCESSING],
    ).update(
        status=PushMessage.Status.FAILED,
        last_error_code="feature_disabled",
        processing_started_at=None,
        attempts=F("attempts") + 1,
        updated_at=timezone.now(),
    )
    return changed


def suppress_disabled_camp_features(camp: Camp, turned_off: set[str]) -> None:
    if "notifications" in turned_off:
        turned_off = {"shifts", "partners", "meals", "expenses", "notifications"}
    suppress_queued_feature_messages(camp, turned_off)
