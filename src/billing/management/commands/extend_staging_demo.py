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
    Charge,
    Expense,
    LocalSeedOwnership,
    MealSignup,
    Participant,
    Payment,
    Shift,
    ShiftAssignment,
)

EXTENSION_KEY = "staging-demo-v2"
EXPENSES = (
    (Expense.CostCenter.MATERIALS, "Demo · Bastelpapier und Klebeband", Decimal("8.40")),
    (Expense.CostCenter.FOOD_BREAKFAST, "Demo · Obst für das Frühstück", Decimal("16.50")),
)
SHIFTS = (("Materialausgabe", 15), ("Frühstücksdienst", 7), ("Abwasch", 9))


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
              billing_shift, billing_shiftassignment, billing_settlement, billing_creditpayout,
              billing_drinkentry, billing_expense, billing_expenseallocation, billing_participantbookinglink,
              billing_mealorder, billing_mealbookingoverride, billing_pricerule
            IN SHARE ROW EXCLUSIVE MODE
            """
        )


def _original_camp() -> tuple[Camp, str]:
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
    camps = list(Camp.objects.annotate(xid=RawSQL("xmin::text", ())).filter(xid=xid))
    roots = {(row._meta.label_lower, str(row.pk), xid) for row in [*camps, *users]}
    if len(camps) != 3 or roots != set(markers):
        raise CommandError("Die ursprünglichen Lager oder Konten wurden verändert.")
    active = [camp for camp in camps if camp.is_active and camp.name == "Staging Demo Sommerlager"]
    if len(active) != 1:
        raise CommandError("Das ursprüngliche aktive Lager fehlt.")
    return active[0], xid


def _roster(camp: Camp, start: date, xid: str) -> list[tuple[int, Participant]]:
    anchor = start + timedelta(days=2)
    if (
        camp.ends_on != start + timedelta(days=7)
        or camp.meal_orders.filter(meal_date__range=(start, anchor)).exists()
        or camp.meal_booking_overrides.filter(meal_date__range=(start, anchor)).exists()
        or camp.shifts.filter(date__range=(start, anchor), name__in=[name for name, _ in SHIFTS]).exists()
        or camp.price_rules.annotate(xid=RawSQL("xmin::text", ())).filter(xid=xid).count() != 2
        or camp.price_rules.count() != 2
        or camp.expenses.filter(description__in=[label for _, label, _ in EXPENSES]).exists()
    ):
        raise CommandError("Geänderte Lagerdaten, Preise, Essensbuchungen oder Dienste.")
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
    changed: set[int] = set()
    counts = []
    for model in (Charge, Payment, MealSignup, AttendanceDay):
        rows = (
            model.objects.filter(participant_id__in=ids)
            .order_by()
            .annotate(xid=RawSQL("xmin::text", ()))
            .values_list("participant_id", "xid")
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
        expected = [1 + int(index % 2 == 0), int(index % 3 != 0), 1, 1]
        if [count[person.pk] for count in counts] == expected:
            eligible.append((index, person))
    return eligible


def _append_activity(camp: Camp, start: date, people: list[tuple[int, Participant]]) -> None:
    adults = [person for _, person in people if not person.is_child]
    if len(adults) < len(SHIFTS):
        raise CommandError("Zu wenige unveränderte Demo-Konten für die Dienste.")

    charges: list[Charge] = []
    meals: list[MealSignup] = []
    payments: list[Payment] = []
    attendance: list[AttendanceDay] = []
    for offset, (name, hour) in enumerate(SHIFTS):
        day = start + timedelta(days=offset)
        shift = Shift.objects.create(
            camp=camp, name=name, date=day, start_time=time(hour), end_time=time(hour + 1), required_slots=2
        )
        ShiftAssignment.objects.create(shift=shift, participant=adults[offset])

        for index, person in people:
            if offset < 2:  # v1 already marked the third day present.
                attendance.append(AttendanceDay(participant=person, date=day, is_present=True))
            meal = MealSignup.Meal.DINNER if offset == 0 else MealSignup.Meal.BREAKFAST
            price = Decimal("6.00" if offset == 0 else "4.00")
            food = Charge(
                participant=person,
                occurred_on=day,
                kind=Charge.Kind.FOOD,
                description=meal.label,
                unit_price=price,
            )
            drink = Charge(
                participant=person,
                kiosk_booked_by=person,
                occurred_on=day,
                kind=Charge.Kind.DRINK,
                description="Apfelschorle (0,5 l)",
                unit_price=Decimal("1.50"),
                quantity=Decimal(2 if (index + offset) % 5 == 0 else 1),
            )
            charges.extend((food, drink))
            if person.is_child:
                variant = MealSignup.Variant.VEGAN_CHILD if index % 4 == 0 else MealSignup.Variant.NORMAL_CHILD
            else:
                variant = MealSignup.Variant.VEGAN if index % 4 == 0 else MealSignup.Variant.NORMAL
            meals.append(MealSignup(participant=person, meal_date=day, meal=meal, variant=variant, charge=food))
            # Only fully paid adult accounts get a voluntary contribution.
            subtotal = food.total + drink.total
            if offset == 2 and not person.is_child and index % 3 == 1:
                amount = Decimal("3.00")
                charges.append(
                    Charge(
                        participant=person,
                        occurred_on=day,
                        kind=Charge.Kind.DONATION,
                        description="Demo · Spende für die Lagerkasse",
                        unit_price=amount,
                    )
                )
                subtotal += amount
            # Mirror v1's three balance scenarios: unpaid, fully paid, half paid.
            if index % 3:
                payments.append(Payment(participant=person, paid_on=day, method="Bar", amount=subtotal / (index % 3)))
    AttendanceDay.objects.bulk_create(attendance)
    Charge.objects.bulk_create(charges)
    MealSignup.objects.bulk_create(meals)
    Payment.objects.bulk_create(payments)
    # Pending camp expenses only. No reimbursement, approval or personal allocation.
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

    help = "Ergänzt das ursprüngliche Staging-Demolager einmalig um synthetische Buchungen und Dienste."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--confirm", help="Freigegebenen Staging-Datenbanknamen bestätigen.")

    def handle(self, *args: Any, **options: Any) -> None:
        database = _require_staging(options["confirm"], approval="extend-once")
        with transaction.atomic():
            _bind_and_lock(database)
            camp, xid = _original_camp()
            markers = list(
                LocalSeedOwnership.objects.filter(seed_key=EXTENSION_KEY).values_list("model_label", "object_id")
            )
            if markers:
                if markers != [(Camp._meta.label_lower, str(camp.pk))]:
                    raise CommandError("Widersprüchliche Besitzmarkierung für die Staging-Erweiterung.")
                self.stdout.write("Staging-Erweiterung bereits angelegt. Keine Änderungen.")
                return
            if camp.starts_on is None:
                raise CommandError("Lagerbeginn fehlt.")
            people = _roster(camp, camp.starts_on, xid)
            ids = [person.pk for _, person in people]
            before = _activity_summary(ids)
            _append_activity(camp, camp.starts_on, people)
            after = _activity_summary(ids)
            LocalSeedOwnership.objects.create(
                seed_key=EXTENSION_KEY, model_label=Camp._meta.label_lower, object_id=str(camp.pk)
            )
        self.stdout.write(f"Vorher {before}")
        self.stdout.write(f"Nachher {after}")
        self.stdout.write(self.style.SUCCESS(f"Staging-Erweiterung für {len(people)} Demokonten angelegt."))
