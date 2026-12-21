from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from io import BytesIO
from threading import Barrier, Lock

import pytest
from django.apps import apps
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.db import OperationalError, close_old_connections
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from billing.feature_controls import feature_enabled
from billing.management.commands import seed_local_test_db as seed_module
from billing.management.commands.seed_local_test_db import Command
from billing.models import (
    AttendanceDay,
    Camp,
    CampAnnouncement,
    CampConsentDefinitionVersion,
    CampKioskAccess,
    Charge,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    ConsentPublicationNoticeJob,
    ConsentSubmission,
    EmailDelivery,
    Expense,
    ExpenseAllocation,
    FirstAdminBootstrapLock,
    LocalSeedOwnership,
    MealBookingOverride,
    MealOrder,
    MealPlanEntry,
    MealSignup,
    Participant,
    ParticipantBookingLink,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    PasskeyCredential,
    Payment,
    PriceRule,
    PushSubscription,
    Settlement,
    SettlementRun,
    Shift,
)

User = get_user_model()


def seed() -> None:
    call_command("seed_local_test_db", verbosity=0)


def test_seed_retries_slow_sqlite_locks_with_bounded_budget(monkeypatch):
    attempts = 0
    sleeps = []

    def lock_then_succeed(_command):
        nonlocal attempts
        attempts += 1
        if attempts <= 7:
            raise OperationalError("database is locked")

    monkeypatch.setattr(Command, "_seed_once", lock_then_succeed)
    monkeypatch.setattr(seed_module, "sleep", sleeps.append)

    Command().handle()

    assert attempts == 8
    assert sleeps == list(seed_module.SEED_LOCK_RETRY_DELAYS[:7])
    assert sum(seed_module.SEED_LOCK_RETRY_DELAYS) >= 14


@pytest.mark.django_db
def test_seed_creates_representative_personas_and_relationships():
    seed()

    active_camp = Camp.objects.get(name="Local Testlager Active", year=2026)
    pre_camp = Camp.objects.get(name="Local Testlager Pre-Camp", year=2027)
    archived_camp = Camp.objects.get(name="Local Testlager Archived", year=2025)

    assert active_camp.is_active is True
    assert pre_camp.is_active is False
    assert archived_camp.is_active is False
    assert set(Participant.objects.filter(camp=active_camp).values_list("first_name", flat=True)) >= {
        "AdultComplete",
        "ChildPartial",
        "InfantNoDob",
        "MissingDob",
    }
    assert Participant.objects.filter(camp=archived_camp, first_name="ArchivedSettled").exists()

    adult = Participant.objects.get(camp=active_camp, first_name="AdultComplete")
    child = Participant.objects.get(camp=active_camp, first_name="ChildPartial")
    infant = Participant.objects.get(camp=active_camp, first_name="InfantNoDob")
    missing_dob = Participant.objects.get(camp=active_camp, first_name="MissingDob")

    assert adult.birth_date == date(1990, 1, 2)
    assert child.is_child is True
    assert infant.birth_date == date(2024, 6, 1)
    assert missing_dob.birth_date is None
    assert adult.email == "adultcomplete@example.test"
    assert adult.phone
    assert missing_dob.email == ""
    assert missing_dob.phone == ""

    family = ParticipantFamilyMember.objects.get(guardian=adult, first_name="FamilyChild")
    companion = ParticipantFamilyMember.objects.get(guardian=adult, first_name="FamilyCompanion")
    assert family.role == ParticipantFamilyMember.Role.CHILD
    assert companion.role == ParticipantFamilyMember.Role.COMPANION
    assert companion.is_active is True
    assert ParticipantFamilyMember.objects.get(guardian=adult, first_name="InactiveFamily").is_active is False

    assert ParticipantBookingLink.objects.filter(status="accepted").exists()
    assert AttendanceDay.objects.filter(participant=adult, family_member__isnull=True).count() >= 4
    assert AttendanceDay.objects.filter(participant=adult, family_member=family).exists()


@pytest.mark.django_db
def test_seed_credentials_are_deterministic_but_hashed_and_cover_pin_states():
    seed()

    admin = authenticate(username="local-admin", password="LocalAdmin-417-Only!")
    editor = authenticate(username="local-editor", password="LocalEditor-417-Only!")
    assert admin is not None and admin.is_superuser is True
    assert editor is not None and editor.is_staff is False
    assert authenticate(username="local-inactive", password="LocalInactive-417-Only!") is None

    access = CampKioskAccess.objects.get(camp__name="Local Testlager Active")
    assert access.pin_hash != "864208"
    assert access.check_pin("864208") is True

    adult_pin = ParticipantPin.objects.get(participant__first_name="AdultComplete")
    unset_pin = ParticipantPin.objects.get(participant__first_name="MissingDob")
    locked_pin = ParticipantPin.objects.get(participant__first_name="ChildPartial")
    assert adult_pin.pin_hash != "2468"
    assert adult_pin.check_pin("2468") is True
    assert unset_pin.must_set_pin is True
    assert unset_pin.pin_hash == ""
    assert locked_pin.is_locked is True

    companion_pin = ParticipantFamilyMemberPin.objects.get(family_member__first_name="FamilyCompanion")
    assert companion_pin.pin_hash != "9753"
    assert companion_pin.check_pin("9753") is True
    assert check_password("LocalAdmin-417-Only!", admin.password)


