"""Contracts for role-only actors, credentialed accounts and kiosk gates."""

import pytest
from django.contrib.auth import get_user
from django.contrib.auth.hashers import get_hasher
from django.test import RequestFactory

from tests import factories


@pytest.mark.django_db
@pytest.mark.parametrize("superuser", [False, True])
def test_actor_inserts_a_distinct_account_without_a_login_secret(client, django_assert_num_queries, superuser):
    factory = factories.SuperUserActorFactory if superuser else factories.ActorFactory
    with django_assert_num_queries(1):
        actor = factory()
    actor.refresh_from_db()
    assert actor.is_active
    assert actor.is_staff is superuser
    assert actor.is_superuser is superuser
    assert not actor.has_usable_password()
    other = factory()
    assert actor.password != other.password
    assert actor.get_session_auth_hash() != other.get_session_auth_hash()

    client.force_login(actor)
    request = RequestFactory().get("/")
    request.session = client.session
    assert get_user(request) == actor


@pytest.mark.django_db
def test_credential_factories_still_hash_default_and_explicit_passwords():
    actor = factories.ActorFactory()
    user = factories.UserFactory()
    admin = factories.SuperUserFactory(password="synthetic-other")
    assert len({actor.username, user.username, admin.username}) == 3
    for account, password in ((user, "test"), (admin, "synthetic-other")):
        account.refresh_from_db()
        assert account.password.startswith(f"{get_hasher().algorithm}$")
        assert account.check_password(password)
        assert not account.check_password("synthetic-wrong")


def test_explicit_actor_credentials_are_hashed_even_when_not_persisted():
    actor = factories.ActorFactory.build(password="synthetic-explicit")
    assert actor.has_usable_password()
    assert actor.password.startswith(f"{get_hasher().algorithm}$")
    assert actor.check_password("synthetic-explicit")


@pytest.mark.django_db
def test_authorized_kiosk_client_prepares_only_the_first_new_gate_in_one_write(kiosk_client):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from django.urls import reverse

    from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, kiosk_access_from_request
    from billing.models import CampKioskAccess

    first = factories.CampFactory(is_active=True)
    with CaptureQueriesContext(connection) as queries:
        response = kiosk_client.get(reverse("kiosk-login"))
    assert response.status_code == 200
    writes = [
        query["sql"].split()[0]
        for query in queries
        if connection.ops.quote_name(CampKioskAccess._meta.db_table) in query["sql"]
        and query["sql"].startswith(("INSERT", "UPDATE"))
    ]
    assert writes == ["INSERT"]
    gate = CampKioskAccess.objects.get(camp=first)
    initial_hash = gate.pin_hash
    assert gate.check_pin("246810")
    assert not gate.check_pin("000000")
    initial_request = RequestFactory().get("/")
    initial_request.COOKIES[KIOSK_ACCESS_COOKIE_NAME] = kiosk_client.cookies[KIOSK_ACCESS_COOKIE_NAME].value
    assert kiosk_access_from_request(initial_request) == gate

    gate.set_pin("864209")
    gate.save()
    assert kiosk_access_from_request(initial_request) is None
    kiosk_client.get(reverse("kiosk-login"))
    gate.refresh_from_db()
    assert gate.check_pin("864209")
    assert not gate.check_pin("246810")

    second = factories.CampFactory(is_active=True, name="Second gate")
    kiosk_client.get(reverse("kiosk-login"))
    other = CampKioskAccess.objects.get(camp=second)
    assert other.generation != gate.generation
    assert other.pin_hash != initial_hash
    assert other.check_pin("246810")
