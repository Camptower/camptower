from __future__ import annotations

import zipfile
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from billing.exporters import participant_import_template_response
from billing.importers import preview_participants, rows_from_payload, rows_to_payload, save_participants
from billing.kjfp import KJFP_CATEGORIES, build_kjfp_report
from billing.kjfp_export import kjfp_bundle_bytes, kjfp_workbook_bytes
from billing.models import (
    AttendanceDay,
    Charge,
    Expense,
    Gender,
    KjfpRole,
    Participant,
    ParticipantFamilyMember,
    PriceRule,
)
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from billing.profile_forms import ParticipantFamilyMemberProfileForm, ParticipantProfileForm
from tests.factories import (
    CampFactory,
    ChargeFactory,
    DrinkEntryFactory,
    GroupFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    PriceRuleFactory,
    SuperUserFactory,
    UserFactory,
)
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ZIP_CONTENT_TYPE = "application/zip"
UNSAFE_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _mark_attendance(
    *,
    person: Participant | ParticipantFamilyMember,
    day: date,
    is_present: bool,
    comment: str = "",
) -> AttendanceDay:
    if isinstance(person, ParticipantFamilyMember):
        return AttendanceDay.objects.create(
            participant=person.guardian,
            family_member=person,
            date=day,
            is_present=is_present,
            comment=comment,
        )
    return AttendanceDay.objects.create(
        participant=person,
        date=day,
        is_present=is_present,
        comment=comment,
    )


def _create_approved_cost_center_expense(
    *,
    camp,
    participant: Participant | None,
    cost_center: str,
    amount: Decimal,
    description: str,
    paid_on: date,
    receipt_name: str | None = None,
    receipt_bytes: bytes | None = None,
) -> Expense:
    expense = Expense.objects.create(
        camp=camp,
        participant=participant,
        category="KJFP",
        description=description,
        amount=amount,
        paid_on=paid_on,
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=cost_center,
    )
    if receipt_name is not None and receipt_bytes is not None:
        expense.receipt.save(receipt_name, ContentFile(receipt_bytes), save=True)
    return expense


def test_kjfp_age_boundaries_at_camp_start():
    camp = CampFactory(
        name="Sommerlager Beispielhausen",
        year=2026,
        starts_on=date(2026, 7, 10),
        ends_on=date(2026, 7, 14),
    )
    ParticipantFactory(
        camp=camp,
        first_name="Fuenf",
        last_name="Beispiel",
        birth_date=date(2020, 7, 11),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
        postal_code="12345",
        gender=Gender.MALE,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Sechs",
        last_name="Beispiel",
        birth_date=date(2020, 7, 10),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
        postal_code="12345",
        gender=Gender.FEMALE,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Zwanzig",
        last_name="Muster",
        birth_date=date(2005, 7, 11),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
        postal_code="23456",
        gender=Gender.DIVERSE,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Einundzwanzig",
        last_name="Muster",
        birth_date=date(2005, 7, 10),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
        postal_code="23456",
        gender=Gender.MALE,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Ohne",
        last_name="Geburtsdatum",
        birth_date=None,
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
        postal_code="12345",
        gender=Gender.FEMALE,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Zukunft",
        last_name="Fehler",
        birth_date=date(2026, 7, 11),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
        postal_code="12345",
        gender=Gender.MALE,
    )

    report = build_kjfp_report(camp)
    by_first_name = {row.first_name: row for row in report.people}

    assert by_first_name["Fuenf"].age_at_start == 5
    assert by_first_name["Fuenf"].is_eligible_age is False
    assert by_first_name["Fuenf"].is_eligible is False

    assert by_first_name["Sechs"].age_at_start == 6
    assert by_first_name["Sechs"].is_eligible_age is True
    assert by_first_name["Sechs"].is_eligible is True

    assert by_first_name["Zwanzig"].age_at_start == 20
    assert by_first_name["Zwanzig"].is_eligible_age is True
    assert by_first_name["Zwanzig"].is_eligible is True

    assert by_first_name["Einundzwanzig"].age_at_start == 21
    assert by_first_name["Einundzwanzig"].is_eligible_age is False
    assert by_first_name["Einundzwanzig"].is_eligible is False

    assert by_first_name["Ohne"].age_at_start is None
    assert by_first_name["Ohne"].is_eligible_age is False
    assert by_first_name["Ohne"].is_eligible is False

    assert by_first_name["Zukunft"].age_at_start is None
    assert by_first_name["Zukunft"].is_eligible is False

    assert report.eligible_participant_count == 2
    assert report.total_eligible_participant_days == 10
    assert report.missing_birth_date_count >= 1
    assert any(check.level == "warning" and "geburt" in check.title.lower() for check in report.checks)


def test_kjfp_role_exclusions_exclude_leaders_staff_and_interns_even_if_aged_18():
    camp = CampFactory(
        name="Rollen-Lager Beispielhausen",
        year=2026,
        starts_on=date(2026, 8, 1),
        ends_on=date(2026, 8, 5),
    )
    birth_18 = date(2008, 1, 15)
    for first_name, role in [
        ("Mia", ""),
        ("Jonas", KjfpRole.LEADER),
        ("Lukas", KjfpRole.STAFF),
        ("Klara", KjfpRole.INTERN),
    ]:
        ParticipantFactory(
            camp=camp,
            first_name=first_name,
            last_name="Beispiel",
            birth_date=birth_18,
            kjfp_role=role,
            arrival_date=camp.starts_on,
            departure_date=camp.ends_on,
            postal_code="12345",
            gender=Gender.DIVERSE,
        )

    report = build_kjfp_report(camp)
    by_first_name = {row.first_name: row for row in report.people}

    assert by_first_name["Mia"].is_eligible is True
    assert by_first_name["Jonas"].is_eligible_age is True
    assert by_first_name["Jonas"].is_eligible is False
    assert by_first_name["Lukas"].is_eligible is False
    assert by_first_name["Klara"].is_eligible is False

    assert report.eligible_participant_count == 1
    assert report.total_eligible_participant_days == 5
    assert report.leader_count == 1
    assert report.staff_count == 1
    assert report.intern_count == 1


