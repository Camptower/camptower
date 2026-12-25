"""Append synthetic activity once to the original, unedited staging roster."""

import os
from collections import Counter
from datetime import date, time, timedelta
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction
from django.db.models import Count, F, Sum
from django.db.models.expressions import RawSQL
from django.utils import timezone

from billing.management.commands._local_demo_roster import PERSONAS
from billing.management.commands.seed_staging_demo import (
    ACCOUNTS,
    PEOPLE,
    SEED_KEY,
    _require_database_label,
    _require_staging,
)
from billing.models import (
    AttendanceDay,
    Camp,
    CampConsentDefinitionVersion,
    Charge,
    ConsentGuardianContact,
    ConsentProfile,
    Expense,
    LocalSeedOwnership,
    MealSignup,
    Participant,
    ParticipantFamilyMember,
    ParticipantPin,
    Payment,
    PriceRule,
    Shift,
    ShiftAssignment,
)
from billing.services import create_settlement_run

EXTENSION_KEY = "staging-demo-v2"
EXPENSES = (
    (Expense.CostCenter.MATERIALS, "Demo · Bastelpapier und Klebeband", Decimal("8.40")),
    (Expense.CostCenter.FOOD_BREAKFAST, "Demo · Obst für das Frühstück", Decimal("16.50")),
)
SHIFTS = (("Materialausgabe", 15), ("Frühstücksdienst", 7), ("Abwasch", 9))


ACTIVE = "Staging Demo Sommerlager"
WINTER = "Staging Demo Winterlager"
PRE = "Staging Demo Herbstlager"
START_OFFSETS = {ACTIVE: -2, WINTER: -120, PRE: 45}
# New registrations recombine only fictional names, without copying database fields.
EXTRA = tuple((PEOPLE[i][0], PEOPLE[i + 7][1], 13 if i % 3 == 0 else 21 + i, "") for i in range(24))
DRINKS = ("Apfelschorle (0,5 l)", "Mineralwasser (0,5 l)", "Zitronenlimonade (0,33 l)")


def _bind_and_lock(database: str) -> None:
    host = os.environ.get("CAMPTOWER_STAGING_HOST")
    role = os.environ.get("CAMPTOWER_STAGING_ROLE")
    _require_database_label(database)
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), session_user, current_user")
        if (
            not host
            or not role
            or connection.connection.info.host != host
            or cursor.fetchone() != (database, role, role)
        ):
            raise CommandError("Staging-Verbindung stimmt nicht mit der Freigabe überein.")
        # Row locks alone cannot exclude concurrent inserts into otherwise empty activity tables.
        cursor.execute("SET LOCAL lock_timeout = '3s'")
        cursor.execute(
            """
            LOCK TABLE billing_camp, auth_user, billing_localseedownership, billing_participant,
              billing_charge, billing_payment, billing_mealsignup, billing_attendanceday,
              billing_shift, billing_shiftassignment, billing_customcostcenter,
              billing_settlement, billing_creditpayout,
              billing_drinkentry, billing_expense, billing_expenseallocation, billing_participantbookinglink,
              billing_mealorder, billing_mealbookingoverride, billing_pricerule, billing_settlementrun,
              billing_campconsentdefinitionversion, billing_consentprofile, billing_consentguardiancontact,
              billing_participantfamilymember, billing_participantpin, billing_campkioskaccess
            IN SHARE ROW EXCLUSIVE MODE
            """
        )


