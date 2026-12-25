from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.db.models.deletion import RestrictedError
from django.test.utils import CaptureQueriesContext
from openpyxl import load_workbook

from billing import services
from billing.exporters import camp_workbook_response, settlement_run_csv_bytes, settlement_run_workbook_bytes
from billing.kjfp import build_kjfp_report
from billing.models import Camp, KjfpRole, ParticipantFamilyMember, PriceRule
from tests.factories import (
    CampFactory,
    ChargeFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    PriceRuleFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def camp():
    return CampFactory(tariff_mode="group", starts_on=date(2025, 7, 1), ends_on=date(2025, 7, 5))


@pytest.fixture
def admin():
    return UserFactory(is_superuser=True)


def group_for(camp, admin, name="Sommer", rate="0.6250"):
    return services.create_custom_tariff_group(camp=camp, name=name, subsidy_rate=Decimal(rate), created_by=admin)


def assign(person, group, admin):
    return services.assign_custom_tariff_group(
        camp=person.camp, participant_id=person.pk, tariff_group_id=group.pk if group else None, changed_by=admin
    )


@pytest.mark.parametrize("name", ["   ", "Ab\ncd", "x" * 81])
def test_invalid_name(camp, admin, name):
    with pytest.raises(ValidationError):
        group_for(camp, admin, name)


@pytest.mark.parametrize("rate", ["-0.0001", "1.0001", "0.00101"])
def test_invalid_rate(camp, admin, rate):
    with pytest.raises(ValidationError):
        group_for(camp, admin, rate=rate)


def test_group_identity_and_rate_are_immutable_and_names_unique_per_camp(camp, admin):
    group = group_for(camp, admin, "  Straße  ", "0")
    assert group.name == "Straße"
    assert group.created_by == group.changed_by == admin
    assert group.subsidy_rate == 0
    with pytest.raises(ValidationError):
        group_for(camp, admin, "STRASSE")
    other = CampFactory(year=2026)
    assert group_for(other, admin, "STRASSE", "1").subsidy_rate == 1
    for field, value in (("subsidy_rate", Decimal("0.4")), ("name", "Winter"), ("camp", other)):
        setattr(group, field, value)
        with pytest.raises(ValidationError):
            group.save()
        group.refresh_from_db()


def test_assignment_validates_camp_and_youth_and_keeps_inactive_assignments(camp, admin):
    group = group_for(camp, admin)
    other = CampFactory(year=2026)
    with pytest.raises(ValidationError):
        assign(ParticipantFactory(camp=other, is_youth_group=True), group, admin)
    with pytest.raises(ValidationError):
        assign(ParticipantFactory(camp=camp), group, admin)
    person = assign(ParticipantFactory(camp=camp, is_youth_group=True), group, admin)
    assert person.tariff_group_changed_by == admin
    assert person.tariff_group_changed_at
    with pytest.raises(RestrictedError):
        group.delete()
    changed = services.set_custom_tariff_group_active(
        camp=camp, tariff_group_id=group.pk, is_active=False, changed_by=admin
    )
    assert not changed.is_active
    with pytest.raises(ValidationError):
        assign(ParticipantFactory(camp=camp, is_youth_group=True), group, admin)
    person.refresh_from_db()
    assert services.participant_subsidy_rate(person, Decimal("0.40")) == Decimal("0.2500")
    person.is_youth_group = False
    person.save()
    assert services.participant_subsidy_rate(person, Decimal("0.40")) == 0
    assert assign(person, None, admin).tariff_group is None


def test_factor_replaces_only_personal_factors_and_honours_family_exception(camp, admin):
    person = ParticipantFactory(camp=camp, is_youth_group=True, hilfssatz=Decimal("0.5"), berufssatz=Decimal("0.2"))
    rule = PriceRuleFactory(camp=camp, foerdersatz=Decimal("0.4"))
    assert services.participant_subsidy_rate(person, rule.foerdersatz) == Decimal("0.0400")
    person = assign(person, group_for(camp, admin), admin)
    assert services.participant_profile_subsidies(person)[0].effective_rate == Decimal("0.2500")
    assert services.participant_subsidy_rate(person, Decimal("0")) == 0
    member = ParticipantFamilyMemberFactory(guardian=person, is_youth_group=True)
    assert services.family_member_subsidy_rate(person, member, rule.foerdersatz) == Decimal("0.4000")
    member.is_youth_group = False
    assert services.family_member_subsidy_rate(person, member, rule.foerdersatz) == Decimal("0.2500")
    assert services.participant_subsidy_rate(assign(person, None, admin), rule.foerdersatz) == Decimal("0.0400")


def summary(content):
    return list(load_workbook(BytesIO(content))["Abrechnung"].values)


def test_live_and_historical_exports_preserve_the_applied_group_and_rate(camp, admin):
    person = ParticipantFactory(camp=camp, is_youth_group=True)
    ChargeFactory(participant=person, foerdersatz=Decimal("0.4"))
    before = services.create_settlement_run(camp, admin)
    before_csv = settlement_run_csv_bytes(before)
    group = group_for(camp, admin, "=SUM(1)")
    assign(person, group, admin)
    run = services.create_settlement_run(camp, admin)
    snapshot = run.settlements.get()
    assert snapshot.data["participant"]["tariff_group"] == {
        "id": group.pk,
        "name": group.name,
        "subsidy_rate": "0.6250",
    }
    assert snapshot.data["lines"][0]["subsidy_rate"] == "0.2500"
    assert snapshot.total_subsidy == Decimal("2.50")
    assert snapshot.total_due == Decimal("7.50")
    live = summary(camp_workbook_response(camp).content)
    assert live[0][-2:] == ("Tarifgruppe", "Gruppenfaktor")
    assert live[1][-2:] == ("'=SUM(1)", 0.625)
    assign(person, group_for(camp, admin, "Gratis", "1"), admin)
    assert services.calculate_camp_settlements(camp)[0].total_subsidy == Decimal("4.00")
    assert summary(settlement_run_workbook_bytes(run))[1][-2:] == live[1][-2:]
    assert b"10.00,2.50,7.50" in settlement_run_csv_bytes(run)
    assert settlement_run_csv_bytes(before) == before_csv
    assert "Tarifgruppe" not in summary(settlement_run_workbook_bytes(before))[0]
    assert before.settlements.get().total_subsidy == 0


def test_kjfp_preserves_age_and_role_rules_and_reads_current_fee_without_n_plus_one(
    camp, admin, django_assert_max_num_queries
):
    group = group_for(camp, admin, "Leiter/in")
    PriceRuleFactory(camp=camp, kind=PriceRule.Kind.CAMP_FLAT, is_default=True, foerdersatz=Decimal("0.4"))
    for index in range(16):
        ParticipantFactory(
            camp=camp,
            is_youth_group=True,
            tariff_group=group,
            kjfp_role=KjfpRole.LEADER if index == 0 else "",
            birth_date=date(1980 if index == 1 else 2010, 5, 1),
            arrival_date=camp.starts_on,
            departure_date=camp.ends_on,
        )
    with django_assert_max_num_queries(15):
        report = build_kjfp_report(camp)
    assert report.leader_count == 1
    assert report.eligible_participant_count == 14
    assert report.eligible_fixed_fees_due == Decimal("105.00")
    assert {row.fixed_fee_subsidy for row in report.people} == {Decimal("2.50")}


def test_cost_centers_load_tariffs_for_guardian_and_companion_in_constant_queries(camp, admin):
    group = group_for(camp, admin)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        is_default=True,
        foerdersatz=Decimal("0.4"),
        applies_to_companions=True,
    )
    counts = []
    for count in (1, 2):
        person = ParticipantFactory(camp=camp, is_youth_group=True, tariff_group=group)
        ParticipantFamilyMemberFactory(guardian=person, role=ParticipantFamilyMember.Role.COMPANION)
        with CaptureQueriesContext(connection) as queries:
            evaluation = services.get_cost_center_evaluation(camp)
        assert evaluation["subsidies"]["expense_total"] == Decimal("5.00") * count
        counts.append(len(queries))
    assert counts[0] == counts[1]