def test_kjfp_day_calculation_legacy_tracked_and_clamping():
    camp = CampFactory(
        name="Freizeit Beispielhausen",
        year=2026,
        starts_on=date(2026, 1, 23),
        ends_on=date(2026, 1, 26),
    )
    other_camp = CampFactory(
        name="Anderes Lager",
        year=2027,
        starts_on=date(2027, 1, 23),
        ends_on=date(2027, 1, 26),
    )
    birth_15 = date(2010, 6, 1)

    ParticipantFactory(
        camp=camp,
        first_name="Vollzeit",
        last_name="Beispiel",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 26),
        attendance_tracking_enabled=False,
    )
    ParticipantFactory(
        camp=camp,
        first_name="ZweiTage",
        last_name="Beispiel",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 24),
        attendance_tracking_enabled=False,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Ueberhang",
        last_name="Beispiel",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 20),
        departure_date=date(2026, 1, 29),
        attendance_tracking_enabled=False,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Vorstart",
        last_name="Beispiel",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 20),
        departure_date=date(2026, 1, 24),
        attendance_tracking_enabled=False,
    )
    ParticipantFactory(
        camp=camp,
        first_name="OhneDatum",
        last_name="Beispiel",
        birth_date=birth_15,
        arrival_date=None,
        departure_date=None,
        actual_nights=2,
        attendance_tracking_enabled=False,
    )

    tracked_full = ParticipantFactory(
        camp=camp,
        first_name="TrackedFull",
        last_name="Muster",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 22),
        departure_date=date(2026, 1, 26),
        attendance_tracking_enabled=True,
    )
    for d in (date(2026, 1, 22), date(2026, 1, 23), date(2026, 1, 24), date(2026, 1, 25)):
        _mark_attendance(person=tracked_full, day=d, is_present=True, comment="Aufbau" if d.day == 22 else "")

    tracked_split = ParticipantFactory(
        camp=camp,
        first_name="TrackedSplit",
        last_name="Muster",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 26),
        attendance_tracking_enabled=True,
    )
    _mark_attendance(person=tracked_split, day=date(2026, 1, 23), is_present=True, comment="Tag 1")
    _mark_attendance(person=tracked_split, day=date(2026, 1, 24), is_present=False, comment="Pause")
    _mark_attendance(person=tracked_split, day=date(2026, 1, 25), is_present=True)

    tracked_one_night = ParticipantFactory(
        camp=camp,
        first_name="TrackedOne",
        last_name="Muster",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 26),
        attendance_tracking_enabled=True,
    )
    _mark_attendance(person=tracked_one_night, day=date(2026, 1, 23), is_present=True)
    _mark_attendance(person=tracked_one_night, day=date(2026, 1, 24), is_present=False)
    _mark_attendance(person=tracked_one_night, day=date(2026, 1, 25), is_present=False)

    tracked_absent = ParticipantFactory(
        camp=camp,
        first_name="TrackedAbsent",
        last_name="Muster",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 22),
        departure_date=date(2026, 1, 26),
        attendance_tracking_enabled=True,
    )
    _mark_attendance(person=tracked_absent, day=date(2026, 1, 22), is_present=True, comment="Nur Aufbau")
    _mark_attendance(person=tracked_absent, day=date(2026, 1, 23), is_present=False)

    # Excluded statuses / archived / other camp
    ParticipantFactory(
        camp=camp,
        first_name="Archiviert",
        last_name="Person",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 26),
        archived_at=timezone.now(),
    )
    ParticipantFactory(
        camp=camp,
        first_name="Storniert",
        last_name="Person",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 26),
        status=Participant.Status.CANCELLED,
    )
    ParticipantFactory(
        camp=camp,
        first_name="Pending",
        last_name="Person",
        birth_date=birth_15,
        arrival_date=date(2026, 1, 23),
        departure_date=date(2026, 1, 26),
        status=Participant.Status.PENDING_APPROVAL,
    )
    ParticipantFactory(
        camp=other_camp,
        first_name="Fremd",
        last_name="Person",
        birth_date=birth_15,
    )

    report = build_kjfp_report(camp)
    by_first = {row.first_name: row for row in report.people}

    assert report.camp_nights == 3
    assert report.measure_days == 4
    assert "Freizeitmaßnahme" in report.measure_kind_label
    assert set(by_first) == {
        "Vollzeit",
        "ZweiTage",
        "Ueberhang",
        "Vorstart",
        "OhneDatum",
        "TrackedFull",
        "TrackedSplit",
        "TrackedOne",
        "TrackedAbsent",
    }

    assert (by_first["Vollzeit"].present_nights, by_first["Vollzeit"].eligible_days) == (3, 4)
    assert by_first["Vollzeit"].attendance_summary == "Durchgängig"

    assert (by_first["ZweiTage"].present_nights, by_first["ZweiTage"].eligible_days) == (1, 2)
    assert by_first["ZweiTage"].attendance_summary == "Teilweise (2/4 Tage)"

    assert (by_first["Ueberhang"].present_nights, by_first["Ueberhang"].eligible_days) == (3, 4)
    assert (by_first["Vorstart"].present_nights, by_first["Vorstart"].eligible_days) == (1, 2)
    assert (by_first["OhneDatum"].present_nights, by_first["OhneDatum"].eligible_days) == (2, 3)

    # Pre-camp setup night 22.01 does NOT count into present_nights/eligible_days
    assert (by_first["TrackedFull"].present_nights, by_first["TrackedFull"].eligible_days) == (3, 4)
    assert by_first["TrackedFull"].attendance_summary == "Durchgängig"

    # Nights 23 and 25 yield calendar days {23, 24, 25, 26} -> 4 days
    assert (by_first["TrackedSplit"].present_nights, by_first["TrackedSplit"].eligible_days) == (2, 4)
    assert by_first["TrackedSplit"].attendance_summary == "Durchgängig"
    assert len(by_first["TrackedSplit"].attendance_comments) >= 1

    # Night 23 yields {23, 24} -> 2 days
    assert (by_first["TrackedOne"].present_nights, by_first["TrackedOne"].eligible_days) == (1, 2)
    assert by_first["TrackedOne"].attendance_summary == "Teilweise (2/4 Tage)"

    # Only setup night 22 present -> 0 camp nights, 0 days -> Abwesend & ineligible
    assert (by_first["TrackedAbsent"].present_nights, by_first["TrackedAbsent"].eligible_days) == (0, 0)
    assert by_first["TrackedAbsent"].attendance_summary == "Abwesend"
    assert by_first["TrackedAbsent"].is_eligible is False

    assert report.eligible_participant_count == 8
    assert report.total_eligible_participant_days == 4 + 2 + 4 + 2 + 3 + 4 + 4 + 2