def _original_camps() -> tuple[list[Camp], str]:
    # v1 marks only the roots. PostgreSQL xmin identifies the transaction that wrote each
    # current row version. Refuse mixed or rewritten roots rather than adopting rows by name.
    markers = list(
        LocalSeedOwnership.objects.filter(seed_key=SEED_KEY)
        .annotate(xid=RawSQL("xmin::text", ()))
        .values_list("model_label", "object_id", "xid")
    )
    if len(markers) != 5 or len({xid for _, _, xid in markers}) != 1:
        raise CommandError("Keine eindeutige ursprüngliche Staging-Installation.")
    xid = markers[0][2]
    # A single-transaction restore can assign one xmin to unrelated rows.
    # The first owner must predate v1 and have independent provenance.
    owners = User.objects.filter(is_superuser=True).annotate(xid=RawSQL("xmin::text", ()))
    if not owners.filter(is_active=True).exists() or owners.filter(xid=xid).exists():
        raise CommandError("Keine unabhängig eingerichtete Staging-Verwaltung nachweisbar.")
    users = User.objects.filter(username__in=ACCOUNTS).annotate(xid=RawSQL("xmin::text", ())).filter(xid=xid)
    camp_ids = {pk for label, pk, _ in markers if label == Camp._meta.label_lower}
    user_ids = {pk for label, pk, _ in markers if label == User._meta.label_lower}
    if len(camp_ids) != 3 or len(user_ids) != 2 or user_ids != {str(user.pk) for user in users}:
        raise CommandError("Die ursprünglichen Lager oder Konten fehlen.")
    camps = [camp for camp in Camp.objects.all() if str(camp.pk) in camp_ids]
    if len(camps) != 3:
        raise CommandError("Unvollständige Staging-Installation.")
    return camps, xid


def _complete(camps: list[Camp]) -> bool:
    markers = set(LocalSeedOwnership.objects.filter(seed_key=EXTENSION_KEY).values_list("model_label", "object_id"))
    if not markers:
        return False
    applied = markers.intersection({(Camp._meta.label_lower, str(camp.pk)) for camp in camps})
    if not applied or markers != applied | {("staging.complete", str(len(applied)))}:
        raise CommandError("Widersprüchliche Besitzmarkierung für die Staging-Erweiterung.")
    return True


def _original(rows: Any, xid: str, expected: int) -> bool:
    versions = rows.order_by().annotate(xid=RawSQL("xmin::text", ())).values_list("xid", flat=True)
    return list(versions) == [xid] * expected


def _unused_pin_ids(ids: list[int]) -> set[int]:
    # The post_save signal uses get_or_create, so blank PIN records have their own
    # savepoint XIDs. Their owners must be v1 rows and the PIN state must be pristine.
    return set(
        ParticipantPin.objects.filter(
            participant_id__in=ids,
            pin_hash="",
            must_set_pin=True,
            failed_attempts=0,
            locked_until=None,
            changed_by=None,
        ).values_list("participant_id", flat=True)
    )


def _eligible(camp: Camp, xid: str, anchor: date) -> bool:
    # Each scenario is independently owned. Changes in one must never redirect activity to another.
    active = camp.name == ACTIVE
    if (
        camp.name not in START_OFFSETS
        or not _original(Camp.objects.filter(pk=camp.pk), xid, 1)
        or camp.is_active != active
        or camp.starts_on != anchor + timedelta(days=START_OFFSETS[camp.name])
        or camp.ends_on != camp.starts_on + timedelta(days=7)
        or (camp.name == PRE and not camp.is_pre_camp())
        or not _original(camp.price_rules.all(), xid, 2)
        or not _original(camp.consent_definitions.all(), xid, int(active))
        or camp.meal_orders.exists()
        or camp.meal_booking_overrides.exists()
        or camp.settlement_runs.exists()
        or camp.shifts.exists()
        or camp.expenses.exists()
        or camp.custom_cost_centers.exists()
    ):
        return False
    if active:
        existing = {
            (first.casefold(), last.casefold())
            for first, last in camp.participants.values_list("first_name", "last_name")
        }
        return not any((first.casefold(), last.casefold()) in existing for first, last, _, _ in EXTRA)
    if not _original(camp.participants.all(), xid, 4):
        return False
    ids = list(camp.participants.values_list("pk", flat=True))
    profiles = ConsentProfile.objects.filter(participant_id__in=ids)
    expected = 4 if camp.name == PRE else 0
    contacts = ConsentGuardianContact.objects.filter(profile_id__in=profiles)
    return (
        _original(profiles, xid, expected)
        and _original(contacts, xid, expected)
        and _unused_pin_ids(ids) == set(ids)
        and not camp.participants.filter(family_members__isnull=False).exists()
        and not hasattr(camp, "kiosk_access")
        and not any(
            camp.participants.filter(**{f"{relation}__isnull": False}).exists()
            for relation in (
                "charges",
                "payments",
                "attendance_days",
                "meal_signups",
                "settlements",
                "drink_entries",
                "credit_payouts",
                "expense_allocations",
                "sent_booking_links",
                "received_booking_links",
                "shift_assignments",
            )
        )
    )