def test_default_personal_and_mode_switch_preserve_assignments_and_historical_rates(admin):
    camp = CampFactory()
    assert camp.tariff_mode == "personal"
    group = group_for(camp, admin)
    person = assign(
        ParticipantFactory(camp=camp, is_youth_group=True, hilfssatz=Decimal("0.5"), berufssatz=Decimal("0.2")),
        group,
        admin,
    )
    ChargeFactory(participant=person, foerdersatz=Decimal("0.4"))
    personal = services.create_settlement_run(camp, admin)
    assert personal.total_subsidy == Decimal("0.40")
    assert "Tarifgruppe" not in summary(camp_workbook_response(camp).content)[0]
    camp = services.set_tariff_mode(camp=camp, mode="group", changed_by=admin)
    grouped = services.create_settlement_run(camp, admin)
    assert grouped.total_subsidy == Decimal("2.50")
    services.set_tariff_mode(camp=camp, mode="personal", changed_by=admin)
    person.refresh_from_db()
    assert person.tariff_group == group
    assert (person.hilfssatz, person.berufssatz) == (Decimal("0.5"), Decimal("0.2"))
    assert services.calculate_participant_settlement(person).total_subsidy == Decimal("0.40")
    snapshot = personal.settlements.get()
    assert snapshot.data["participant"]["tariff_mode"] == "personal"
    assert "tariff_group" not in snapshot.data["participant"]
    assert snapshot.data["lines"][0]["subsidy_rate"] == "0.0400"
    snapshot = grouped.settlements.get()
    assert snapshot.data["participant"]["tariff_mode"] == "group"
    assert snapshot.data["participant"]["tariff_group"]["id"] == group.pk
    assert snapshot.data["lines"][0]["subsidy_rate"] == "0.2500"
    assert summary(settlement_run_workbook_bytes(grouped))[1][-2:] == ("Sommer", 0.625)


