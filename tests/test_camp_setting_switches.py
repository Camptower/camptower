import pytest
from django.urls import reverse

from billing.feature_controls import feature_enabled
from billing.models import CampFeatureOverride
from tests.factories import CampFactory, SuperUserFactory

FEATURES = (
    "consent",
    "profile",
    "family",
    "partners",
    "meals",
    "drinks",
    "attendance",
    "shifts",
    "donations",
    "expenses",
    "self_registration",
    "notifications",
    "kjfp",
)


@pytest.mark.django_db
@pytest.mark.parametrize("key", [*FEATURES, "show_kiosk_invoices"])
def test_switch_is_independent_and_persists_in_both_directions(client, key):
    camp = CampFactory()
    other = CampFactory(name="Anderes Lager", is_active=False)
    client.force_login(SuperUserFactory())
    url = reverse("camp-quick-feature", args=[camp.pk, key])
    edit = reverse("camp-edit" if key == "show_kiosk_invoices" else "camp-features", args=[camp.pk])
    assert url.encode() in client.get(edit).content

    def state(camp):
        camp.refresh_from_db()
        return camp.show_kiosk_invoices if key == "show_kiosk_invoices" else feature_enabled(camp, key)

    default = state(camp)
    for desired in [not default, default]:
        response = client.post(url, {"enabled": str(int(desired)), "confirmed": "1"}, HTTP_ACCEPT="application/json")
        assert response.status_code == 200
        assert response.json() == {"enabled": desired, "changed": True}
        assert state(camp) == desired
        assert state(other) == default
        assert url.encode() in client.get(edit).content


@pytest.mark.django_db
def test_activation_requires_confirmation_and_forbids_switching_off_the_only_active_camp(client):
    first = CampFactory()
    second = CampFactory(name="Anderes Lager", is_active=False)
    client.force_login(SuperUserFactory())
    url = reverse("camp-quick-feature", args=[second.pk, "is_active"])

    assert client.post(url, {"enabled": "1"}, HTTP_ACCEPT="application/json").status_code == 409
    assert client.post(url, {"enabled": "1", "confirmed": "1"}, HTTP_ACCEPT="application/json").json() == {
        "enabled": True,
        "changed": True,
    }
    first.refresh_from_db()
    second.refresh_from_db()
    assert not first.is_active
    assert second.is_active
    assert client.post(url, {"enabled": "0", "confirmed": "1"}, HTTP_ACCEPT="application/json").status_code == 400
    second.refresh_from_db()
    assert second.is_active


@pytest.mark.django_db
def test_regel_sperre_requires_explicit_confirmation(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    url = reverse("camp-quick-feature", args=[camp.pk, "consent"])

    response = client.post(url, {"enabled": "1"}, HTTP_ACCEPT="application/json")
    assert response.status_code == 409
    assert not CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").exists()


@pytest.mark.django_db
def test_unchanged_switch_request_does_not_claim_a_write(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    url = reverse("camp-quick-feature", args=[camp.pk, "drinks"])
    response = client.post(url, {"enabled": "1"}, HTTP_ACCEPT="application/json")
    assert response.json() == {"enabled": True, "changed": False}
    assert not CampFeatureOverride.objects.filter(camp=camp, feature_id="drinks").exists()


@pytest.mark.django_db
def test_confirmed_native_post_and_unconfirmed_native_form(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    url = reverse("camp-quick-feature", args=[camp.pk, "show_kiosk_invoices"])

    assert client.post(url, {"enabled": "0"}).status_code == 302
    confirmation = client.post(url, {"enabled": "1"})
    assert confirmation.status_code == 200
    assert b'name="confirmed"' in confirmation.content
    camp.refresh_from_db()
    assert not camp.show_kiosk_invoices
    assert client.post(url, {"enabled": "1", "confirmed": "1"}).status_code == 302
    camp.refresh_from_db()
    assert camp.show_kiosk_invoices


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("key", "field", "label"),
    [
        (
            "allow_breakfast_prebooking_before_camp",
            "allow_breakfast_prebooking_before_camp",
            "Frühstück vor Lagerbeginn freigeben",
        ),
        (
            "allow_dinner_prebooking_before_camp",
            "allow_dinner_prebooking_before_camp",
            "Abendessen vor Lagerbeginn freigeben",
        ),
    ],
)
def test_camp_preorder_switch_is_independent_and_persists_without_form_submit(client, key, field, label):
    camp = CampFactory(is_active=False)
    other = CampFactory(name="Anderes Lager", is_active=True)
    client.force_login(SuperUserFactory())
    url = reverse("camp-quick-feature", args=[camp.pk, key])
    settings_url = reverse("camp-preorders", args=[camp.pk])

    content = client.get(settings_url).content
    assert url.encode() in content
    assert f'aria-label="{label}"'.encode() in content

    for enabled in (True, False):
        response = client.post(url, {"enabled": str(int(enabled))}, HTTP_ACCEPT="application/json")
        assert response.status_code == 200
        assert response.json() == {"enabled": enabled, "changed": True}
        camp.refresh_from_db()
        other.refresh_from_db()
        assert getattr(camp, field) is enabled
        assert getattr(other, field) is False
        assert url.encode() in client.get(settings_url).content
    assert client.post(settings_url, {field: "on"}).status_code == 405


@pytest.mark.django_db
def test_camp_edit_does_not_duplicate_feature_or_preorder_navigation(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    content = client.get(reverse("camp-edit", args=[camp.pk])).content.decode()
    side = content.split('class="camp-settings__side"', 1)[1].split("</aside>", 1)[0]
    assert reverse("camp-features", args=[camp.pk]) not in side
    assert reverse("camp-preorders", args=[camp.pk]) not in side
    assert content.count(reverse("camp-features", args=[camp.pk])) == 1
    assert content.count(reverse("camp-preorders", args=[camp.pk])) == 1
    assert "Teilnehmende können ihre Abrechnungen im Kiosk einsehen und herunterladen." not in content


@pytest.mark.django_db
def test_camp_features_groups_participant_and_operations_switches(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    response = client.get(reverse("camp-features", args=[camp.pk]))
    content = response.content.decode()
    assert "Zugriff und Profile" in content
    assert "Angebote und Lageralltag" in content
    assert "Finanzen" in content
    assert "Verwaltung" in content
    assert content.count('class="panel camp-settings__card"') == 4
    for key in FEATURES:
        assert reverse("camp-quick-feature", args=[camp.pk, key]) in content