def test_kjfp_measure_duration_edge_cases():
    invalid_camp = CampFactory(name="Ohne Datum", year=2026, starts_on=None, ends_on=None)
    invalid_report = build_kjfp_report(invalid_camp)
    assert invalid_report.camp_nights == 0
    assert invalid_report.measure_days == 0
    assert invalid_report.measure_kind_label == "Lagerzeitraum fehlt oder ungültig"
    assert any(check.level == "warning" for check in invalid_report.checks)

    long_camp = CampFactory(
        name="Langes Lager",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 23),
    )
    long_report = build_kjfp_report(long_camp)
    assert long_report.measure_days == 23
    assert "über 21 Tage" in long_report.measure_kind_label
    assert any(check.level == "warning" and "21" in check.detail for check in long_report.checks)


def test_kjfp_family_members_and_person_attributed_fixed_fees_exclude_drinks_donations_and_adults():
    camp = CampFactory(
        name="Familienlager Beispielhausen",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 5),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Pauschale Standard",
        unit_price=Decimal("100.00"),
        foerdersatz=Decimal("0.2000"),
        is_default=True,
        applies_to_adults=True,
        applies_to_children=True,
        applies_to_companions=True,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.NIGHT,
        name="Übernachtung",
        unit_price=Decimal("10.00"),
        foerdersatz=Decimal("0.0000"),
        is_default=True,
        applies_to_adults=True,
        applies_to_children=True,
        applies_to_companions=True,
    )

    adult_guardian = ParticipantFactory(
        camp=camp,
        first_name="Sabine",
        last_name="Beispiel",
        birth_date=date(1985, 5, 1),
        arrival_date=date(2026, 7, 1),
        departure_date=date(2026, 7, 5),
        hilfssatz=Decimal("0.0000"),
        berufssatz=Decimal("0.0000"),
    )
    child_member = ParticipantFamilyMemberFactory(
        guardian=adult_guardian,
        first_name="Mia",
        last_name="Beispiel",
        role=ParticipantFamilyMember.Role.CHILD,
        birth_date=date(2014, 6, 1),
        postal_code="12345",
        gender=Gender.FEMALE,
    )
    ParticipantFamilyMemberFactory(
        guardian=adult_guardian,
        first_name="Inaktiv",
        last_name="Beispiel",
        role=ParticipantFamilyMember.Role.CHILD,
        birth_date=date(2015, 6, 1),
        is_active=False,
    )
    youth_primary = ParticipantFactory(
        camp=camp,
        first_name="Tobi",
        last_name="Muster",
        birth_date=date(2010, 4, 1),
        arrival_date=date(2026, 7, 1),
        departure_date=date(2026, 7, 5),
        is_youth_group=True,
        hilfssatz=Decimal("0.5000"),
        berufssatz=Decimal("0.5000"),
        postal_code="12345",
        gender=Gender.MALE,
    )

    # Child manual charges (count toward eligible fixed fees)
    ChargeFactory(
        participant=adult_guardian,
        family_member=child_member,
        kind=Charge.Kind.CAMP_FLAT,
        description="Kinderpauschale",
        quantity=Decimal("1.00"),
        unit_price=Decimal("80.00"),
        foerdersatz=Decimal("0.0000"),
    )
    ChargeFactory(
        participant=adult_guardian,
        family_member=child_member,
        kind=Charge.Kind.FOOD,
        description="Kinderverpflegung",
        quantity=Decimal("1.00"),
        unit_price=Decimal("25.00"),
        foerdersatz=Decimal("0.2000"),
    )
    ChargeFactory(
        participant=adult_guardian,
        family_member=child_member,
        kind=Charge.Kind.OTHER,
        description="Bastelbeitrag",
        quantity=Decimal("1.00"),
        unit_price=Decimal("10.00"),
        foerdersatz=Decimal("0.0000"),
    )

    # Adult guardian manual charges (must NOT count into eligible_fixed_fees_due, only all_fixed_fees_due)
    ChargeFactory(
        participant=adult_guardian,
        kind=Charge.Kind.FOOD,
        description="Erwachsenen-Essen",
        quantity=Decimal("1.00"),
        unit_price=Decimal("30.00"),
        foerdersatz=Decimal("0.0000"),
    )
    ChargeFactory(
        participant=adult_guardian,
        kind=Charge.Kind.OTHER,
        description="Erwachsenen-Sonstiges",
        quantity=Decimal("1.00"),
        unit_price=Decimal("15.00"),
        foerdersatz=Decimal("0.0000"),
    )

    # Drinks & Donations & Soft-deleted charges
    ChargeFactory(
        participant=adult_guardian,
        family_member=child_member,
        kind=Charge.Kind.DRINK,
        description="Limo",
        quantity=Decimal("2.00"),
        unit_price=Decimal("2.50"),
    )
    ChargeFactory(
        participant=youth_primary,
        kind=Charge.Kind.DRINK,
        description="Wasser",
        quantity=Decimal("2.00"),
        unit_price=Decimal("2.00"),
    )
    DrinkEntryFactory(
        participant=adult_guardian,
        quantity=3,
        unit_price=Decimal("1.50"),
    )
    ChargeFactory(
        participant=adult_guardian,
        kind=Charge.Kind.DONATION,
        description="Fördervereinsspende",
        quantity=Decimal("1.00"),
        unit_price=Decimal("50.00"),
    )
    ChargeFactory(
        participant=youth_primary,
        kind=Charge.Kind.OTHER,
        description="Gelöschte Buchung",
        quantity=Decimal("1.00"),
        unit_price=Decimal("99.00"),
        deleted_at=timezone.now(),
    )

    report = build_kjfp_report(camp)
    by_first = {row.first_name: row for row in report.people}

    assert "Inaktiv" not in by_first
    assert by_first["Sabine"].is_eligible is False
    assert by_first["Mia"].person_kind == "family_member"
    assert by_first["Mia"].is_eligible is True
    assert by_first["Tobi"].is_eligible is True

    # Youth primary default lines:
    # CAMP_FLAT 100.00 with effective subsidy (0.20 * 0.50 * 0.50 = 0.05 -> 5.00) => due 95.00
    # NIGHT 4 * 10.00 = 40.00 (0% subsidy) => due 40.00
    assert by_first["Tobi"].fixed_fee_gross == Decimal("140.00")
    assert by_first["Tobi"].fixed_fee_due == Decimal("135.00")

    # Child manual charges:
    # CAMP_FLAT 80.00 + FOOD 25.00 (guardian hilfssatz=0 => subsidy 0 -> due 25.00) + OTHER 10.00 = 115.00
    assert by_first["Mia"].fixed_fee_gross == Decimal("115.00")
    assert by_first["Mia"].fixed_fee_due == Decimal("115.00")

    # Adult guardian: NIGHT 40.00 + CAMP_FLAT 100.00 + FOOD 30.00 + OTHER 15.00 = 185.00
    assert by_first["Sabine"].fixed_fee_due == Decimal("185.00")

    assert report.eligible_participant_count == 2
    assert report.total_eligible_participant_days == 10
    assert report.eligible_fixed_fees_gross == Decimal("255.00")
    assert report.eligible_fixed_fees_due == Decimal("250.00")
    assert report.average_fee_per_eligible_participant == Decimal("125.00")
    assert report.all_fixed_fees_due == Decimal("435.00")
    assert report.donations_total == Decimal("50.00")
    assert report.drinks_total_info == Decimal("13.50")