def _roster(camp: Camp, start: date, xid: str) -> list[tuple[int, Participant]]:
    anchor = start + timedelta(days=2)
    people = list(
        camp.participants.annotate(xid=RawSQL("xmin::text", ()))
        .filter(
            xid=xid,
            status=Participant.Status.ACTIVE,
            arrival_date=start,
            departure_date=camp.ends_on,
            archived_at=None,
        )
        .exclude(settlements__isnull=False)
        .exclude(shift_assignments__isnull=False)
        .exclude(credit_payouts__isnull=False)
        .exclude(expenses__isnull=False)
        .exclude(expense_allocations__isnull=False)
        .exclude(drink_entries__isnull=False)
        .exclude(sent_booking_links__isnull=False)
        .exclude(received_booking_links__isnull=False)
        .order_by("pk")
    )
    # A missing original row is also an edit. Check both row versions and per-person
    # counts, including soft-deleted bookings, in one query per activity type.
    ids = [person.pk for person in people]
    changed = set(ids) - _unused_pin_ids(ids)
    counts = []
    for model in (Charge, Payment, MealSignup, AttendanceDay, ParticipantFamilyMember):
        owner = "guardian_id" if model is ParticipantFamilyMember else "participant_id"
        rows = (
            model.objects.filter(**{f"{owner}__in": ids})
            .order_by()
            .annotate(xid=RawSQL("xmin::text", ()))
            .values_list(owner, "xid")
        )
        changed.update(pk for pk, version in rows if version != xid)
        counts.append(Counter(pk for pk, _ in rows))

    roster = {(first, last): (index, age) for index, (first, last, age, _) in enumerate(PEOPLE)}
    eligible: list[tuple[int, Participant]] = []
    for person in people:
        identity = roster.get((person.first_name, person.last_name))
        if identity is None or person.pk in changed:
            continue
        index, age = identity
        if person.birth_date != anchor - timedelta(days=age * 365 + age // 4 + 7 * (index + 1)):
            continue
        family = int((person.first_name, person.last_name) == PERSONAS["AdultComplete"])
        expected = [1 + int(index % 2 == 0), int(index % 3 != 0), 1, 1, family]
        if [count[person.pk] for count in counts] == expected:
            eligible.append((index, person))
    return eligible


def _registrations(camp: Camp, start: date, anchor: date) -> list[tuple[int, Participant]]:
    # Keep the four existing archived identities out of the new settlement, and
    # use a school-age profile instead of the toddler for this historical group.
    indices = list(range(len(PEOPLE), len(PEOPLE) + (12 if camp.name == PRE else 24)))
    if camp.name == WINTER:
        indices.extend(i for i in range(4, 39) if i != 34)
    records: list[Participant] = []
    for index in indices:
        first, last, age, profile = (PEOPLE + EXTRA)[index]
        status = Participant.Status.ACTIVE
        if camp.name == WINTER:
            status = Participant.Status.SETTLED
        elif camp.name == PRE:
            status = Participant.Status.REGISTERED if len(records) < 6 else Participant.Status.PENDING_APPROVAL
        birth = anchor - timedelta(days=age * 365 + age // 4 + 7 * (index + 1))
        person = Participant(
            camp=camp,
            first_name=first,
            last_name=last,
            birth_date=birth,
            arrival_date=start,
            departure_date=camp.ends_on,
            booked_nights=7,
            status=status,
            attendance_tracking_enabled=camp.name != PRE,
            is_youth_group=profile == "youth",
            is_companion=profile == "companion",
        )
        person.is_child = (person.age_on(start) or 0) < 18
        records.append(person)
    # Skip participant post_save deliberately: no kiosk PIN identities for the new accounts.
    return list(zip(indices, Participant.objects.bulk_create(records), strict=True))


def _catalog(camp: Camp) -> None:
    PriceRule.objects.create(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=PriceRule.MealType.BREAKFAST,
        name="Frühstück mit Obst und Müsli",
        unit_price=Decimal("4.00"),
        is_default=False,
    )
    CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="demo_lagerordnung",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title="Demo · Lagerordnung",
        text="Ab 22 Uhr ist Nachtruhe. Wer den Platz verlässt, meldet sich bei der Lagerleitung ab.",
    )
    CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="demo_material",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Demo · Materialausleihe",
        text="Welche Ausrüstung wird für die Wanderung benötigt?",
        required=False,
        form_schema=[{"key": "material", "type": "textarea", "label": "Ausrüstung", "required": False}],
    )