@pytest.mark.django_db
def test_seed_is_idempotent_and_preserves_unrelated_records():
    seed()
    unrelated_camp = Camp.objects.create(name="Unrelated Local Camp", year=2098, is_active=False)
    unrelated_participant = Participant.objects.create(
        camp=unrelated_camp,
        first_name="Unrelated",
        last_name="Record",
    )

    model_counts = {
        model: model.objects.count()
        for model in (
            Camp,
            Participant,
            ParticipantFamilyMember,
            AttendanceDay,
            PriceRule,
            Charge,
            Payment,
            Expense,
            ExpenseAllocation,
            MealSignup,
            MealOrder,
            LocalSeedOwnership,
            MealBookingOverride,
            MealPlanEntry,
            SettlementRun,
            Settlement,
        )
    }
    seed()

    assert {model: model.objects.count() for model in model_counts} == model_counts
    assert Participant.objects.filter(pk=unrelated_participant.pk).exists()
    assert Camp.objects.filter(pk=unrelated_camp.pk, name="Unrelated Local Camp").exists()


@pytest.mark.django_db
def test_seed_contains_issue_417_attendance_profile_and_export_prerequisites():
    seed()

    camp = Camp.objects.get(name="Local Testlager Active")
    adult = Participant.objects.get(camp=camp, first_name="AdultComplete")
    infant = Participant.objects.get(camp=camp, first_name="InfantNoDob")
    infant_attendance_dates = set(
        AttendanceDay.objects.filter(participant=infant, family_member__isnull=True).values_list("date", flat=True)
    )
    assert camp.starts_on - date.resolution * 4 in infant_attendance_dates
    assert camp.ends_on + date.resolution * 3 in infant_attendance_dates
    assert adult.arrival_date < camp.ends_on
    assert adult.departure_date > adult.arrival_date
    assert PriceRule.objects.filter(camp=camp).exists()
    assert Charge.objects.filter(participant=adult).exists()
    assert MealSignup.objects.filter(participant=adult).exists()
    assert MealSignup.objects.filter(variant=MealSignup.Variant.VEGAN_CHILD).exists()
    assert Settlement.objects.filter(participant=adult).exists()


@pytest.mark.django_db
def test_seed_financial_matrix_has_supported_states_without_refund_invention():
    seed()

    camp = Camp.objects.get(name="Local Testlager Active")
    adult = Participant.objects.get(camp=camp, first_name="AdultComplete")
    assert set(Charge.objects.filter(participant=adult).values_list("kind", flat=True)) >= {
        Charge.Kind.CAMP_FLAT,
        Charge.Kind.FOOD,
        Charge.Kind.DRINK,
        Charge.Kind.DONATION,
    }
    assert Charge.objects.filter(participant=adult, deleted_at__isnull=False).exists()
    assert Charge.objects.filter(participant=adult, deleted_at__isnull=True).exists()
    assert Payment.objects.filter(participant=adult, amount=Decimal("0.00")).exists()
    assert Payment.objects.filter(participant=adult, amount=Decimal("25.00")).exists()
    assert Payment.objects.filter(participant=adult, amount=Decimal("200.00")).exists()
    assert Expense.objects.filter(camp=camp, cost_center=Expense.CostCenter.FOOD_BREAKFAST).exists()
    assert ExpenseAllocation.objects.filter(expense__camp=camp).exists()
    assert SettlementRun.objects.filter(camp=camp).count() >= 2


@pytest.mark.django_db
def test_seed_does_not_create_outbound_or_authentication_side_effects():
    seed()

    assert EmailDelivery.objects.count() == 0
    assert PushSubscription.objects.count() == 0
    assert PasskeyCredential.objects.count() == 0
    assert not CampConsentDefinitionVersion.objects.exists()


@pytest.mark.django_db
def test_seed_refuses_foreign_active_camp_without_partial_changes():
    foreign_camp = Camp.objects.create(name="Foreign Active Camp", year=2099)

    with pytest.raises(CommandError):
        seed()

    assert Camp.objects.filter(pk=foreign_camp.pk, is_active=True).exists()
    assert not User.objects.filter(username="local-admin").exists()


@pytest.mark.django_db
def test_seed_refuses_foreign_deterministic_user_collision_and_rolls_back():
    foreign_group = Group.objects.create(name="foreign-collision-role")
    foreign_user = User.objects.create_user(
        username="local-admin",
        email="foreign-owner@example.test",
        password="Foreign-Password-446!",
        first_name="Foreign",
        last_name="Owner",
        is_active=False,
        is_staff=False,
        is_superuser=False,
    )
    foreign_user.groups.add(foreign_group)

    with pytest.raises(CommandError):
        seed()

    foreign_user.refresh_from_db()
    assert foreign_user.email == "foreign-owner@example.test"
    assert foreign_user.first_name == "Foreign"
    assert foreign_user.last_name == "Owner"
    assert foreign_user.is_active is False
    assert foreign_user.is_staff is False
    assert foreign_user.is_superuser is False
    assert check_password("Foreign-Password-446!", foreign_user.password)
    assert list(foreign_user.groups.values_list("name", flat=True)) == ["foreign-collision-role"]
    assert Camp.objects.filter(name__startswith="Local Testlager").count() == 0
    assert not User.objects.filter(username="local-editor").exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_seed_invocations_are_serialized_without_partial_state(monkeypatch):
    FirstAdminBootstrapLock.objects.get_or_create(pk=1)
    barrier = Barrier(2)
    invocation_lock = Lock()
    invocation_count = 0
    original_acquire_seed_lock = Command._acquire_seed_lock

    def synchronized_acquire_seed_lock():
        nonlocal invocation_count
        with invocation_lock:
            invocation_count += 1
            should_wait = invocation_count <= 2
        if should_wait:
            barrier.wait(timeout=5)
        return original_acquire_seed_lock()

    monkeypatch.setattr(Command, "_acquire_seed_lock", staticmethod(synchronized_acquire_seed_lock))

    def invoke_seed():
        close_old_connections()
        try:
            call_command("seed_local_test_db", verbosity=0)
            return None
        except Exception as error:  # noqa: BLE001 - propagate ordinary worker failures to the test
            return error
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: invoke_seed(), range(2)))

    assert results == [None, None]
    assert User.objects.filter(username__startswith="local-").count() == 4
    assert Camp.objects.filter(name__startswith="Local Testlager").count() == 3
    assert Participant.objects.filter(camp__name="Local Testlager Active").count() == 4