def test_kjfp_all_five_expense_categories_and_exclusions():
    camp = CampFactory(
        name="Ausgabenlager Beispielhausen",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 5),
    )
    participant = ParticipantFactory(
        camp=camp,
        first_name="Jonas",
        last_name="Muster",
        birth_date=date(2012, 5, 1),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
    )

    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.FOOD_BREAKFAST,
        amount=Decimal("100.00"),
        description="Brötchen",
        paid_on=date(2026, 7, 2),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.FOOD_DINNER,
        amount=Decimal("150.00"),
        description="Catering",
        paid_on=date(2026, 7, 3),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.FOOD_OTHER,
        amount=Decimal("50.00"),
        description="Obst",
        paid_on=date(2026, 7, 1),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=None,
        cost_center=Expense.CostCenter.LEADER_COMPENSATION,
        amount=Decimal("200.00"),
        description="Übungsleiterpauschale",
        paid_on=date(2026, 7, 5),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.TRAVEL,
        amount=Decimal("120.00"),
        description="Busmiete",
        paid_on=date(2026, 7, 1),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.MATERIALS,
        amount=Decimal("80.00"),
        description="Bastelmaterial",
        paid_on=date(2026, 7, 4),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.RENT_OTHER,
        amount=Decimal("100.00"),
        description="Platzmiete",
        paid_on=date(2026, 7, 4),
    )

    # Excluded expenses
    Expense.objects.create(
        camp=camp,
        participant=participant,
        category="Sonstiges",
        description="Offener Antrag",
        amount=Decimal("40.00"),
        status=Expense.Status.PENDING,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=Expense.CostCenter.MATERIALS,
    )
    Expense.objects.create(
        camp=camp,
        participant=participant,
        category="Sonstiges",
        description="Abgelehnter Antrag",
        amount=Decimal("60.00"),
        status=Expense.Status.REJECTED,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=Expense.CostCenter.MATERIALS,
    )
    Expense.objects.create(
        camp=camp,
        participant=participant,
        category="Sonstiges",
        description="Umlage auf alle",
        amount=Decimal("75.00"),
        paid_on=date(2026, 7, 2),
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.ALL_ACTIVE,
        cost_center="",
    )

    report = build_kjfp_report(camp)

    assert tuple((c.key, c.label) for c in report.category_summaries) == KJFP_CATEGORIES
    summary_by_key = {c.key: c for c in report.category_summaries}
    assert summary_by_key["accommodation_food"].amount == Decimal("300.00")
    assert summary_by_key["accommodation_food"].expense_count == 3
    assert summary_by_key["leader_compensation"].amount == Decimal("200.00")
    assert summary_by_key["travel"].amount == Decimal("120.00")
    assert summary_by_key["materials"].amount == Decimal("80.00")
    assert summary_by_key["rent_other"].amount == Decimal("100.00")

    assert [row.receipt_number for row in report.expenses] == [
        "B001",
        "B002",
        "B003",
        "B004",
        "B005",
        "B006",
        "B007",
    ]
    assert report.total_eligible_expenses == Decimal("800.00")
    assert report.pending_expense_count == 1
    assert len(report.excluded_approved_expenses) == 1
    assert report.excluded_approved_expenses[0].description == "Umlage auf alle"
    assert any(
        check.code == "pending_expenses" and check.level == "warning" and "ausstehend" in check.title.lower()
        for check in report.checks
    )
    assert any(
        check.code == "excluded_expenses" and "außerhalb" in (check.title + check.detail).lower()
        for check in report.checks
    )


