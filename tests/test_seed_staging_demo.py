"""Run PostgreSQL cases with a disposable database name such as camptower_staging."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command, get_commands
from django.db import IntegrityError, connection, connections
from django.utils import timezone
from psycopg import sql

from billing.models import (
    AttendanceDay,
    Camp,
    CampConsentDefinitionVersion,
    CampKioskAccess,
    Charge,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    ConsentPublicationNoticeJob,
    ConsentSubmission,
    EmailDelivery,
    KjfpRole,
    LocalSeedOwnership,
    MealSignup,
    Participant,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    Payment,
    PriceRule,
    PushMessage,
    PushSubscription,
)
from billing.permissions import EDITOR_GROUP, HUEBERS_GROUP
from tests.factories import CampFactory, SuperUserFactory

pytestmark = pytest.mark.django_db
postgresql = pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL staging binding")


@pytest.fixture
def binding(settings, monkeypatch, tmp_path):
    assert "seed_staging_demo" in get_commands()
    settings.DEBUG = False
    monkeypatch.delenv("CAMPTOWER_LOCAL_TEST_INSTANCE", raising=False)
    monkeypatch.delenv("UPDATE_ENVIRONMENT", raising=False)
    settings.MEDIA_ROOT = tmp_path
    database = connection.settings_dict["NAME"] if connection.vendor == "postgresql" else "test_camptower_staging"
    monkeypatch.setenv("CAMPTOWER_ENVIRONMENT", "staging")
    monkeypatch.setenv("CAMPTOWER_STAGING_DATABASE", database)
    monkeypatch.setenv("CAMPTOWER_ALLOW_STAGING_SEED", "once")
    if connection.vendor != "postgresql":
        yield database
        return

    # Only the disposable Django test database may receive the server-side label.
    assert database.startswith("test_") and "staging" in database
    identifier = sql.Identifier(database)
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL("ALTER DATABASE {} SET camptower.environment = 'staging'").format(identifier))
    try:
        yield database
    finally:
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("ALTER DATABASE {} RESET camptower.environment").format(identifier))


@pytest.fixture
def staging(binding):
    SuperUserFactory(username="existing-owner", email="")
    return binding


def seed(database):
    call_command("seed_staging_demo", "--confirm", database)


def assert_refused(*args):
    with pytest.raises(CommandError):
        call_command("seed_staging_demo", *args)
    assert not Camp.objects.exists()
    assert User.objects.values_list("username", flat=True).get() == "existing-owner"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("CAMPTOWER_LOCAL_TEST_INSTANCE", "1"),
        ("UPDATE_ENVIRONMENT", "prod"),
        ("CAMPTOWER_ENVIRONMENT", None),
        ("CAMPTOWER_ENVIRONMENT", "production"),
        ("CAMPTOWER_ALLOW_STAGING_SEED", None),
        ("CAMPTOWER_ALLOW_STAGING_SEED", "1"),
        ("CAMPTOWER_STAGING_DATABASE", None),
        ("CAMPTOWER_STAGING_DATABASE", "other_staging"),
    ],
)
def test_requires_all_environment_guards(staging, monkeypatch, variable, value):
    if value is None:
        monkeypatch.delenv(variable)
    else:
        monkeypatch.setenv(variable, value)
    assert_refused("--confirm", staging)


def test_refuses_debug(staging, settings):
    settings.DEBUG = True
    assert_refused("--confirm", staging)


def test_requires_exact_confirmation(staging):
    assert_refused()
    assert_refused("--confirm", "other_staging")


@pytest.mark.skipif(connection.vendor == "postgresql", reason="Requires a non-PostgreSQL backend")
def test_refuses_local_backend_even_with_staging_name(staging, monkeypatch):
    monkeypatch.setitem(connection.settings_dict, "NAME", staging)
    assert_refused("--confirm", staging)


@postgresql
@pytest.mark.parametrize("configured_name", ["notstaging", "production", "prod_staging", "production_staging"])
def test_name_must_unambiguously_designate_staging(staging, monkeypatch, configured_name, django_assert_num_queries):
    monkeypatch.setitem(connection.settings_dict, "NAME", configured_name)
    monkeypatch.setenv("CAMPTOWER_STAGING_DATABASE", configured_name)
    with django_assert_num_queries(0), pytest.raises(CommandError):
        seed(configured_name)


@postgresql
def test_checks_connected_database_even_if_configuration_and_confirmation_agree(staging, monkeypatch):
    monkeypatch.setitem(connection.settings_dict, "NAME", "other_staging")
    monkeypatch.setenv("CAMPTOWER_STAGING_DATABASE", "other_staging")
    assert_refused("--confirm", "other_staging")


@postgresql
def test_refuses_unmarked_or_production_database_with_identical_name(staging):
    identifier = sql.Identifier(staging)
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL("ALTER DATABASE {} RESET camptower.environment").format(identifier))
        assert_refused("--confirm", staging)
        cursor.execute(sql.SQL("ALTER DATABASE {} SET camptower.environment = 'production'").format(identifier))
        assert_refused("--confirm", staging)


@postgresql
@pytest.mark.django_db(transaction=True)
def test_parallel_first_runs_create_only_one_dataset(staging):
    start = Barrier(2, timeout=10)

    def invoke():
        try:
            start.wait()
            seed(staging)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(invoke) for _ in range(2)]
        for future in calls:
            future.result(timeout=30)
    assert Camp.objects.count() == 3
    assert User.objects.count() == 3
    assert Participant.objects.count() == 48


@postgresql
def test_does_not_close_first_admin_setup(binding):
    with pytest.raises(CommandError):
        seed(binding)
    assert not User.objects.exists()
    assert not Camp.objects.exists()
    SuperUserFactory(is_active=False)
    with pytest.raises(CommandError):
        seed(binding)
    assert User.objects.count() == 1
    assert not Camp.objects.exists()


@postgresql
def test_existing_active_camp_is_never_deactivated(staging):
    existing = CampFactory()
    with pytest.raises(CommandError):
        seed(staging)
    assert Camp.objects.get(is_active=True) == existing
    assert Camp.objects.count() == 1
    assert not Participant.objects.exists()
    assert User.objects.values_list("username", flat=True).get() == "existing-owner"


@postgresql
def test_late_write_failure_rolls_back_seed(staging):
    def fail_payment(execute, sql, params, many, context):
        if sql.startswith(f'INSERT INTO "{Payment._meta.db_table}"'):
            raise IntegrityError("simulated payment collision")
        return execute(sql, params, many, context)

    with connection.execute_wrapper(fail_payment), pytest.raises((CommandError, IntegrityError)):
        seed(staging)
    assert not Camp.objects.exists()
    assert not Participant.objects.exists()
    assert User.objects.values_list("username", flat=True).get() == "existing-owner"
    seed(staging)
    assert Payment.objects.exists()


@postgresql
def test_existing_demo_username_is_not_adopted(binding):
    owner = SuperUserFactory(username="staging-huebers")
    before = User.objects.values().get(pk=owner.pk)
    with pytest.raises(CommandError):
        seed(binding)
    assert User.objects.values().get() == before
    assert not Camp.objects.exists()
    assert not LocalSeedOwnership.objects.exists()


@postgresql
def test_disabled_roles_owner_and_manual_edits_survive_repeat(staging):
    owner = User.objects.get(username="existing-owner")
    before = User.objects.values().get(pk=owner.pk)
    seed(staging)
    assert User.objects.values().get(pk=owner.pk) == before
    assert User.objects.count() == 3
    for username, group in (("staging-editor", EDITOR_GROUP), ("staging-huebers", HUEBERS_GROUP)):
        account = User.objects.get(username=username)
        assert not account.is_active and not account.is_superuser and not account.is_staff
        assert not account.has_usable_password()
        assert list(account.groups.values_list("name", flat=True)) == [group]

    person = Participant.objects.first()
    Participant.objects.filter(pk=person.pk).update(first_name="Manuell")
    Camp.objects.filter(is_active=True).update(name="Manuelles Lager")
    models = (User, Camp, Participant, Payment, Charge, MealSignup, LocalSeedOwnership)
    snapshots = {model: list(model.objects.order_by("pk").values()) for model in models}
    seed(staging)
    for model in models:
        assert list(model.objects.order_by("pk").values()) == snapshots[model]

    User.objects.get(username="staging-editor").delete()
    with pytest.raises(CommandError):
        seed(staging)
    assert not User.objects.filter(username="staging-editor").exists()


@postgresql
def test_realistic_camp_phases_finances_and_roles(staging):
    seed(staging)
    today = timezone.localdate()
    active = Camp.objects.get(is_active=True)
    assert active.starts_on <= today <= active.ends_on
    assert Camp.objects.count() == 3
    assert Camp.objects.get(starts_on__gt=today).participants.exists()
    assert Camp.objects.get(ends_on__lt=today).participants.exists()
    assert active.participants.values("first_name", "last_name").distinct().count() >= 40
    assert set(active.participants.values_list("kjfp_role", flat=True)) >= set(KjfpRole.values)
    assert active.participants.filter(is_child=True).exists()
    assert AttendanceDay.objects.filter(participant__camp=active).exists()
    present = active.participants.filter(status=Participant.Status.ACTIVE).first()
    assert present.effective_attendance_nights == 1
    assert MealSignup.objects.filter(participant__camp=active).exists()
    assert PriceRule.objects.filter(camp=active).exists()
    assert PriceRule.objects.filter(camp=active, kind=PriceRule.Kind.DRINK, is_archived=False).exists()
    assert Charge.objects.filter(
        participant__camp=active, kind=Charge.Kind.DRINK, kiosk_booked_by__camp=active
    ).exists()
    assert (
        Camp.objects.get(ends_on__lt=today)
        .participants.filter(status=Participant.Status.SETTLED, archived_at__isnull=False)
        .exists()
    )
    assert Charge.objects.filter(participant__camp=active, unit_price__gt=0).exists()
    assert Payment.objects.filter(participant__camp=active, amount__gt=0).exists()


@postgresql
def test_no_credentials_delivery_or_consent_files(staging, mailoutbox, tmp_path, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        seed(staging)

    assert CampKioskAccess.objects.get(camp__is_active=True).pin_hash == ""
    assert not CampKioskAccess.objects.exclude(pin_hash="").exists()
    assert not ParticipantPin.objects.exclude(pin_hash="").exists()
    assert not ParticipantFamilyMemberPin.objects.exclude(pin_hash="").exists()
    assert ParticipantFamilyMember.objects.filter(role=ParticipantFamilyMember.Role.CHILD).exists()
    assert ConsentProfile.objects.exists()
    assert ConsentGuardianContact.objects.filter(status=ConsentGuardianContact.Status.PENDING).exists()
    assert (
        CampConsentDefinitionVersion.objects.filter(
            kind=CampConsentDefinitionVersion.Kind.DECLARATION, status=CampConsentDefinitionVersion.Status.DRAFT
        )
        .exclude(text="")
        .exists()
    )
    assert not CampConsentDefinitionVersion.objects.filter(pdf_data__isnull=False).exists()
    for model in (ConsentGuardianContact, Participant, ParticipantFamilyMember, User):
        assert not model.objects.exclude(email="").exclude(email__endswith=".invalid").exists()
    for model in (Participant, ParticipantFamilyMember):
        assert not model.objects.exclude(phone="").exists()
    for model in (
        ConsentGuardianInvite,
        ConsentPublicationNoticeJob,
        ConsentSubmission,
        EmailDelivery,
        PushMessage,
        PushSubscription,
    ):
        assert not model.objects.exists()
    assert not mailoutbox
    assert not list(tmp_path.rglob("*"))
