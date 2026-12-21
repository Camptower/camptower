from datetime import date

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from billing.feature_controls import FEATURE_LABELS
from tests.factories import CampFactory, UserFactory


@pytest.mark.django_db
def test_admin_camp_settings_uses_settings_layout_and_preserves_validation_errors(client):
    admin = UserFactory()
    admin.groups.add(Group.objects.get_or_create(name="Admin")[0])
    camp = CampFactory(is_active=True, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 7))
    client.force_login(admin)
    url = reverse("camp-edit", kwargs={"camp_id": camp.pk})

    rendered = client.get(url)

    assert rendered.status_code == 200
    assert b"camp-settings" in rendered.content
    assert b"Lager-Stammdaten" in rendered.content
    assert b"Nutzerfunktionen" in rendered.content
    features = client.get(reverse("camp-features", args=[camp.pk]))
    assert b"camp-feature-controls-title" in features.content
    assert b"camp-feature-controls-title" not in rendered.content
    assert b'name="feature_present_meals"' not in rendered.content
    assert features.content.count(b"data-camp-switch-toggle") == len(FEATURE_LABELS)
    assert rendered.content.count(b"data-camp-switch-toggle") == 2
    for key in FEATURE_LABELS:
        assert reverse("camp-quick-feature", args=[camp.pk, key]).encode() in features.content
    for key in ["is_active", "show_kiosk_invoices"]:
        assert reverse("camp-quick-feature", args=[camp.pk, key]).encode() in rendered.content

    response = client.post(
        url,
        {
            "name": camp.name,
            "year": "kein Jahr",
            "starts_on": camp.starts_on.isoformat(),
            "ends_on": camp.ends_on.isoformat(),
            "is_active": "",
            "meal_booking_cutoff_time": "12:00",
            "shift_ratio_per_night": str(camp.shift_ratio_per_night),
            "iban": camp.iban,
            "paypal_link": camp.paypal_link,
            "notes": camp.notes,
            "show_kiosk_invoices": "on" if camp.show_kiosk_invoices else "",
            **{f"feature_present_{key}": "1" for key in FEATURE_LABELS},
        },
    )

    assert response.status_code == 200
    assert b"Bitte eine ganze Zahl eingeben" in response.content
    assert b"camp-settings" in response.content
    camp.refresh_from_db()
    assert camp.is_active is True