def test_kjfp_financial_math_caps_donations_and_overfinancing():
    # Case 1: daily_cap < 90% < uncovered_need
    camp_daily_cap = CampFactory(
        name="Tagessatzdeckel",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 5),
    )
    ParticipantFactory(
        camp=camp_daily_cap,
        first_name="Mia",
        last_name="Beispiel",
        birth_date=date(2012, 5, 1),
        arrival_date=camp_daily_cap.starts_on,
        departure_date=camp_daily_cap.ends_on,
    )
    _create_approved_cost_center_expense(
        camp=camp_daily_cap,
        participant=None,
        cost_center=Expense.CostCenter.MATERIALS,
        amount=Decimal("200.00"),
        description="Material",
        paid_on=date(2026, 7, 2),
    )
    r1 = build_kjfp_report(camp_daily_cap)
    # 5 days * 15 EUR = 75.00 < 90% of 200 = 180.00 < uncovered 200.00
    assert r1.own_contribution_10pct == Decimal("20.00")
    assert r1.max_subsidy_90pct == Decimal("180.00")
    assert r1.max_subsidy_daily_cap == Decimal("75.00")
    assert r1.uncovered_need == Decimal("200.00")
    assert r1.estimated_max_kjfp_subsidy == Decimal("75.00")

    # Case 2: 90% < daily_cap and 90% < uncovered_need
    camp_90pct = CampFactory(
        name="NeunzigProzent",
        year=2026,
        starts_on=date(2026, 8, 1),
        ends_on=date(2026, 8, 5),
    )
    for idx in range(7):
        ParticipantFactory(
            camp=camp_90pct,
            first_name=f"TN{idx}",
            last_name="Muster",
            birth_date=date(2012, 5, 1),
            arrival_date=camp_90pct.starts_on,
            departure_date=camp_90pct.ends_on,
        )
    _create_approved_cost_center_expense(
        camp=camp_90pct,
        participant=None,
        cost_center=Expense.CostCenter.RENT_OTHER,
        amount=Decimal("333.33"),
        description="Miete",
        paid_on=date(2026, 8, 2),
    )
    r2 = build_kjfp_report(camp_90pct)
    # 35 days * 15 = 525.00; 10% of 333.33 = 33.33 -> 90% = 300.00
    assert r2.own_contribution_10pct == Decimal("33.33")
    assert r2.max_subsidy_90pct == Decimal("300.00")
    assert r2.max_subsidy_daily_cap == Decimal("525.00")
    assert r2.estimated_max_kjfp_subsidy == Decimal("300.00")

    # Case 3: DONATION reduces uncovered_need below 90% and daily_cap
    p_donor = Participant.objects.filter(camp=camp_90pct).first()
    ChargeFactory(
        participant=p_donor,
        kind=Charge.Kind.DONATION,
        description="Spende",
        quantity=Decimal("1.00"),
        unit_price=Decimal("200.00"),
    )
    r3 = build_kjfp_report(camp_90pct)
    assert r3.donations_total == Decimal("200.00")
    assert r3.uncovered_need == Decimal("133.33")
    assert r3.estimated_max_kjfp_subsidy == Decimal("133.33")

    # Case 4: Over-financing triggers warning and 0.00 subsidy
    ChargeFactory(
        participant=p_donor,
        kind=Charge.Kind.CAMP_FLAT,
        description="Beitrag",
        quantity=Decimal("1.00"),
        unit_price=Decimal("200.00"),
    )
    r4 = build_kjfp_report(camp_90pct)
    assert r4.total_relevant_income == Decimal("400.00")
    assert r4.uncovered_need == Decimal("0.00")
    assert r4.estimated_max_kjfp_subsidy == Decimal("0.00")
    assert any(
        check.code == "funding_balance" and check.level == "warning" and "überfinanzierung" in check.title.lower()
        for check in r4.checks
    )