def _append_activity(camp: Camp, start: date, people: list[tuple[int, Participant]]) -> None:
    winter = camp.name == WINTER
    days = 7 if winter else 3
    adults = [person for _, person in people if not person.is_child]
    for offset in range(days):
        name, hour = SHIFTS[offset % len(SHIFTS)]
        shift = Shift.objects.create(
            camp=camp,
            name=name,
            date=start + timedelta(days=offset),
            start_time=time(hour),
            end_time=time(hour + 1),
            required_slots=1 if winter else 2,
        )
        ShiftAssignment.objects.create(shift=shift, participant=adults[offset])

    charges: list[Charge] = []
    meals: list[MealSignup] = []
    payments: list[Payment] = []
    attendance: list[AttendanceDay] = []
    for index, person in people:
        if person.is_child:
            variant = MealSignup.Variant.VEGAN_CHILD if index % 4 == 0 else MealSignup.Variant.NORMAL_CHILD
        else:
            variant = MealSignup.Variant.VEGAN if index % 4 == 0 else MealSignup.Variant.NORMAL
        fee = Decimal("48.00" if person.is_child else "64.00")
        charges.append(
            Charge(
                participant=person,
                occurred_on=start,
                kind=Charge.Kind.CAMP_FLAT,
                description="Lagerpauschale (7 Nächte)",
                unit_price=fee,
            )
        )
        total = fee
        for offset in range(days):
            day = start + timedelta(days=offset)
            if winter or index >= len(PEOPLE) or offset < 2:
                attendance.append(AttendanceDay(participant=person, date=day, is_present=True))
            drink = Charge(
                participant=person,
                kiosk_booked_by=person if (person.age_on(start) or 0) >= 6 else None,
                occurred_on=day,
                kind=Charge.Kind.DRINK,
                description=DRINKS[(index + offset) % 3],
                unit_price=Decimal("1.50"),
                quantity=Decimal(2 if (index + offset) % 5 == 0 else 1),
            )
            charges.append(drink)
            subtotal = drink.total
            if offset in (1, 2):
                charges.append(
                    Charge(
                        participant=person,
                        occurred_on=day,
                        kind=Charge.Kind.FOOD,
                        description="Obstbecher" if offset == 1 else "Laugenbrezel",
                        unit_price=Decimal("2.00"),
                    )
                )
                subtotal += Decimal("2.00")
            for meal in (MealSignup.Meal.DINNER, MealSignup.Meal.BREAKFAST):
                breakfast = meal == MealSignup.Meal.BREAKFAST
                # Arrival dinner through departure breakfast. Active bookings stop at the v1 anchor.
                if breakfast and not winter and offset == 0:
                    continue
                meal_day = day + timedelta(days=1) if winter and breakfast else day
                food = Charge(
                    participant=person,
                    occurred_on=meal_day,
                    kind=Charge.Kind.FOOD,
                    description=str(meal.label),
                    unit_price=Decimal("4.00" if breakfast else "6.00"),
                )
                charges.append(food)
                subtotal += food.total
                meals.append(
                    MealSignup(participant=person, meal_date=meal_day, meal=meal, variant=variant, charge=food)
                )
            if not winter and offset == 2 and not person.is_child and index % 3 == 1:
                charges.append(
                    Charge(
                        participant=person,
                        occurred_on=day,
                        kind=Charge.Kind.DONATION,
                        description="Demo · Spende für die Lagerkasse",
                        unit_price=Decimal("3.00"),
                    )
                )
                subtotal += Decimal("3.00")
            total += subtotal
            if not winter and index % 3:
                amount = (subtotal + (fee if offset == 0 else Decimal(0))) / (index % 3)
                payments.append(Payment(participant=person, paid_on=day, method="Bar", amount=amount))
        if winter:
            payments.extend(
                (
                    Payment(participant=person, paid_on=start, method="Überweisung", amount=fee),
                    Payment(participant=person, paid_on=start + timedelta(days=7), method="Bar", amount=total - fee),
                )
            )
    AttendanceDay.objects.bulk_create(attendance)
    Charge.objects.bulk_create(charges)
    MealSignup.objects.bulk_create(meals)
    Payment.objects.bulk_create(payments)
    for cost_center, label, amount in EXPENSES:
        Expense.objects.create(
            camp=camp, category=cost_center.label, description=label, amount=amount, paid_on=start, reimbursable=False
        )


