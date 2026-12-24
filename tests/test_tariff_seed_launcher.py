"""Verify local tariff eligibility across real launcher runs and calendar changes."""

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from billing.models import Camp, Participant


@pytest.mark.django_db
def test_local_launcher_preserves_edited_youth_membership(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.DEBUG = settings.LOCAL_TEST_INSTANCE = True
    options = ("--consent-demo", "--visual-demo", "--realistic-demo", "--active-on")
    if connection.vendor != "sqlite":
        with pytest.raises(CommandError, match="SQLite"):
            call_command("seed_local_test_db", *options, "2026-12-31", verbosity=0)
        assert not Camp.objects.exists()
        return
    call_command("seed_local_test_db", *options, "2026-12-31", verbosity=0)
    camp = Camp.objects.get(is_active=True)
    member = camp.participants.get(first_name="Amira")
    assert member.is_youth_group
    Participant.objects.filter(pk=member.pk).update(is_youth_group=False)
    call_command("seed_local_test_db", *options, "2027-01-01", verbosity=0)
    member.refresh_from_db()
    assert member.camp_id == camp.pk
    assert not member.is_youth_group
    assert member.applied_tariff_group is None