def test_kjfp_workbook_sheets_formulas_and_injection_escaping():
    camp = CampFactory(
        name="=Sommerlager",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 4),
    )
    p = ParticipantFactory(
        camp=camp,
        first_name="=SUM(1,1)",
        last_name="+Muster",
        birth_date=date(2012, 5, 1),
        arrival_date=date(2026, 7, 1),
        departure_date=date(2026, 7, 4),
        postal_code="@12345",
        gender=Gender.FEMALE,
        attendance_tracking_enabled=True,
    )
    _mark_attendance(person=p, day=date(2026, 7, 1), is_present=True, comment="-HYPERLINK()")
    _mark_attendance(person=p, day=date(2026, 7, 2), is_present=True)
    _mark_attendance(person=p, day=date(2026, 7, 3), is_present=True)
    ChargeFactory(
        participant=p,
        kind=Charge.Kind.CAMP_FLAT,
        description="Teilnahmebeitrag",
        quantity=Decimal("1.00"),
        unit_price=Decimal("60.00"),
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=p,
        cost_center=Expense.CostCenter.LEADER_COMPENSATION,
        amount=Decimal("150.00"),
        description="@evil_formula",
        paid_on=date(2026, 7, 2),
    )
    Expense.objects.create(
        camp=camp,
        participant=p,
        category="Sonstiges",
        description="-excluded",
        amount=Decimal("25.00"),
        paid_on=date(2026, 7, 2),
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.NONE,
    )

    report = build_kjfp_report(camp)
    workbook = load_workbook(BytesIO(kjfp_workbook_bytes(report)), data_only=False)

    assert workbook.sheetnames == [
        "Übersicht & Nachweis",
        "Teilnahmeliste",
        "Belegliste",
        "Einnahmen",
        "Prüfprotokoll",
    ]

    overview = workbook["Übersicht & Nachweis"]
    overview_formulas = [
        str(cell.value)
        for row in overview.iter_rows()
        for cell in row
        if isinstance(cell.value, str) and cell.value.startswith("=")
    ]
    assert any(formula.startswith("=SUMIF(") for formula in overview_formulas)
    assert any(formula.startswith("=COUNTIF(") for formula in overview_formulas)
    assert any(formula.startswith("=SUM(") for formula in overview_formulas)
    assert any(formula.startswith("=ROUND(") for formula in overview_formulas)
    assert any(formula.startswith("=MAX(") for formula in overview_formulas)
    assert any(formula.startswith("=MIN(") for formula in overview_formulas)

    # User-controlled sheets must escape dangerous formula prefixes
    for sheet_name in ("Teilnahmeliste", "Belegliste", "Einnahmen"):
        sheet = workbook[sheet_name]
        string_values = [
            cell.value for row in sheet.iter_rows() for cell in row if isinstance(cell.value, str) and cell.value
        ]
        # Only explicit summary formulas (=SUM, =SUMIF, =COUNTIF) may start with '='
        for value in string_values:
            if value.startswith(("=SUM(", "=SUMIF(", "=COUNTIF(")):
                continue
            assert not value.startswith(UNSAFE_FORMULA_PREFIXES), (
                f"Unescaped formula-like cell in {sheet_name}: {value}"
            )

    participants_values = [
        cell.value for row in workbook["Teilnahmeliste"].iter_rows() for cell in row if isinstance(cell.value, str)
    ]
    assert any(v.startswith("'+Muster") for v in participants_values)
    assert any("'-HYPERLINK()" in v for v in participants_values)
    assert any(v == "'@12345" for v in participants_values)

    expenses_values = [
        cell.value for row in workbook["Belegliste"].iter_rows() for cell in row if isinstance(cell.value, str)
    ]
    assert "'@evil_formula" in expenses_values
    assert "'-excluded" in expenses_values

    # Empty camp with zero expenses still renders a valid workbook
    empty_camp = CampFactory(name="Leer", year=2026, starts_on=date(2026, 9, 1), ends_on=date(2026, 9, 3))
    empty_wb = load_workbook(BytesIO(kjfp_workbook_bytes(build_kjfp_report(empty_camp))), data_only=False)
    assert len(empty_wb.sheetnames) == 5


def test_kjfp_zip_bundle_contains_sanitized_receipts_and_handles_missing_or_unreadable_files(
    settings, tmp_path, monkeypatch
):
    from billing.kjfp import _build_archive_filename, _safe_basename

    settings.MEDIA_ROOT = tmp_path
    camp = CampFactory(
        name="Paket-Lager",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 5),
    )
    participant = ParticipantFactory(
        camp=camp,
        first_name="Mia",
        last_name="Beispiel",
        birth_date=date(2012, 5, 1),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
    )
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.MATERIALS,
        amount=Decimal("45.00"),
        description="Bastelzeug & Holz",
        paid_on=date(2026, 7, 2),
        receipt_name="bastelzeug.pdf",
        receipt_bytes=pdf_bytes,
    )
    missing_expense = _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.TRAVEL,
        amount=Decimal("90.00"),
        description="Fehlender Beleg auf Platte",
        paid_on=date(2026, 7, 3),
    )
    Expense.objects.filter(pk=missing_expense.pk).update(receipt="receipts/deleted_receipt.pdf")

    traversal_expense = _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.RENT_OTHER,
        amount=Decimal("30.00"),
        description="",
        paid_on=date(2026, 7, 4),
    )
    Expense.objects.filter(pk=traversal_expense.pk).update(receipt="../../etc/passwd")

    assert _safe_basename("../../etc/passwd") == "passwd"
    sanitized_archive = _build_archive_filename(
        receipt_number="B099",
        paid_date=date(2026, 7, 4),
        description="",
        receipt_basename=_safe_basename("../../etc/passwd"),
    )
    assert sanitized_archive == "belege/B099_2026-07-04_passwd"
    assert ".." not in sanitized_archive

    report = build_kjfp_report(camp)
    assert report.expenses[0].receipt_available is True
    assert report.expenses[0].archive_filename == "belege/B001_2026-07-02_bastelzeug-holz.pdf"
    assert Path(report.expenses[0].archive_filename).suffix == ".pdf"

    assert report.expenses[1].receipt_available is False
    assert report.expenses[2].receipt_available is False
    assert report.expenses[2].receipt_filename == "passwd"
    assert report.expenses[2].archive_filename == "belege/B003_2026-07-04_passwd"
    assert ".." not in report.expenses[2].archive_filename
    assert report.receipt_available_count == 1
    assert report.receipt_missing_count == 2

    archive_bytes = kjfp_bundle_bytes(report)
    with zipfile.ZipFile(BytesIO(archive_bytes), "r") as zf:
        names = set(zf.namelist())
        assert "kjfp-daten-2026.xlsx" in names
        assert "README.txt" in names
        assert all(".." not in name and not name.startswith("/") for name in names)
        assert report.expenses[0].archive_filename in names
        assert zf.read(report.expenses[0].archive_filename) == pdf_bytes
        readme = zf.read("README.txt").decode("utf-8")
        assert "B002" in readme
        assert "B003" in readme

        wb = load_workbook(BytesIO(zf.read("kjfp-daten-2026.xlsx")), data_only=False)
        assert len(wb.sheetnames) == 5

    # Simulate OSError when reading stored file during bundle generation -> never crashes
    def _failing_open(self, *args, **kwargs):
        raise OSError("Simulated storage I/O error")

    from django.core.files.storage import FileSystemStorage

    monkeypatch.setattr(FileSystemStorage, "open", _failing_open)
    resilient_bytes = kjfp_bundle_bytes(report)

    with zipfile.ZipFile(BytesIO(resilient_bytes), "r") as zf:
        readme_text = zf.read("README.txt").decode("utf-8")
        assert "README.txt" in zf.namelist()
        assert "kjfp-daten-2026.xlsx" in zf.namelist()
        assert "B001" in readme_text