@pytest.mark.django_db
def test_seeded_issue_417_admin_views_profile_and_attendance_contracts(client):
    seed()
    camp = Camp.objects.get(name="Local Testlager Active")
    admin = User.objects.get(username="local-admin")
    adult = Participant.objects.get(camp=camp, first_name="AdultComplete")

    client.force_login(admin)
    detail = client.get(reverse("participant-detail", kwargs={"participant_id": adult.pk}))
    overview = client.get(reverse("camp-attendance-overview", kwargs={"camp_id": camp.pk}))

    assert detail.status_code == 200
    assert detail.context["participant"].email == "adultcomplete@example.test"
    assert detail.context["participant"].phone == "+49 000 1001"
    assert detail.context["participant"].birth_date == date(1990, 1, 2)
    assert {member.first_name for member in detail.context["family_members"]} >= {
        "FamilyChild",
        "FamilyCompanion",
    }
    assert {person["name"] for person in detail.context["attendance_people"]} >= {
        "AdultComplete Synthetic",
        "FamilyChild Synthetic",
    }

    assert overview.status_code == 200
    overview_people = {person["name"]: person for person in overview.context["attendance_people"]}
    adult_calendar = {entry["date"]: entry for entry in overview_people["AdultComplete Synthetic"]["calendar"]}
    child_calendar = {entry["date"]: entry for entry in overview_people["FamilyChild Synthetic"]["calendar"]}
    assert adult_calendar[date(2026, 8, 18)]["status"] == "present"
    assert adult_calendar[date(2026, 8, 19)]["status"] == "absent"
    assert {(comment["person"], comment["comment"]) for comment in overview.context["daily_comments"]} >= {
        ("AdultComplete Synthetic", "Seed attendance note")
    }
    assert child_calendar[date(2026, 8, 21)]["status"] == "present"
    assert child_calendar[date(2026, 8, 25)]["status"] == "disabled"


@pytest.mark.django_db
def test_seeded_issue_417_attendance_export_is_person_rows_by_day_columns(client):
    seed()
    camp = Camp.objects.get(name="Local Testlager Active")
    client.force_login(User.objects.get(username="local-admin"))

    response = client.get(reverse("attendance-workbook", kwargs={"camp_id": camp.pk}))

    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    sheet = workbook["Anwesenheit"]
    summary = workbook["Tagesübersicht"]
    date_columns = {sheet.cell(1, column).value: column for column in range(4, sheet.max_column + 1)}
    people = {sheet.cell(row, 1).value: row for row in range(2, sheet.max_row + 1)}
    summary_rows = {summary.cell(row, 1).value: row for row in range(2, summary.max_row + 1)}

    assert sheet.max_row == 7
    assert sheet.max_column == 21
    assert {
        "AdultComplete Synthetic",
        "ChildPartial Synthetic",
        "FamilyChild Synthetic",
        "FamilyCompanion Synthetic",
    } <= people.keys()
    assert date(2026, 8, 14) in date_columns
    assert date(2026, 8, 31) in date_columns
    assert sheet.cell(people["AdultComplete Synthetic"], date_columns[date(2026, 8, 18)]).value == "AN"
    assert sheet.cell(people["AdultComplete Synthetic"], date_columns[date(2026, 8, 19)]).value == "AB"
    assert sheet.cell(people["ChildPartial Synthetic"], date_columns[date(2026, 8, 21)]).value == "AN"
    assert sheet.cell(people["FamilyChild Synthetic"], date_columns[date(2026, 8, 21)]).value == "AN"
    assert sheet.cell(people["FamilyChild Synthetic"], date_columns[date(2026, 8, 25)]).value == "–"
    assert summary.cell(summary_rows[date(2026, 8, 19)], 4).value == "Seed attendance note"


