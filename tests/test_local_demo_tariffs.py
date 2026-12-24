from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import connection

from billing.management.commands.seed_local_test_db import SEED_KEY
from billing.models import Camp, Charge, CustomTariffGroup, LocalSeedOwnership, Participant
from billing.services import (
    assign_custom_tariff_group,
    calculate_participant_settlement,
    set_custom_tariff_group_active,
    set_tariff_mode,
)
from tests.factories import ChargeFactory, ParticipantFactory

pytestmark = [pytest.mark.django_db, pytest.mark.skipif(connection.vendor != "sqlite", reason="Local SQLite demo only")]


@pytest.fixture(autouse=True)
def local_demo(settings):
    settings.DEBUG = settings.LOCAL_TEST_INSTANCE = True
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def seed(day="2026-12-31"):
    call_command("seed_local_test_db", "--realistic-demo", "--active-on", day, verbosity=0)
    return Camp.objects.get(is_active=True)


def test_fresh_demo_has_two_active_factors_an_inactive_assignment_and_personal_fallback():
    camp = seed()
    assert camp.tariff_mode == Camp.TariffMode.GROUP
    assert list(Camp.objects.exclude(pk=camp.pk).values_list("tariff_mode", flat=True)) == ["personal", "personal"]
    assert not CustomTariffGroup.objects.exclude(camp=camp).exists()
    assert camp.custom_tariff_groups.count() == 3
    for first_name, group_name, factor, subsidy in (
        ("Amira", "Sommerförderung", "0.75", "6.00"),
        ("Bela", "Grundförderung", "0.50", "4.00"),
        ("Clara", "Frühbucher", "0.25", "2.00"),
        ("David", "", "", "3.20"),
    ):
        person = camp.participants.get(first_name=first_name)
        assert person.is_youth_group and person.status == Participant.Status.ACTIVE
        assert (person.hilfssatz, person.berufssatz) == (Decimal("0.5"), Decimal("0.8"))
        if group_name:
            assert person.tariff_group.name == group_name
            assert person.tariff_group.is_active == (first_name != "Clara")
            assert person.tariff_group.subsidy_rate == Decimal(factor)
            assert person.tariff_group_changed_at and person.tariff_group_changed_by.is_superuser
        else:
            assert person.tariff_group is None
        course = person.charges.get(description="Kletterkurs")
        assert course.unit_price == Decimal("20") and course.foerdersatz == Decimal("0.4")
        assert person.charges.get(description="Material für den Workshop").foerdersatz == 0
        assert calculate_participant_settlement(person).total_subsidy == Decimal(subsidy)
        assert LocalSeedOwnership.objects.filter(
            seed_key=SEED_KEY, model_label=Charge._meta.label_lower, object_id=str(course.pk)
        ).exists()


def test_repeated_seed_preserves_manual_changes_across_calendar_years():
    camp = seed()
    admin = camp.custom_tariff_groups.get(name="Sommerförderung").created_by
    person = camp.participants.get(first_name="Amira")
    course = person.charges.get(description="Kletterkurs")

    set_custom_tariff_group_active(camp=camp, tariff_group_id=person.tariff_group_id, is_active=False, changed_by=admin)
    person = assign_custom_tariff_group(camp=camp, participant_id=person.pk, tariff_group_id=None, changed_by=admin)
    changed_at = person.tariff_group_changed_at
    set_tariff_mode(camp=camp, mode="personal", changed_by=admin)
    person.hilfssatz = Decimal("0.17")
    person.berufssatz = Decimal("0.93")
    person.save()
    course.description = "Bearbeiteter Kurs"
    course.unit_price = Decimal("7.50")
    course.foerdersatz = Decimal("0.15")
    course.occurred_on = date(2026, 12, 24)
    course.save()
    count = Charge.objects.count()
    groups = list(camp.custom_tariff_groups.values_list("pk", "is_active"))
    assert seed("2027-01-01").tariff_mode == "personal"
    assert list(camp.custom_tariff_groups.values_list("pk", "is_active")) == groups
    person.refresh_from_db()
    assert person.tariff_group is None and person.tariff_group_changed_at == changed_at
    assert (person.hilfssatz, person.berufssatz) == (Decimal("0.17"), Decimal("0.93"))
    assert Charge.objects.count() == count
    course.refresh_from_db()
    assert (course.description, course.unit_price, course.foerdersatz, course.occurred_on) == (
        "Bearbeiteter Kurs",
        Decimal("7.50"),
        Decimal("0.15"),
        date(2026, 12, 24),
    )


def test_upgrade_leaves_manual_and_foreign_records_alone(settings):
    settings.LOCAL_TEST_INSTANCE = False
    camp = seed()
    assert camp.tariff_mode == "personal"
    assert not CustomTariffGroup.objects.exists()
    assert not Charge.objects.filter(description="Kletterkurs").exists()
    custom = CustomTariffGroup.objects.create(camp=camp, name="SOMMERFÖRDERUNG", subsidy_rate=Decimal("0.11"))
    foreign = ParticipantFactory(camp=camp, is_youth_group=True, tariff_group=custom)
    amira = camp.participants.get(first_name="Amira")
    amira.hilfssatz = Decimal("0.35")
    amira.save()
    charge = ChargeFactory(participant=amira, description="Kletterkurs", unit_price=Decimal("12.34"))
    settings.LOCAL_TEST_INSTANCE = True
    assert seed().tariff_mode == "personal"
    assert camp.custom_tariff_groups.filter(name="Grundförderung").exists()
    custom.refresh_from_db()
    assert custom.subsidy_rate == Decimal("0.11")
    assert list(custom.participants.all()) == [foreign]
    amira.refresh_from_db()
    assert amira.tariff_group is None and amira.hilfssatz == Decimal("0.35")
    assert amira.charges.get(description="Kletterkurs").pk == charge.pk
    charge.refresh_from_db()
    assert charge.unit_price == Decimal("12.34") and charge.foerdersatz == 0
    assert not LocalSeedOwnership.objects.filter(
        model_label=CustomTariffGroup._meta.label_lower, object_id=str(custom.pk)
    ).exists()


def test_plain_seed_creates_no_tariff_examples():
    call_command("seed_local_test_db", verbosity=0)
    assert not Camp.objects.exclude(tariff_mode="personal").exists()
    assert not CustomTariffGroup.objects.exists()
    assert not Charge.objects.filter(description="Kletterkurs").exists()