def test_kjfp_views_permissions_and_downloads(client, kiosk_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    camp = CampFactory(
        name="Berechtigungen",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 5),
    )
    participant = ParticipantFactory(
        camp=camp,
        first_name="Mia",
        last_name="Beispiel",
        birth_date=date(2012, 5, 1),
        arrival_date=camp.starts_on,
        departure_date=camp.ends_on,
    )
    _create_approved_cost_center_expense(
        camp=camp,
        participant=participant,
        cost_center=Expense.CostCenter.MATERIALS,
        amount=Decimal("20.00"),
        description="Testbeleg",
        paid_on=date(2026, 7, 2),
        receipt_name="beleg.pdf",
        receipt_bytes=b"%PDF-1.4\n%%EOF\n",
    )

    route_names = ("camp-kjfp-export", "camp-kjfp-workbook", "camp-kjfp-bundle")
    urls = [reverse(name, args=[camp.pk]) for name in route_names]

    # Anonymous rejected
    for url in urls:
        resp = client.get(url)
        assert resp.status_code in (302, 403)

    # Ordinary user rejected
    client.force_login(UserFactory(username="ordinary-kjfp"))
    for url in urls:
        resp = client.get(url)
        assert resp.status_code in (302, 403)

    # Editor group rejected
    editor = UserFactory(username="editor-kjfp")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    for url in urls:
        resp = client.get(url)
        assert resp.status_code in (302, 403)

    # Kiosk session rejected
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    for url in urls:
        resp = kiosk_client.get(url)
        assert resp.status_code in (302, 403)

    # Admin group user allowed
    admin_user = UserFactory(username="app-admin-kjfp", is_staff=True)
    admin_user.groups.add(GroupFactory(name=ADMIN_GROUP))
    client.force_login(admin_user)
    overview_resp = client.get(urls[0])
    assert overview_resp.status_code == 200
    assert "KJFP-Export" in overview_resp.content.decode("utf-8")

    # Superuser allowed + exact download headers
    client.force_login(SuperUserFactory(username="super-kjfp"))
    wb_resp = client.get(urls[1])
    assert wb_resp.status_code == 200
    assert wb_resp["Content-Type"] == XLSX_CONTENT_TYPE
    assert wb_resp["Content-Disposition"] == 'attachment; filename="kjfp-daten-2026.xlsx"'

    zip_resp = client.get(urls[2])
    assert zip_resp.status_code == 200
    assert zip_resp["Content-Type"] == ZIP_CONTENT_TYPE
    assert zip_resp["Content-Disposition"] == 'attachment; filename="kjfp-paket-2026.zip"'


def test_participant_detail_pii_gate_and_profile_form_whitelist(client):
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 5))
    participant = ParticipantFactory(
        camp=camp,
        first_name="Mia",
        last_name="Beispiel",
        birth_date=date(2012, 5, 1),
        postal_code="46483",
        gender=Gender.FEMALE,
        kjfp_role="",
    )
    member = ParticipantFamilyMemberFactory(
        guardian=participant,
        first_name="Jonas",
        last_name="Beispiel",
        role=ParticipantFamilyMember.Role.CHILD,
        birth_date=date(2014, 6, 1),
        postal_code="46483",
        gender=Gender.MALE,
        kjfp_role=KjfpRole.INTERN,
    )

    editor = UserFactory(username="editor-pii")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    editor_html = client.get(reverse("participant-detail", args=[participant.pk])).content.decode("utf-8")
    assert "46483" not in editor_html
    assert "Weiblich (w)" not in editor_html
    assert "Männlich (m)" not in editor_html
    assert "Hospitant/in" in editor_html

    client.force_login(SuperUserFactory(username="admin-pii"))
    admin_html = client.get(reverse("participant-detail", args=[participant.pk])).content.decode("utf-8")
    assert "46483" in admin_html
    assert "Weiblich (w)" in admin_html
    assert "Männlich (m)" in admin_html
    assert "Hospitant/in" in admin_html

    # Profile form updates postal_code/gender and ignores kjfp_role
    p_form = ParticipantProfileForm(
        {
            "first_name": "Mia",
            "last_name": "Beispiel",
            "postal_code": " 54321 ",
            "gender": Gender.DIVERSE,
            "kjfp_role": KjfpRole.LEADER,
        },
        instance=participant,
    )
    assert p_form.is_valid(), p_form.errors
    p_form.save()
    participant.refresh_from_db()
    assert participant.postal_code == "54321"
    assert participant.gender == Gender.DIVERSE
    assert participant.kjfp_role == ""

    fm_form = ParticipantFamilyMemberProfileForm(
        {
            "first_name": "Jonas",
            "last_name": "Beispiel",
            "postal_code": " 98765 ",
            "gender": Gender.FEMALE,
            "kjfp_role": KjfpRole.LEADER,
        },
        instance=member,
    )
    assert fm_form.is_valid(), fm_form.errors
    fm_form.save()
    member.refresh_from_db()
    assert member.postal_code == "98765"
    assert member.gender == Gender.FEMALE
    assert member.kjfp_role == KjfpRole.INTERN