@pytest.fixture
def fast_seed_hashing(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _database_snapshot():
    """Include all persisted fields and M2M relations, not only row counts."""
    return {
        model._meta.label_lower: list(model._default_manager.order_by("pk").values())
        for model in apps.get_models(include_auto_created=True)
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "label",
    [
        "auth.user",
        "billing.camp",
        "billing.campkioskaccess",
        "billing.participant",
        "billing.participantpin",
        "billing.participantfamilymember",
        "billing.participantfamilymemberpin",
        "billing.participantbookinglink",
        "billing.attendanceday",
        "billing.mealplanentry",
        "billing.mealbookingoverride",
        "billing.mealorder",
        "billing.mealsignup",
        "billing.charge",
        "billing.bookingauditlog",
        "billing.payment",
        "billing.expense",
        "billing.expenseallocation",
        "billing.settlementrun",
        "billing.settlement",
        "billing.pricerule",
    ],
)
def test_unmarked_exact_seed_collision_preserves_entire_database(label, fast_seed_hashing):
    seed()
    # Even an exact copy of a seed's values is foreign without explicit ownership.
    marker = LocalSeedOwnership.objects.filter(model_label=label).first()
    assert marker is not None
    marker.delete()
    before = _database_snapshot()
    with pytest.raises(CommandError):
        seed()
    assert _database_snapshot() == before


@pytest.mark.django_db
@pytest.mark.parametrize("year", [2026, 2099])
def test_same_named_foreign_active_camp_is_never_deactivated(year, fast_seed_hashing):
    Camp.objects.create(name=seed_module.ACTIVE_CAMP_NAME, year=year)
    before = _database_snapshot()
    with pytest.raises(CommandError):
        seed()
    assert _database_snapshot() == before


@pytest.mark.django_db
@pytest.mark.parametrize("already_seeded", [False, True])
def test_late_seed_failure_rolls_back_every_row_and_marker(monkeypatch, fast_seed_hashing, already_seeded):
    if already_seeded:
        seed()
    foreign = User.objects.create_user(username="untouched", email="foreign@example.test")
    group = Group.objects.create(name="Unrelated group")
    foreign.groups.add(group)
    before = _database_snapshot()
    original = Command._seed_financials

    def fail_after_financials(self, *args):
        original(self, *args)
        raise RuntimeError("injected failure after financial writes")

    monkeypatch.setattr(Command, "_seed_financials", fail_after_financials)
    with pytest.raises(RuntimeError, match="injected failure"):
        seed()
    assert _database_snapshot() == before


@pytest.mark.django_db
def test_deleted_seed_row_does_not_grant_ownership_to_reused_pk(fast_seed_hashing):
    seed()
    payment = Payment.objects.filter(note="Partial payment").get()
    fields = {field.attname: getattr(payment, field.attname) for field in Payment._meta.concrete_fields}
    old_pk = payment.pk
    payment.delete()
    assert not LocalSeedOwnership.objects.filter(model_label="billing.payment", object_id=str(old_pk)).exists()
    Payment.objects.create(**fields)
    before = _database_snapshot()
    with pytest.raises(CommandError):
        seed()
    assert _database_snapshot() == before


@pytest.mark.django_db
def test_successful_seed_preserves_foreign_relations_and_shared_group_permissions(fast_seed_hashing):
    seed()
    adult = Participant.objects.get(first_name="AdultComplete")
    foreign_payment = Payment.objects.create(
        participant=adult, amount=Decimal("42"), note="Foreign payment", paid_on=date(2026, 8, 24)
    )
    foreign_attendance = AttendanceDay.objects.create(participant=adult, date=date(2026, 8, 24), comment="Foreign note")
    group = Group.objects.get(name="Bearbeiter")
    group.permissions.clear()
    foreign_user = User.objects.create_user(username="foreign-member")
    foreign_user.groups.add(group)
    payment_before = Payment.objects.filter(pk=foreign_payment.pk).values().get()
    attendance_before = AttendanceDay.objects.filter(pk=foreign_attendance.pk).values().get()
    marker_count = LocalSeedOwnership.objects.count()
    seed()
    assert Payment.objects.filter(pk=foreign_payment.pk).values().get() == payment_before
    assert AttendanceDay.objects.filter(pk=foreign_attendance.pk).values().get() == attendance_before
    assert list(foreign_user.groups.all()) == [group]
    assert group.permissions.count() == 0
    assert LocalSeedOwnership.objects.count() == marker_count


@pytest.mark.django_db
def test_ambiguous_seed_lookup_refuses_both_matching_records(fast_seed_hashing):
    seed()
    adult = Participant.objects.get(first_name="AdultComplete")
    Charge.objects.create(participant=adult, kind=Charge.Kind.DRINK, description="Seed drink", unit_price=Decimal("99"))
    before = _database_snapshot()
    with pytest.raises(CommandError, match="Mehrdeutiger"):
        seed()
    assert _database_snapshot() == before


@pytest.mark.django_db
def test_seed_selects_owned_same_name_camp_for_requested_year_and_preserves_legacy_rows(fast_seed_hashing, settings):
    settings.DEBUG = True
    seed()
    archived_2025 = Camp.objects.get(name=seed_module.ARCHIVED_CAMP_NAME, year=2025)
    legacy_2026 = Camp.objects.create(
        name=seed_module.ARCHIVED_CAMP_NAME,
        year=2026,
        starts_on=date(2026, 11, 18),
        ends_on=date(2026, 11, 27),
        is_active=False,
    )
    seed_module._mark_owned(legacy_2026)
    legacy_person = Participant.objects.create(camp=legacy_2026, first_name="Synthetische Altperson")
    seed_module._mark_owned(legacy_person)
    foreign = Camp.objects.create(
        name=seed_module.ARCHIVED_CAMP_NAME,
        year=2024,
        starts_on=date(2024, 7, 1),
        ends_on=date(2024, 7, 10),
        is_active=False,
    )
    legacy_values = (legacy_2026.starts_on, legacy_2026.ends_on, legacy_person.first_name)

    # Fixed mode should update/reuse only the explicitly owned 2025 row.
    seed()
    archived_2025.refresh_from_db()
    legacy_2026.refresh_from_db()
    assert archived_2025.starts_on == date(2025, 7, 1)
    assert (legacy_2026.starts_on, legacy_2026.ends_on, legacy_person.first_name) == legacy_values
    assert Camp.objects.filter(pk=foreign.pk).exists()
    assert not LocalSeedOwnership.objects.filter(model_label=Camp._meta.label_lower, object_id=str(foreign.pk)).exists()

    # Rolling mode can reuse the owned 2026 row, then create a new year when neither
    # legacy row matches. Other owned years and foreign records remain untouched.
    call_command("seed_local_test_db", "--visual-demo", verbosity=0)
    call_command("seed_local_test_db", "--active-on", "2026-12-18", verbosity=0)
    assert Camp.objects.get(pk=legacy_2026.pk).starts_on == date(2026, 11, 18)
    call_command("seed_local_test_db", "--active-on", "2027-01-31", "--realistic-demo", verbosity=0)
    assert Camp.objects.filter(name=seed_module.ARCHIVED_CAMP_NAME, year=2027).count() == 1
    assert Camp.objects.filter(pk=foreign.pk).exists()
    legacy_person.refresh_from_db()
    assert legacy_person.camp_id == legacy_2026.pk
    assert legacy_person.first_name == "Synthetische Altperson"


@pytest.mark.django_db
def test_seed_populates_isolated_consent_demo_and_preserves_edits(client, fast_seed_hashing, settings):
    settings.DEBUG = True
    call_command("seed_local_test_db", "--consent-demo", verbosity=0)
    camp = Camp.objects.get(name="Demo: Lagerregeln und Unterlagen")
    active = Camp.objects.get(is_active=True)
    assert active.name == "Local Testlager Active"
    assert not feature_enabled(active, "consent")
    assert feature_enabled(camp, "consent")

    definitions = CampConsentDefinitionVersion.objects.filter(camp=camp)
    assert definitions.filter(kind="rule", status="published").exists()
    draft = definitions.get(status="draft")
    assert draft.form_schema
    submissions = ConsentSubmission.objects.filter(definition__camp=camp)
    assert set(submissions.values_list("status", flat=True)) == {"approved", "submitted", "rejected"}
    guardian = ConsentGuardianContact.objects.get(profile__participant__camp=camp, name="Viktor Vater")
    assert guardian.email.endswith(".test")
    assert guardian.profile.participant.first_name == "Lea"
    assert guardian.status == "verified"
    pending = submissions.get(guardian_contact=guardian, status="submitted")
    admin = User.objects.get(username="local-admin")
    assert admin.get_full_name() == "Adam Admin"

    client.force_login(admin)
    for route, label in [
        ("consent-rules-manage", draft.title),
        ("consent-overview", "Korrektur erforderlich"),
        ("consent-guardian-contacts", "Viktor Vater"),
    ]:
        response = client.get(reverse(route, kwargs={"camp_id": camp.pk}))
        assert response.status_code == 200
        assert label in response.content.decode()

    draft.title = "Von Hand angepasste Demo"
    draft.save(update_fields=["title"])
    guardian.verification_basis = "Geänderte lokale Prüfnotiz"
    guardian.save(update_fields=["verification_basis"])
    pending.status = ConsentSubmission.Status.APPROVED
    pending.reviewed_by = admin
    pending.reviewed_at = timezone.now()
    pending.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    admin.first_name = "Eigener"
    admin.save(update_fields=["first_name"])
    counts = definitions.count(), submissions.count(), ConsentGuardianContact.objects.count()

    call_command("seed_local_test_db", "--consent-demo", verbosity=0)

    assert (definitions.count(), submissions.count(), ConsentGuardianContact.objects.count()) == counts
    for changed in (draft, guardian, pending, admin):
        changed.refresh_from_db()
    assert draft.title == "Von Hand angepasste Demo"
    assert guardian.verification_basis == "Geänderte lokale Prüfnotiz"
    assert pending.status == "approved"
    assert admin.first_name == "Eigener"
    assert not ConsentGuardianInvite.objects.exists()
    assert not ConsentPublicationNoticeJob.objects.exists()
    assert not EmailDelivery.objects.exists()


@pytest.mark.django_db
def test_seed_refuses_consent_demo_outside_local_debug(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="lokale SQLite-Testinstanzen"):
        call_command("seed_local_test_db", "--consent-demo", verbosity=0)

    assert not Camp.objects.exists()


@pytest.mark.django_db
def test_visual_demo_keeps_people_contacts_and_active_camp_across_runs(fast_seed_hashing, settings):
    settings.DEBUG = True
    call_command("seed_local_test_db", "--visual-demo", verbosity=0)
    report_camp = Camp.objects.get(name=seed_module.VISUAL_DEMO_CAMP)
    assert Camp.objects.get(is_active=True).name == seed_module.ACTIVE_CAMP_NAME
    assert Charge.objects.filter(participant__camp=report_camp).count() >= 40
    assert set(
        ConsentGuardianContact.objects.filter(email="viktor.vater@example.test").values_list(
            "profile__participant__first_name", flat=True
        )
    ) == {"Lea", "Paul"}
    assert bytes(CampConsentDefinitionVersion.objects.get(key="demo-pdf-lagerordnung").pdf_data).startswith(b"%PDF-")
    assert not User.objects.get(username="local-lead").is_superuser

    def assignments():
        return list(Participant.objects.order_by("pk").values_list("pk", "camp_id", "first_name", "last_name"))

    before = assignments()
    assert len({(first, last) for _, _, first, last in before}) >= 40
    report_camp.is_active = True
    report_camp.save()
    call_command("seed_local_test_db", "--visual-demo", verbosity=0)
    assert assignments() == before
    assert Camp.objects.get(is_active=True) == report_camp
    assert not EmailDelivery.objects.exists()
    assert not ConsentGuardianInvite.objects.exists()


@pytest.mark.django_db
def test_rolling_seed_upgrades_fixed_seed_and_keeps_stable_ids_and_foreign_rows(
    fast_seed_hashing, settings, monkeypatch
):
    settings.DEBUG = True
    seed()
    adult = Participant.objects.get(first_name="AdultComplete")
    original_camp_id = adult.camp_id
    original_markers = LocalSeedOwnership.objects.count()
    meal_ids = set(MealPlanEntry.objects.values_list("pk", flat=True))
    attendance_ids = set(AttendanceDay.objects.values_list("pk", flat=True))
    foreign_day = AttendanceDay.objects.create(participant=adult, date=date(2026, 8, 24), comment="Foreign note")

    for today in (date(2026, 12, 18), date(2027, 1, 1), date(2027, 1, 2)):
        monkeypatch.setattr(seed_module.timezone, "localdate", lambda today=today: today)
        call_command("seed_local_test_db", "--active-today", verbosity=0)

        active = Camp.objects.get(is_active=True)
        assert active.pk == original_camp_id
        assert active.year == today.year
        assert active.starts_on == today - date.resolution * 3
        assert active.ends_on == today + date.resolution * 7
        assert not active.is_pre_camp()
        assert not active.is_post_camp()
        assert Camp.objects.get(name=seed_module.PRE_CAMP_NAME).is_pre_camp()
        assert Camp.objects.get(name=seed_module.ARCHIVED_CAMP_NAME).is_post_camp()
        adult.refresh_from_db()
        assert adult.arrival_date == active.starts_on
        assert adult.departure_date == active.ends_on
        assert set(MealPlanEntry.objects.values_list("meal_date", flat=True)) == {today, today + date.resolution}
        assert set(MealPlanEntry.objects.values_list("pk", flat=True)) == meal_ids
        assert set(AttendanceDay.objects.exclude(pk=foreign_day.pk).values_list("pk", flat=True)) == attendance_ids
        assert set(Payment.objects.filter(participant=adult).values_list("paid_on", flat=True)) == {today}
        assert LocalSeedOwnership.objects.count() == original_markers

    foreign_day.refresh_from_db()
    assert foreign_day.date == date(2026, 8, 24)
    assert foreign_day.comment == "Foreign note"


@pytest.mark.django_db
def test_rolling_seed_does_not_overwrite_foreign_date_collision(fast_seed_hashing, settings, monkeypatch):
    settings.DEBUG = True
    seed()
    adult = Participant.objects.get(first_name="AdultComplete")
    today = date(2026, 8, 22)
    AttendanceDay.objects.create(participant=adult, date=today - date.resolution, comment="Foreign")
    before = _database_snapshot()
    monkeypatch.setattr(seed_module.timezone, "localdate", lambda: today)

    with pytest.raises(CommandError, match="Seed-Konflikt"):
        call_command("seed_local_test_db", "--active-today", verbosity=0)

    assert _database_snapshot() == before


@pytest.mark.django_db
def test_rolling_seed_is_restricted_to_debug_sqlite(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="lokale SQLite-Testinstanzen"):
        call_command("seed_local_test_db", "--active-today", verbosity=0)


@pytest.mark.django_db
def test_rolling_seed_accepts_explicit_anchor_for_fresh_local_database(fast_seed_hashing, settings, monkeypatch):
    settings.DEBUG = True
    monkeypatch.setattr(seed_module.timezone, "localdate", lambda: date(2026, 12, 18))
    call_command("seed_local_test_db", "--active-on", "2027-02-01", verbosity=0)

    camp = Camp.objects.get(is_active=True)
    assert (camp.starts_on, camp.ends_on) == (date(2027, 1, 29), date(2027, 2, 8))
    assert set(MealPlanEntry.objects.filter(camp=camp).values_list("meal_date", flat=True)) == {
        date(2027, 2, 1),
        date(2027, 2, 2),
    }


@pytest.mark.django_db
def test_realistic_demo_upgrades_existing_seed_and_preserves_known_kiosk_login(
    fast_seed_hashing, settings, monkeypatch
):
    settings.DEBUG = True
    seed()
    adult_id = Participant.objects.get(first_name="AdultComplete").pk
    original_family_ids = set(ParticipantFamilyMember.objects.values_list("pk", flat=True))
    for day in (date(2026, 12, 18), date(2026, 12, 19)):
        monkeypatch.setattr(seed_module.timezone, "localdate", lambda day=day: day)
        call_command("seed_local_test_db", "--active-today", "--consent-demo", "--realistic-demo", verbosity=0)
        camp = Camp.objects.get(is_active=True)
        people = camp.participants.all()
        assert people.count() == 36
        assert set(people.values_list("status", flat=True)) >= {
            Participant.Status.ACTIVE,
            Participant.Status.REGISTERED,
            Participant.Status.PENDING_APPROVAL,
            Participant.Status.CANCELLED,
        }
        adult = people.get(pk=adult_id)
        assert adult.full_name == "Nora Nordwind"
        assert ParticipantPin.objects.get(participant=adult).check_pin("2468")
        assert not people.filter(last_name="Synthetic").exists()
        assert set(ParticipantFamilyMember.objects.values_list("pk", flat=True)) == original_family_ids
        assert User.objects.get(username="local-admin").get_full_name() == "Adam Admin"
        assert ConsentGuardianContact.objects.filter(name="Viktor Vater").exists()
        assert all(
            email.endswith("@example.test") for email in people.exclude(email="").values_list("email", flat=True)
        )
        assert Shift.objects.filter(camp=camp).count() == 4
        assert Shift.objects.get(camp=camp, name="Küchendienst").is_full
        assert Shift.objects.get(camp=camp, name="Abenddienst").assignments.filter(offered_for_exchange=True).exists()
        assert Shift.objects.get(camp=camp, name="Materialausgabe").date == day + date.resolution
        assert MealPlanEntry.objects.filter(camp=camp, description="Brötchen, Obst und Haferflocken").exists()
        assert Expense.objects.filter(camp=camp, description="Obst und Haferflocken fürs Frühstück").exists()
        assert not EmailDelivery.objects.exists()


@pytest.mark.django_db
def test_realistic_demo_populates_active_accounts_without_duplicate_or_foreign_bookings(fast_seed_hashing, settings):
    settings.DEBUG = True
    args = ("seed_local_test_db", "--realistic-demo", "--active-on")
    call_command(*args, "2026-12-31", verbosity=0)
    mara = Participant.objects.get(first_name="Mara")
    charges = Charge.objects.filter(participant=mara)
    payments = Payment.objects.filter(participant=mara)
    assert set(charges.values_list("kind", flat=True)) >= {Charge.Kind.DRINK, Charge.Kind.OTHER}
    assert payments.filter(amount__gt=0).exists()
    assert not Charge.objects.filter(participant__first_name__in=["Tessa", "Viola", "Samir"]).exists()
    assert Charge.objects.filter(participant__camp=mara.camp).values("participant").distinct().count() > 20
    ids = set(charges.values_list("pk", flat=True)), set(payments.values_list("pk", flat=True))
    foreign = Charge.objects.create(
        participant=mara, kind=Charge.Kind.OTHER, description="Eigenes Beispiel", unit_price=Decimal("3.30")
    )
    for day in ("2026-12-31", "2027-01-01"):
        call_command(*args, day, verbosity=0)
        assert ids == (
            set(charges.exclude(pk=foreign.pk).values_list("pk", flat=True)),
            set(payments.values_list("pk", flat=True)),
        )
        assert charges.filter(occurred_on=date.fromisoformat(day)).exists()
        assert charges.get(pk=foreign.pk).occurred_on is None
        assert not EmailDelivery.objects.exists()


@pytest.mark.django_db
def test_realistic_demo_rejects_non_debug_database(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError, match="lokale SQLite-Testinstanzen"):
        call_command("seed_local_test_db", "--realistic-demo", verbosity=0)


@pytest.mark.django_db
def test_local_launcher_seed_modes_work_together_across_a_year_boundary(fast_seed_hashing, settings):
    settings.DEBUG = True
    modes = ("--consent-demo", "--visual-demo", "--realistic-demo", "--active-on")
    call_command("seed_local_test_db", *modes, "2026-12-31", verbosity=0)

    active = Camp.objects.get(is_active=True)
    visual = Camp.objects.get(name=seed_module.VISUAL_DEMO_CAMP)
    roster_ids = set(active.participants.values_list("pk", flat=True))
    visual_ids = set(visual.participants.values_list("pk", flat=True))
    assert len(roster_ids) == 36
    assert len(visual_ids) > 0
    assert Charge.objects.filter(participant__camp=visual).count() >= 40
    assert CampConsentDefinitionVersion.objects.filter(key="demo-pdf-lagerordnung").exists()

    visual.is_active = True
    visual.notes = "Synthetische lokale Änderung"
    visual.save()
    call_command("seed_local_test_db", *modes, "2027-01-01", verbosity=0)

    active.refresh_from_db()
    visual.refresh_from_db()
    assert active.is_active and not visual.is_active
    assert active.year == 2027
    assert active.starts_on == date(2026, 12, 29)
    assert set(active.participants.values_list("pk", flat=True)) == roster_ids
    assert set(visual.participants.values_list("pk", flat=True)) == visual_ids
    assert visual.notes == "Synthetische lokale Änderung"
    assert not EmailDelivery.objects.exists()


@pytest.mark.django_db
def test_realistic_demo_seeds_rule_examples_without_replacing_local_edits(fast_seed_hashing, settings):
    settings.DEBUG = settings.LOCAL_TEST_INSTANCE = True
    call_command("seed_local_test_db", "--realistic-demo", "--active-today", verbosity=0)
    camp = Camp.objects.get(is_active=True)
    people = {name: Participant.objects.get(camp=camp, first_name=name) for name in ("Nora", "Mara", "Nils", "Oona")}
    assert all(
        ParticipantPin.objects.get(participant=people[name]).check_pin("2468") for name in ("Mara", "Nils", "Oona")
    )
    ben = ParticipantFamilyMember.objects.get(guardian=people["Nora"], first_name="Ben")

    definition = CampConsentDefinitionVersion.objects.get(camp=camp, key="local-demo-rule-hint", version=1)
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED
    assert definition.kind == CampConsentDefinitionVersion.Kind.RULE
    assert definition.required is True
    assert feature_enabled(camp, "consent")
    assert {
        name: ConsentSubmission.objects.get(profile__participant=person, definition=definition).status
        for name, person in people.items()
        if name != "Oona"
    } == {
        "Nora": ConsentSubmission.Status.APPROVED,
        "Mara": ConsentSubmission.Status.APPROVED,
        "Nils": ConsentSubmission.Status.APPROVED,
    }
    assert (
        ConsentSubmission.objects.filter(profile__family_member=ben, definition=definition).get().status
        == ConsentSubmission.Status.APPROVED
    )
    assert ParticipantFamilyMemberPin.objects.get(family_member=ben).check_pin("9753")
    assert not ConsentSubmission.objects.filter(profile__participant=people["Oona"], definition=definition).exists()
    assert set(CampAnnouncement.objects.filter(camp=camp, is_active=True).values_list("title", flat=True)) == {
        "Treffpunkt für die Morgenrunde",
        "Trinkflaschen auffüllen",
    }
    second = CampConsentDefinitionVersion.objects.get(camp=camp, key="local-demo-fire", version=1)
    assert second.kind == "rule" and second.status == "published" and second.required
    assert ConsentSubmission.objects.filter(definition=second, status="approved").count() == 4
    custom = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="custom", version=1, kind="rule", title="Eigene Regel", text="Bitte lesen."
    )
    custom.publish()
    camp.announcements.filter(title="Trinkflaschen auffüllen").update(is_active=False)
    seed_module.CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").update(enabled=False)

    mara_pin = ParticipantPin.objects.get(participant=people["Mara"])
    mara_pin.set_pin("1357")
    mara_pin.save()
    mara_submission = ConsentSubmission.objects.get(profile__participant=people["Mara"], definition=definition)
    admin = User.objects.get(username="local-admin")
    mara_submission.reviewed_by = admin
    mara_submission.save(update_fields=["reviewed_by"])
    nils_profile = ConsentProfile.objects.get(participant=people["Nils"])
    nils_submission = ConsentSubmission.objects.get(profile=nils_profile, definition=definition)
    LocalSeedOwnership.objects.filter(
        seed_key=seed_module.SEED_KEY,
        model_label=ConsentProfile._meta.label_lower,
        object_id=str(nils_profile.pk),
    ).delete()
    LocalSeedOwnership.objects.filter(
        seed_key=seed_module.SEED_KEY,
        model_label=ConsentSubmission._meta.label_lower,
        object_id=str(nils_submission.pk),
    ).delete()
    counts = (
        CampConsentDefinitionVersion.objects.filter(camp=camp).count(),
        ConsentSubmission.objects.filter(definition=definition).count(),
        ConsentProfile.objects.filter(participant__in=people.values()).count(),
    )

    call_command("seed_local_test_db", "--realistic-demo", "--active-today", verbosity=0)

    assert (
        CampConsentDefinitionVersion.objects.filter(camp=camp).count(),
        ConsentSubmission.objects.filter(definition=definition).count(),
        ConsentProfile.objects.filter(participant__in=people.values()).count(),
    ) == counts
    mara_pin.refresh_from_db()
    mara_submission.refresh_from_db()
    assert not feature_enabled(camp, "consent")
    assert not ConsentSubmission.objects.filter(definition=custom).exists()
    assert camp.announcements.filter(is_active=True).count() == 1
    assert not mara_pin.check_pin("2468") and mara_pin.check_pin("1357")
    assert mara_submission.reviewed_by == admin
    assert ConsentSubmission.objects.filter(pk=nils_submission.pk).exists()
    assert not LocalSeedOwnership.objects.filter(
        model_label=ConsentProfile._meta.label_lower, object_id=str(nils_profile.pk)
    ).exists()
    assert not EmailDelivery.objects.exists()


