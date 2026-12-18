import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from billing.models import PushSubscription, UserProfile
from tests.factories import CampFactory, UserFactory

pytestmark = pytest.mark.django_db

PROFILE = "/account/profile/"


def test_anonymous_cannot_open_or_post(client):
    assert client.get(PROFILE).status_code == 302
    assert client.post(PROFILE, {"first_name": "Test"}).status_code == 302


@pytest.mark.parametrize("admin", [False, True])
def test_header_links_to_own_profile_and_only_own_fields_can_change(client, admin):
    users = get_user_model().objects
    own = users.create(username="sample", email="sample@example.invalid", is_staff=admin, is_superuser=admin)
    other = users.create(username="other", first_name="Other")
    client.force_login(own)
    page = client.get(PROFILE)
    assert page.status_code == 200
    assert b'href="/account/profile/"' in page.content
    assert b"sample@example.invalid" in page.content
    assert b'name="email"' not in page.content
    response = client.post(
        PROFILE,
        {
            "first_name": "Demo",
            "last_name": "Konto",
            "phone": "01234 567",
            "user_id": other.pk,
            "email": "changed@example.invalid",
            "username": "changed",
            "is_superuser": not admin,
            "is_active": False,
        },
    )
    assert response.status_code == 302
    own.refresh_from_db()
    other.refresh_from_db()
    assert (own.first_name, own.last_name, own.profile.phone) == ("Demo", "Konto", "01234 567")
    assert (own.email, own.username, own.is_superuser, own.is_active) == (
        "sample@example.invalid",
        "sample",
        admin,
        True,
    )
    assert other.first_name == "Other"
    assert not UserProfile.objects.filter(user=other).exists()


def test_invalid_profile_data_is_not_saved(client):
    user = get_user_model().objects.create(username="demo", first_name="Before")
    client.force_login(user)
    response = client.post(PROFILE, {"first_name": "Changed", "phone": "1" * 81})
    assert response.status_code == 200
    assert response.context["form"].has_error("phone", "max_length")
    user.refresh_from_db()
    assert user.first_name == "Before"
    assert not UserProfile.objects.filter(user=user).exists()


@pytest.mark.parametrize("enabled", [False, True])
def test_embedded_notifications_obey_the_feature_flag_and_use_only_own_devices(client, settings, enabled):
    settings.WEB_PUSH_ENABLED = enabled
    settings.WEB_PUSH_VAPID_PUBLIC_KEY = "synthetic-public-key"
    users = get_user_model().objects
    own = users.create(username="sample")
    other = users.create(username="other")
    for user in (own, other):
        PushSubscription.objects.create(
            user=user,
            endpoint=f"https://push.example.test/{user.username}",
            p256dh="key",
            auth="secret",
            device_name=f"Device {user.username}",
            categories=["security"],
        )

    client.force_login(own)
    section = client.get(PROFILE)
    assert (b"data-notification-settings" in section.content) is enabled
    assert (b"Device sample" in section.content) is enabled
    assert b"Device other" not in section.content
    assert b"https://push.example.test" not in section.content


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("", "/camps/"),
        ("/users/", "/users/"),
        ("/camps/37/", "/camps/37/"),
        ("/settings/email/", "/settings/email/"),
        ("/account/profile/", "/camps/"),
        ("/missing/", "/camps/"),
        ("/logout/", "/camps/"),
        ("https://attacker.example.test/", "/camps/"),
        ("//attacker.example.test/", "/camps/"),
        ("/\\attacker.example.test/", "/camps/"),
        ("/users/?next=//attacker.example.test/", "/camps/"),
    ],
)
def test_profile_close_uses_only_allowed_local_views(client, target, expected):
    user = get_user_model().objects.create(username="sample")
    client.force_login(user)

    page = client.get(PROFILE, {"next": target})

    assert page.status_code == 200
    assert f'href="{expected}">Schließen</a>'.encode() in page.content


def test_profile_close_target_survives_invalid_and_successful_saves(client):
    user = get_user_model().objects.create(username="sample", first_name="Before")
    client.force_login(user)
    path = f"{PROFILE}?next=%2Fusers%2F"

    invalid = client.post(path, {"first_name": "Invalid", "phone": "1" * 81})
    assert invalid.status_code == 200
    assert invalid.context["form"].has_error("phone", "max_length")
    assert b'href="/users/">Schlie\xc3\x9fen</a>' in invalid.content

    saved = client.post(path, {"first_name": "Changed"}, follow=True)
    assert saved.status_code == 200
    assert saved.redirect_chain == [(path, 302)]
    assert b'href="/users/">Schlie\xc3\x9fen</a>' in saved.content
    user.refresh_from_db()
    assert user.first_name == "Changed"


def test_direct_profile_keeps_only_an_explicit_camp_context_for_authorized_users(client):
    CampFactory(is_active=True)
    selected_camp = CampFactory(name="Zweites Testlager", is_active=True)
    target = reverse("camp-detail", kwargs={"camp_id": selected_camp.pk})
    selected_navigation = reverse("camp-downloads", kwargs={"camp_id": selected_camp.pk})
    admin = UserFactory(is_superuser=True)
    client.force_login(admin)

    page = client.get(PROFILE, {"next": target})
    assert f'href="{selected_navigation}"'.encode() in page.content
    assert b'aria-label="Lagerbereich"' not in client.get(PROFILE).content

    client.force_login(UserFactory())
    page = client.get(PROFILE, {"next": target})
    assert b'aria-label="Lagerbereich"' not in page.content
    assert f'href="{selected_navigation}"'.encode() not in page.content