def test_importer_optional_kjfp_columns_csv_xlsx_template_and_rejections(monkeypatch):
    camp = CampFactory(year=2026)
    monkeypatch.setattr("billing.importers.timezone.localdate", lambda: date(2026, 7, 1))

    # 1. Valid CSV with optional KJFP columns
    csv_payload = (
        "Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz,Geburtsdatum,PLZ,Geschlecht,KJFP-Rolle\n"
        "Mia,Beispiel,01.08.2026,10.08.2026,1.0,1.0,15.05.2012,12345,w,\n"
        "Jonas,Muster,01.08.2026,10.08.2026,1.0,1.0,20.08.1995,54321,männlich,Leiter/in\n"
        "Alex,Diverse,01.08.2026,10.08.2026,1.0,1.0,01.03.2007,23456,divers,TN\n"
    ).encode()
    csv_rows = preview_participants(BytesIO(csv_payload), "teilnehmer.csv")
    assert all(row.valid for row in csv_rows), [row.errors for row in csv_rows]
    restored = rows_from_payload(rows_to_payload(csv_rows))
    save_participants(camp, restored)

    mia = Participant.objects.get(camp=camp, first_name="Mia", last_name="Beispiel")
    jonas = Participant.objects.get(camp=camp, first_name="Jonas", last_name="Muster")
    alex = Participant.objects.get(camp=camp, first_name="Alex", last_name="Diverse")
    assert (mia.birth_date, mia.postal_code, mia.gender, mia.kjfp_role) == (
        date(2012, 5, 15),
        "12345",
        Gender.FEMALE,
        "",
    )
    assert (jonas.birth_date, jonas.postal_code, jonas.gender, jonas.kjfp_role) == (
        date(1995, 8, 20),
        "54321",
        Gender.MALE,
        KjfpRole.LEADER,
    )
    assert (alex.birth_date, alex.postal_code, alex.gender, alex.kjfp_role) == (
        date(2007, 3, 1),
        "23456",
        Gender.DIVERSE,
        "",
    )

    # 2. Invalid rejections (gender, kjfp_role, postal_code length, future birth_date)
    bad_csv = (
        "Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz,Geburtsdatum,PLZ,Geschlecht,KJFP-Rolle\n"
        f"Bad,Fields,01.08.2026,10.08.2026,1.0,1.0,02.07.2026,{'1' * 21},x,Z\n"
    ).encode()
    bad_rows = preview_participants(BytesIO(bad_csv), "invalid.csv")
    assert bad_rows[0].valid is False
    error_text = " | ".join(bad_rows[0].errors)
    assert "Geburtsdatum" in error_text
    assert "PLZ" in error_text
    assert "Geschlecht" in error_text
    assert "KJFP-Rolle" in error_text

    # 3. Legacy file without new columns still succeeds
    legacy_csv = b"Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz\nLegacy,Ohne,01.08.2026,10.08.2026,1.0,1.0\n"
    legacy_rows = preview_participants(BytesIO(legacy_csv), "legacy.csv")
    assert legacy_rows[0].valid is True
    save_participants(camp, legacy_rows)
    legacy = Participant.objects.get(camp=camp, first_name="Legacy", last_name="Ohne")
    assert (legacy.birth_date, legacy.postal_code, legacy.gender, legacy.kjfp_role) == (None, "", "", "")

    # 4. XLSX import & template round-trip
    template_response = participant_import_template_response()
    template_wb = load_workbook(BytesIO(template_response.content))
    headers = [cell.value for cell in template_wb["Teilnehmer"][1]]
    for expected in ("Geburtsdatum", "PLZ", "Geschlecht", "KJFP-Rolle"):
        assert expected in headers
    template_rows = preview_participants(BytesIO(template_response.content), "vorlage.xlsx")
    assert template_rows and all(row.valid for row in template_rows)

    custom_wb = Workbook()
    ws = custom_wb.active
    ws.append(
        [
            "Vorname",
            "Nachname",
            "Anreise",
            "Abreise",
            "Hilfssatz",
            "Berufssatz",
            "Geburtsdatum",
            "PLZ",
            "Geschlecht",
            "KJFP-Rolle",
        ]
    )
    ws.append(["Clara", "Excel", "01.08.2026", "05.08.2026", 1.0, 1.0, date(2011, 4, 2), "46485", "w", "M"])
    xlsx_buf = BytesIO()
    custom_wb.save(xlsx_buf)
    xlsx_rows = preview_participants(BytesIO(xlsx_buf.getvalue()), "import.xlsx")
    assert xlsx_rows[0].valid is True
    assert xlsx_rows[0].data["kjfp_role"] == KjfpRole.STAFF
    assert xlsx_rows[0].data["postal_code"] == "46485"


def test_kjfp_report_query_count_is_bounded_regardless_of_population(django_assert_max_num_queries):
    camp = CampFactory(
        name="Querybudget-Lager",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 8),
    )
    PriceRuleFactory(camp=camp, kind=PriceRule.Kind.CAMP_FLAT, unit_price=Decimal("90.00"), is_default=True)
    for idx in range(20):
        participant = ParticipantFactory(
            camp=camp,
            first_name=f"TN{idx:02d}",
            last_name="Muster",
            birth_date=date(2011, 5, 1),
            arrival_date=date(2026, 7, 1),
            departure_date=date(2026, 7, 8),
            attendance_tracking_enabled=True,
        )
        member = ParticipantFamilyMemberFactory(
            guardian=participant,
            first_name=f"Kind{idx:02d}",
            last_name="Muster",
            role=ParticipantFamilyMember.Role.CHILD,
            birth_date=date(2015, 6, 1),
        )
        _mark_attendance(person=participant, day=date(2026, 7, 1), is_present=True)
        _mark_attendance(person=member, day=date(2026, 7, 2), is_present=True)
        ChargeFactory(participant=participant, kind=Charge.Kind.FOOD, unit_price=Decimal("12.00"))
        ChargeFactory(participant=participant, family_member=member, kind=Charge.Kind.OTHER, unit_price=Decimal("8.00"))
        DrinkEntryFactory(participant=participant, quantity=2, unit_price=Decimal("1.50"))
        _create_approved_cost_center_expense(
            camp=camp,
            participant=participant,
            cost_center=Expense.CostCenter.MATERIALS,
            amount=Decimal("15.00"),
            description=f"Ausgabe {idx}",
            paid_on=date(2026, 7, 2) + timedelta(days=idx % 5),
        )

    with django_assert_max_num_queries(15):
        report = build_kjfp_report(camp)

    assert report.total_people_count == 40
    assert len(report.expenses) == 20