@pytest.mark.django_db
def test_launcher_populates_kiosk_chart_and_repairs_owned_demo_bookings(client, fast_seed_hashing, settings):
    settings.DEBUG = True
    args = ("seed_local_test_db", "--consent-demo", "--visual-demo", "--realistic-demo", "--active-today")
    call_command(*args, verbosity=0)
    active = Camp.objects.get(is_active=True)
    report = Camp.objects.get(name=seed_module.VISUAL_DEMO_CAMP)
    client.force_login(User.objects.get(username="local-admin"))

    def check_chart(camp, count, amount):
        response = client.get(reverse("camp-detail", args=[camp.pk]))
        assert response.status_code == 200
        sales = response.context["dashboard"]["kiosk_sales"]
        assert sales["count"] == count
        assert sales["amount"] == Decimal(amount)
        assert '<div class="revenue-plot">' in response.content.decode()

    check_chart(active, 40, "240.50")
    check_chart(report, 54, "225.00")
    assert not Charge.objects.filter(kind=Charge.Kind.OTHER, kiosk_booked_by__isnull=False).exists()
    # Simulate a database from before the demo sales recorded a kiosk actor.
    bookings = Charge.objects.filter(kiosk_booked_by__isnull=False)
    ids = set(bookings.values_list("pk", flat=True))
    bookings.update(kiosk_booked_by=None)
    manual = Charge.objects.create(
        participant=active.participants.get(first_name="Mara"),
        kind=Charge.Kind.DRINK,
        description="Manuelle Buchung",
        unit_price=Decimal("3.00"),
        occurred_on=timezone.localdate(),
    )
    call_command(*args, verbosity=0)
    manual.refresh_from_db()
    assert manual.kiosk_booked_by_id is None
    assert set(bookings.values_list("pk", flat=True)) == ids
    check_chart(active, 40, "240.50")
    check_chart(report, 54, "225.00")