def _activity_summary(ids: list[int]) -> str:
    """Report only aggregate amounts for the unchanged demo accounts in this run."""
    charges = Charge.objects.filter(participant_id__in=ids, deleted_at=None).aggregate(
        count=Count("pk"), total=Sum(F("quantity") * F("unit_price"), default=Decimal(0))
    )
    payments = Payment.objects.filter(participant_id__in=ids, deleted_at=None).aggregate(
        count=Count("pk"), total=Sum("amount", default=Decimal(0))
    )
    due = charges["total"] - payments["total"]
    return (
        f"{charges['count']} Positionen, {payments['count']} Zahlungen, "
        f"{charges['total']:.2f} EUR gebucht, {payments['total']:.2f} EUR bezahlt, {due:.2f} EUR offen"
    )


class Command(BaseCommand):
    """Append activity once under a separate, connection-bound staging approval."""

    help = "Ergänzt die drei ursprünglichen Staging-Demolager einmalig um Buchungen, Dienste und Anmeldungen."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--confirm", help="Freigegebenen Staging-Datenbanknamen bestätigen.")

    def handle(self, *args: Any, **options: Any) -> None:
        database = _require_staging(options["confirm"], approval="extend-once")
        with transaction.atomic():
            _bind_and_lock(database)
            camps, xid = _original_camps()
            if _complete(camps):
                self.stdout.write("Staging-Erweiterung bereits angelegt. Keine Änderungen.")
                return
            today = timezone.localdate()
            applied = []
            summaries = []
            for camp in camps:
                anchor = timezone.localtime(camp.created_at).date()
                if not _eligible(camp, xid, anchor) or camp.starts_on is None:
                    continue
                if anchor > today:
                    raise CommandError("Der Buchungsstichtag liegt in der Zukunft.")
                start = camp.starts_on
                people = _roster(camp, start, xid) if camp.is_active else []
                label = camp.name.removeprefix("Staging Demo ")
                if camp.name == PRE:
                    summaries.append(f"{label} Vorher 4 Anmeldungen, 0 Anfragen")
                else:
                    summaries.append(f"{label} Vorher " + _activity_summary([person.pk for _, person in people]))
                people.extend(_registrations(camp, start, anchor))
                _catalog(camp)
                if camp.name == PRE:
                    summaries.append(f"{label} Nachher 10 Anmeldungen, 6 Anfragen, 0 Positionen, 0 Zahlungen")
                else:
                    _append_activity(camp, start, people)
                    summary = _activity_summary([person.pk for _, person in people])
                    if camp.name == WINTER:
                        run = create_settlement_run(camp, calculated_by=None)
                        if (
                            run.balance
                            or run.participant_count != 58
                            or run.settlements.count() != 58
                            or run.settlements.exclude(balance=0).exists()
                            or run.total_due != run.total_paid
                            or run.total_paid <= 0
                        ):
                            raise CommandError("Unvollständige Winterabrechnung.")
                    summaries.append(f"{label} Nachher " + summary)
                applied.append(
                    LocalSeedOwnership(
                        seed_key=EXTENSION_KEY, model_label=Camp._meta.label_lower, object_id=str(camp.pk)
                    )
                )
            if not applied:
                raise CommandError("Keine unveränderten Demolager vorhanden.")
            applied.append(
                LocalSeedOwnership(seed_key=EXTENSION_KEY, model_label="staging.complete", object_id=str(len(applied)))
            )
            LocalSeedOwnership.objects.bulk_create(applied)
        for summary in summaries:
            self.stdout.write(summary)
        self.stdout.write(self.style.SUCCESS(f"Staging-Erweiterung für {len(applied) - 1} Lager angelegt."))
