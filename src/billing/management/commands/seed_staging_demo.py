"""Insert a single synthetic dataset into an explicitly bound staging database."""

import os
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction
from django.utils import timezone

from billing.management.commands._local_demo_roster import PERSONAS, PRICE_LABELS, ROSTER
from billing.models import (
    AttendanceDay,
    Camp,
    CampConsentDefinitionVersion,
    CampKioskAccess,
    Charge,
    ConsentGuardianContact,
    ConsentProfile,
    KjfpRole,
    LocalSeedOwnership,
    MealSignup,
    Participant,
    ParticipantFamilyMember,
    Payment,
    PriceRule,
)
from billing.permissions import EDITOR_GROUP, HUEBERS_GROUP

SEED_KEY = "staging-demo-v1"
ACCOUNTS = {"staging-editor": EDITOR_GROUP, "staging-huebers": HUEBERS_GROUP}
PEOPLE = ROSTER + (
    (*PERSONAS["AdultComplete"], 39, ""),
    (*PERSONAS["ChildPartial"], 12, "child"),
    (*PERSONAS["InfantNoDob"], 2, "child"),
    (*PERSONAS["MissingDob"], 23, ""),
    (*PERSONAS["ArchivedSettled"], 31, ""),
    (*PERSONAS["FamilyChild"], 11, "child"),
    (*PERSONAS["FamilyCompanion"], 37, "companion"),
    (*PERSONAS["InactiveFamily"], 15, "registered"),
)
ROLES = {"lead": KjfpRole.LEADER, "staff": KjfpRole.STAFF, "observer": KjfpRole.INTERN}
STATUSES = {
    "registered": Participant.Status.REGISTERED,
    "pending": Participant.Status.PENDING_APPROVAL,
    "cancelled": Participant.Status.CANCELLED,
}


def _require_staging(confirmation: str | None, *, approval: str = "once") -> str:
    database = os.environ.get("CAMPTOWER_STAGING_DATABASE", "")
    parts = re.split("[-_]", database)
    if (
        settings.DEBUG
        or settings.LOCAL_TEST_INSTANCE
        or os.environ.get("CAMPTOWER_LOCAL_TEST_INSTANCE") == "1"
        or os.environ.get("CAMPTOWER_ENVIRONMENT") != "staging"
        or os.environ.get("UPDATE_ENVIRONMENT", "staging") != "staging"
        or os.environ.get("CAMPTOWER_ALLOW_STAGING_SEED") != approval
        or connection.vendor != "postgresql"
        or not re.fullmatch(r"[a-z0-9_-]+", database)
        or "staging" not in parts
        or {"prod", "production"}.intersection(parts)
        or database != connection.settings_dict["NAME"]
        or database != confirmation
    ):
        raise CommandError("Staging-Freigabe, Datenbankbindung oder Bestätigung fehlt oder ist ungültig.")
    return database


def _require_database_label(database: str) -> None:
    with connection.cursor() as cursor:
        # Read the database owner's label from the catalog. A session option or
        # a role default must not make an unmarked database eligible.
        cursor.execute(
            """
            SELECT d.datname
            FROM pg_catalog.pg_database AS d
            JOIN pg_catalog.pg_db_role_setting AS s ON s.setdatabase = d.oid
            WHERE d.datname = current_database() AND s.setrole = 0
              AND %s = ANY(s.setconfig)
            """,
            ["camptower.environment=staging"],
        )
        if cursor.fetchone() != (database,):
            raise CommandError(
                "Die Datenbank ist nicht als Staging markiert oder stimmt nicht mit der Freigabe überein."
            )


def _already_seeded(database: str) -> bool:
    _require_database_label(database)
    # An empty table has no rows to lock with select_for_update.
    # Exclude concurrent camp/account creation until commit.
    with connection.cursor() as cursor:
        cursor.execute("LOCK TABLE billing_camp, auth_user IN SHARE ROW EXCLUSIVE MODE")

    markers = LocalSeedOwnership.objects.filter(seed_key=SEED_KEY)
    if markers.exists():
        # Check only roots by ID. Renamed or edited records and deleted children are never repaired.
        for model, count in ((Camp, 3), (User, len(ACCOUNTS))):
            ids = set(markers.filter(model_label=model._meta.label_lower).values_list("object_id", flat=True))
            if len(ids) != count or not ids.issubset(map(str, model.objects.values_list("pk", flat=True))):
                raise CommandError("Unvollständige Staging-Daten. Keine Änderungen vorgenommen.")
        return True

    # Even disabled users would close the first-admin setup flow.
    if not User.objects.filter(is_active=True, is_superuser=True).exists():
        raise CommandError("Zuerst ein aktives Superuser-Konto über die Ersteinrichtung anlegen.")
    if Camp.objects.exists() or any(User.objects.filter(username__iexact=name).exists() for name in ACCOUNTS):
        raise CommandError("Lager oder reservierte Kontonamen bereits vorhanden. Keine Änderungen vorgenommen.")
    return False


def _account(username: str, group: str) -> User:
    user = User(username=username, is_active=False)
    user.set_unusable_password()
    user.save(force_insert=True)
    role, _ = Group.objects.get_or_create(name=group)
    user.groups.add(role)
    return user


def _camp(name: str, start: date, *, active: bool = False) -> Camp:
    return Camp(
        name=f"Staging Demo {name}",
        year=start.year,
        starts_on=start,
        ends_on=start + timedelta(days=7),
        is_active=active,
        meal_order_reminders_enabled=False,
        meal_participant_reminders_enabled=False,
    )