def test_mode_switch_requires_admin_valid_choice_and_current_camp_state(admin):
    camp = CampFactory()
    stale = Camp.objects.get(pk=camp.pk)
    other = CampFactory(year=2026)
    with pytest.raises(PermissionDenied):
        services.set_tariff_mode(camp=camp, mode="group", changed_by=UserFactory())
    with pytest.raises(ValidationError):
        services.set_tariff_mode(camp=camp, mode="both", changed_by=admin)
    camp.refresh_from_db()
    assert camp.tariff_mode == "personal"
    services.set_tariff_mode(camp=camp, mode="group", changed_by=admin)
    with pytest.raises(ValidationError):
        services.set_tariff_mode(camp=stale, mode="personal", changed_by=admin)
    current = Camp.objects.select_for_update().get(pk=camp.pk)
    with pytest.raises(ValidationError):
        services.set_tariff_mode(camp=current, mode="personal", expected_mode="personal", changed_by=admin)
    stale.is_active = False
    stale.notes = "Neue Notiz"
    stale.save()
    camp.refresh_from_db()
    other.refresh_from_db()
    assert camp.tariff_mode == "group"
    assert camp.notes == "Neue Notiz"
    assert other.tariff_mode == "personal"
    assert other.is_active


def test_mixed_groups_and_camps_use_one_factor_without_extra_queries(camp, admin):
    other = CampFactory(year=2026)
    grouped = group_for(camp, admin)
    dormant = group_for(other, admin)
    people = []
    for current, tariff, youth in [
        (camp, grouped, True),
        (camp, None, True),
        (other, dormant, True),
        (camp, grouped, False),
    ]:
        person = ParticipantFactory(
            camp=current, tariff_group=tariff, is_youth_group=youth, hilfssatz=Decimal("0.5"), berufssatz=Decimal("0.2")
        )
        ChargeFactory(participant=person, foerdersatz=Decimal("0.4"))
        people.append(person)
    with CaptureQueriesContext(connection) as single:
        services.calculate_participant_settlements(people[:1])
    with CaptureQueriesContext(connection) as multiple:
        results = services.calculate_participant_settlements(people)
    assert [results[p.pk].total_subsidy for p in people] == [Decimal("2.50"), Decimal("0.40"), Decimal("0.40"), 0]
    assert len(single) == len(multiple)


def test_tariff_writes_reject_nonadmins_even_outside_the_view(admin):
    camp = CampFactory()
    user = UserFactory()
    group = group_for(camp, admin)
    person = ParticipantFactory(camp=camp, is_youth_group=True)
    with pytest.raises(PermissionDenied):
        group_for(camp, user, "Andere")
    with pytest.raises(PermissionDenied):
        assign(person, group, user)
    with pytest.raises(PermissionDenied):
        services.set_custom_tariff_group_active(camp=camp, tariff_group_id=group.pk, is_active=False, changed_by=user)
    group.refresh_from_db()
    person.refresh_from_db()
    assert group.is_active and person.tariff_group is None
    assert camp.custom_tariff_groups.count() == 1


def test_stale_assignment_and_removal_cannot_modify_a_changed_camp(camp, admin):
    person = ParticipantFactory(camp=camp, is_youth_group=True)
    group = group_for(camp, admin)
    person = assign(person, group, admin)
    initial = person.tariff_group_changed_at
    current = services.set_tariff_mode(camp=camp, mode="personal", changed_by=admin)
    with pytest.raises(ValidationError) as error:
        services.assign_custom_tariff_group(camp=camp, participant_id=person.pk, tariff_group_id=None, changed_by=admin)
    assert error.value.code == "stale_mode"
    with pytest.raises(ValidationError) as error:
        services.assign_custom_tariff_group(
            camp=current, participant_id=person.pk, tariff_group_id=group.pk, changed_by=admin, expected_mode="group"
        )
    assert error.value.code == "stale_mode"
    person.refresh_from_db()
    assert person.tariff_group == group
    assert person.tariff_group_changed_at == initial
