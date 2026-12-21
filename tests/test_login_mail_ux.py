import pytest
from django.apps import apps
from django.urls import reverse

from tests.factories import CampFactory


def test_public_admin_login_has_camp_tower_branding_and_no_install_prompt(client, db, django_user_model):
    django_user_model.objects.create_user(username="login-ux-admin", password="safe-test-password")
    response = client.get(reverse("login"))

    assert response.status_code == 200
    assert b'<h1 id="admin-login-title">CampTower</h1>' in response.content
    assert b"Lager-Abrechnung" not in response.content
    assert b">Installieren</button>" not in response.content


def test_profile_installation_remains_available_to_authenticated_user(client, django_user_model):
    user = django_user_model.objects.create_user(username="ux-admin", password="safe-test-password")
    client.force_login(user)

    response = client.get(reverse("own-profile"))

    assert response.status_code == 200
    assert b"data-contextual-profile-install" in response.content
    assert b">Installieren</button>" in response.content


@pytest.mark.django_db
def test_shared_camp_pin_prompt_uses_existing_keypad_without_install_button(client):
    camp = CampFactory(is_active=True)
    access = apps.get_model("billing", "CampKioskAccess").objects.create(camp=camp)
    access.set_pin("246810")
    access.save()

    response = client.get(reverse("kiosk-access"))

    assert response.status_code == 200
    assert b"data-kiosk-pin-pad" in response.content
    assert b"data-kiosk-pin-form" in response.content
    assert b'aria-label="PIN-Ziffernfeld"' in response.content
    assert b">Installieren</button>" not in response.content