def _book(person: Participant, today: date, index: int, price: PriceRule, drink: PriceRule) -> None:
    AttendanceDay.objects.create(participant=person, date=today, is_present=True)
    variants = (
        (MealSignup.Variant.NORMAL_CHILD, MealSignup.Variant.VEGAN_CHILD)
        if person.is_child
        else (MealSignup.Variant.NORMAL, MealSignup.Variant.VEGAN)
    )
    MealSignup.objects.create(
        participant=person,
        meal_date=today + timedelta(days=1),
        meal=MealSignup.Meal.DINNER,
        variant=variants[1] if index % 4 == 0 else variants[0],
    )
    Charge.objects.create(
        participant=person,
        kind=Charge.Kind.OTHER,
        description=price.name,
        unit_price=price.unit_price,
        occurred_on=today,
    )
    total = price.unit_price
    if index % 2 == 0:
        quantity = Decimal(1 + index % 3)
        Charge.objects.create(
            participant=person,
            kiosk_booked_by=person,
            kind=Charge.Kind.DRINK,
            description=drink.name,
            unit_price=drink.unit_price,
            quantity=quantity,
            occurred_on=today,
        )
        total += drink.unit_price * quantity
    # Leave some balances open and some partially paid.
    if index % 3:
        Payment.objects.create(
            participant=person,
            paid_on=today,
            method="Bar",
            amount=total if index % 3 == 1 else total / 2,
        )


def _participants(camp: Camp, today: date) -> None:
    start = camp.starts_on
    assert start is not None
    price = PriceRule.objects.create(
        camp=camp, kind=PriceRule.Kind.OTHER, name=PRICE_LABELS["Seed other"], unit_price=Decimal("12.00")
    )
    drink = PriceRule.objects.create(
        camp=camp, kind=PriceRule.Kind.DRINK, name=PRICE_LABELS["Seed drink price"], unit_price=Decimal("1.50")
    )
    for index, (first, last, age, profile) in enumerate(PEOPLE if camp.is_active else ROSTER[:4]):
        status = STATUSES.get(profile, Participant.Status.ACTIVE)
        if camp.is_pre_camp(today):
            status = Participant.Status.REGISTERED
        elif camp.is_post_camp(today):
            status = Participant.Status.SETTLED
        person = Participant.objects.create(
            camp=camp,
            first_name=first,
            last_name=last,
            birth_date=today - timedelta(days=age * 365 + age // 4 + 7 * (index + 1)),
            arrival_date=start,
            departure_date=camp.ends_on,
            status=status,
            attendance_tracking_enabled=status == Participant.Status.ACTIVE,
            archived_at=timezone.now() if camp.is_post_camp(today) else None,
            is_child=age < 18,
            is_youth_group=profile == "youth",
            is_companion=profile == "companion",
            kjfp_role=ROLES.get(profile, ""),
        )
        if status == Participant.Status.ACTIVE:
            _book(person, today, index, price, drink)
        if person.is_child and status not in {Participant.Status.CANCELLED, Participant.Status.SETTLED}:
            ConsentGuardianContact.objects.create(
                profile=ConsentProfile.objects.create(participant=person),
                name=f"{'Alex' if index % 2 else 'Robin'} {last}",
                email=f"familie-{person.pk}@example.invalid",
            )
        if (first, last) == PERSONAS["AdultComplete"]:
            ParticipantFamilyMember.objects.create(
                guardian=person,
                role=ParticipantFamilyMember.Role.CHILD,
                first_name="Lea",
                last_name=last,
                birth_date=date(start.year - 8, 1, 1),
                arrival_date=start,
                departure_date=camp.ends_on,
            )


def _insert_demo(today: date) -> None:
    users = [_account(name, group) for name, group in ACCOUNTS.items()]
    # Bypass Camp.save(), which can deactivate an existing camp.
    camps = Camp.objects.bulk_create(
        [
            _camp("Sommerlager", today - timedelta(days=2), active=True),
            _camp("Herbstlager", today + timedelta(days=45)),
            _camp("Winterlager", today - timedelta(days=120)),
        ]
    )
    CampKioskAccess.objects.create(camp=camps[0])
    CampConsentDefinitionVersion.objects.create(
        camp=camps[0],
        key="staging_ausflug",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Demo: Teilnahme am Ausflug",
        text="Mein Kind darf am begleiteten Ausflug zum See teilnehmen.",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    for camp in camps:
        _participants(camp, today)
    LocalSeedOwnership.objects.bulk_create(
        [
            LocalSeedOwnership(seed_key=SEED_KEY, model_label=row._meta.label_lower, object_id=str(row.pk))
            for row in [*camps, *users]
        ]
    )


class Command(BaseCommand):
    """Create staging data once, refusing unbound databases and conflicts."""

    help = "Einmalig synthetische Demodaten in einer leeren Staging-Lagerverwaltung anlegen."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--confirm", help="Freigegebenen Staging-Datenbanknamen bestätigen.")

    def handle(self, *args: Any, **options: Any) -> None:
        database = _require_staging(options["confirm"])
        with transaction.atomic():
            if _already_seeded(database):
                self.stdout.write("Staging-Demodaten bereits angelegt. Keine Änderungen vorgenommen.")
                return
            _insert_demo(timezone.localdate())
        self.stdout.write(self.style.SUCCESS("Staging-Demodaten angelegt. Alle Demo-Zugänge sind deaktiviert."))
