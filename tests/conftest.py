from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.test import Client

from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, set_kiosk_access_cookie
from billing.models import Camp, CampKioskAccess
from billing.permissions import ADMIN_GROUP
from tests.factories import GroupFactory


class AuthorizedKioskClient(Client):
    """Test client that satisfies the shared camp gate before kiosk requests."""

    initial_pin_hash: str | None = None

    def _authorize_active_camp(self) -> None:
        camp = Camp.objects.filter(is_active=True).first()
        if camp is None:
            camp = Camp.objects.create(name="Kiosk-Testlager", year=2099)
        # A second camp in the same test needs its own independently salted PIN.
        defaults = {"pin_hash": self.initial_pin_hash} if self.initial_pin_hash else {}
        access, _created = CampKioskAccess.objects.get_or_create(camp=camp, defaults=defaults)
        self.initial_pin_hash = None
        if not access.pin_hash:
            access.set_pin("246810")
            access.save()
        cookie_response = HttpResponse()
        set_kiosk_access_cookie(cookie_response, access)
        self.cookies[KIOSK_ACCESS_COOKIE_NAME] = cookie_response.cookies[KIOSK_ACCESS_COOKIE_NAME].value

    def request(self, **request: Any) -> HttpResponse:
        self._authorize_active_camp()
        return super().request(**request)


@pytest.fixture(scope="session")
def _initial_kiosk_pin_hash() -> str:
    """Derive only the pre-authorized fixture's fixed credential once per process."""
    template = CampKioskAccess()
    template.set_pin("246810")
    return template.pin_hash


@pytest.fixture
def kiosk_client(_initial_kiosk_pin_hash: str) -> AuthorizedKioskClient:
    """Return a client authorized for the active camp's first kiosk gate."""
    client = AuthorizedKioskClient()
    client.initial_pin_hash = _initial_kiosk_pin_hash
    return client


@pytest.fixture
def logged_in_admin(client: Client) -> User:
    """Sign in a fresh group admin for authorization tests that never use a password."""
    user = get_user_model().objects.create_user(
        username="logged-in-admin",
        email="logged-in-admin@example.test",
        password=None,
    )
    user.groups.add(GroupFactory(name=ADMIN_GROUP))
    client.force_login(user)
    return user


@pytest.fixture(autouse=True)
def configure_test_push_origins(settings: Any) -> None:
    """Allow only deterministic test push origins unless a test overrides them."""
    settings.WEB_PUSH_ALLOWED_ORIGINS = ("https://push.example.test", "https://example.com")
