from datetime import date, time, timedelta
from decimal import Decimal
from io import BytesIO
from time import sleep
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import Model
from django.utils import timezone
from reportlab.pdfgen.canvas import Canvas

from billing.management.commands._local_demo_roster import EXPENSE_DESCRIPTIONS, PERSONAS, PRICE_LABELS, ROSTER
from billing.models import (
    AttendanceDay,
    BookingAuditLog,
    Camp,
    CampAnnouncement,
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    CampKioskAccess,
    Charge,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentSubmission,
    Expense,
    ExpenseAllocation,
    FirstAdminBootstrapLock,
    KjfpRole,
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
    Payment,
    PriceRule,
    Settlement,
    SettlementRun,
    Shift,
    ShiftAssignment,
)
from billing.roles import ROLE_ADMIN, ROLE_EDITOR, ROLE_HUEBERS, set_user_role

User = get_user_model()

ACTIVE_CAMP_NAME = "Local Testlager Active"
PRE_CAMP_NAME = "Local Testlager Pre-Camp"
ARCHIVED_CAMP_NAME = "Local Testlager Archived"
FIXED_ACTIVE_CAMP_DAY = date(2026, 8, 21)
FIXED_PRE_CAMP_START = date(2027, 7, 1)
FIXED_ARCHIVED_CAMP_START = date(2025, 7, 1)

ADMIN_PASSWORD = "LocalAdmin-417-Only!"
EDITOR_PASSWORD = "LocalEditor-417-Only!"
HUEBERS_PASSWORD = "LocalHuebers-417-Only!"
INACTIVE_PASSWORD = "LocalInactive-417-Only!"
SHARED_KIOSK_PIN = "864208"
SEED_LOCK_RETRY_DELAYS = (0.05, 0.15, 0.35, 0.75, 1.5, 2.5, 4.0, 5.0)
SEED_KEY = "local-test-v1"
CONSENT_DEMO_SEED_KEY = "local-test-consent-v1"
VISUAL_DEMO_YEAR = FIXED_ACTIVE_CAMP_DAY.year
VISUAL_DEMO_CAMP = "Demo: Buchung und Positionsauswertung"
VISUAL_DEMO_PASSWORD = "LocalDemo-417-Only!"


def _mark_owned(instance: Model) -> None:
    LocalSeedOwnership.objects.get_or_create(
        seed_key=SEED_KEY, model_label=instance._meta.label_lower, object_id=str(instance.pk)
    )


def _require_owned(instance: Model) -> None:
    if not LocalSeedOwnership.objects.filter(
        seed_key=SEED_KEY, model_label=instance._meta.label_lower, object_id=str(instance.pk)
    ).exists():
        raise CommandError(f"Seed-Konflikt bei {instance._meta.label_lower}: nicht als Seed-eigen markiert.")


def _owned_row[SeedModel: Model](
    model: type[SeedModel],
    *,
    defaults: dict[str, Any] | None = None,
    update: bool = True,
    **lookup: Any,
) -> tuple[SeedModel, bool]:
    """Write only explicitly owned rows under the seed transaction's lock.

    Existing unmarked or ambiguous lookup matches abort the entire transaction.
    Defaults apply to new rows, and to existing rows only when update is true.
    Signal-created PINs are claimed only when absent before this owned write.
    """
    matches = list(model._default_manager.select_for_update().filter(**lookup)[:2])
    if len(matches) > 1:
        raise CommandError(f"Mehrdeutiger Seed-Schlüssel bei {model._meta.label_lower}.")
    instance = matches[0] if matches else None
    if instance is not None:
        _require_owned(instance)
    pin_model: Any = None
    pin_lookup: dict[str, Any] = {}
    if model is Participant:
        pin_model, pin_lookup = ParticipantPin, {"participant_id": instance.pk if instance else None}
    elif model is ParticipantFamilyMember:
        pin_model, pin_lookup = ParticipantFamilyMemberPin, {"family_member_id": instance.pk if instance else None}
    previous_pin = pin_model.objects.filter(**pin_lookup).first() if pin_model and instance else None
    if previous_pin is not None:
        _require_owned(previous_pin)
    if instance is not None:
        if update:
            for field, value in (defaults or {}).items():
                setattr(instance, field, value)
            instance.save()
    else:
        instance = model._default_manager.create(**{**lookup, **(defaults or {})})
        _mark_owned(instance)
    if pin_model and previous_pin is None:
        key = next(iter(pin_lookup))
        pin = pin_model.objects.filter(**{key: instance.pk}).first()
        if pin is not None:
            _mark_owned(pin)
    return instance, not matches


class Command(BaseCommand):
    """Create the deterministic, synthetic local development data set."""

    consent_demo = False
    visual_demo = False
    realistic_demo = False
    active_day = FIXED_ACTIVE_CAMP_DAY
    help = "Seedet eine idempotente, synthetische lokale Testdatenbank."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--consent-demo", action="store_true", help="Zusätzliche lokale Demo für Lagerunterlagen.")
        parser.add_argument(
            "--visual-demo", action="store_true", help="Zusätzliche Szenarien für die lokale Testinstanz."
        )
        parser.add_argument("--realistic-demo", action="store_true", help="Lesbare Beispiele für die lokale Demo.")
        calendar = parser.add_mutually_exclusive_group()
        calendar.add_argument(
            "--active-today", action="store_true", help="Demolager auf den heutigen lokalen Tag legen."
        )
        calendar.add_argument(
            "--active-on", type=date.fromisoformat, help="Demolager auf ein ISO-Datum legen (JJJJ-MM-TT)."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        self.visual_demo = bool(options.get("visual_demo"))
        self.consent_demo = bool(options.get("consent_demo")) or self.visual_demo
        self.realistic_demo = bool(options.get("realistic_demo"))
        if self.realistic_demo and (not settings.DEBUG or connection.vendor != "sqlite"):
            raise CommandError("Die Personen-Demo ist nur für lokale SQLite-Testinstanzen mit DEBUG vorgesehen.")
        if self.consent_demo and (not settings.DEBUG or connection.vendor != "sqlite"):
            raise CommandError("Die Unterlagen-Demo ist nur für lokale SQLite-Testinstanzen mit DEBUG vorgesehen.")
        self.active_day = FIXED_ACTIVE_CAMP_DAY
        self.rolling_calendar = bool(options.get("active_today") or options.get("active_on"))
        if self.rolling_calendar:
            if not settings.DEBUG or connection.vendor != "sqlite":
                raise CommandError(
                    "Das relative Demolager ist nur für lokale SQLite-Testinstanzen mit DEBUG vorgesehen."
                )
            self.active_day = options.get("active_on") or timezone.localdate()
        for _attempt, delay in enumerate((*SEED_LOCK_RETRY_DELAYS, None)):
            try:
                self._seed_once()
                break
            except OperationalError as error:
                if not self._is_retryable_lock_error(error) or delay is None:
                    if self._is_retryable_lock_error(error):
                        raise CommandError("Die lokale Testdatenbank war zu lange gesperrt.") from error
                    raise
                sleep(delay)
        else:  # pragma: no cover - the loop always either breaks or raises
            raise CommandError("Lokale Testdaten konnten nicht erzeugt werden.")

        self.stdout.write(self.style.SUCCESS("Lokale Testdaten wurden idempotent aktualisiert."))

    def _seed_once(self) -> None:
        with transaction.atomic():
            self._acquire_seed_lock()
            users = self._seed_users()
            camps = self._seed_camps()
            self._seed_kiosk_access(camps[ACTIVE_CAMP_NAME], users["admin"])
            participants = self._seed_participants(camps[ACTIVE_CAMP_NAME], camps[ARCHIVED_CAMP_NAME], users["admin"])
            self._seed_family(participants)
            self._seed_attendance(camps[ACTIVE_CAMP_NAME], participants)
            self._seed_meals(camps[ACTIVE_CAMP_NAME], participants, users["admin"])
            self._seed_financials(camps[ACTIVE_CAMP_NAME], participants, users["admin"])
            if self.consent_demo:
                self._seed_consent_demo(users["admin"])
            if self.visual_demo:
                self._seed_visual_demo(camps, users["admin"])
            if self.realistic_demo:
                camp = camps[ACTIVE_CAMP_NAME]
                people = self._seed_realistic_examples(camp, participants["adult"])
                if settings.LOCAL_TEST_INSTANCE:
                    from billing.management.commands._local_demo_tariffs import seed_local_tariffs

                    seed_local_tariffs(
                        camp, people, fresh_camp=self.fresh_active_camp, seed_key=SEED_KEY, admin=users["admin"]
                    )

    @staticmethod
    def _seed_consent_demo(admin: Any) -> None:
        """Create worked examples once, without replaying local operator edits."""
        if (admin.first_name, admin.last_name) == ("Local", "Admin"):
            admin.first_name = "Adam"
            admin.save(update_fields=["first_name"])

        if LocalSeedOwnership.objects.filter(
            seed_key=CONSENT_DEMO_SEED_KEY, model_label=Camp._meta.label_lower
        ).exists():
            return

        camp, created = _owned_row(
            Camp,
            name="Demo: Lagerregeln und Unterlagen",
            year=2027,
            defaults={"starts_on": date(2027, 7, 10), "ends_on": date(2027, 7, 18), "is_active": False},
            update=False,
        )
        if not created:
            raise CommandError("Mehrdeutige Ausgangslage für die lokale Unterlagen-Demo.")
        _owned_row(CampFeatureOverride, camp=camp, feature_id="consent", defaults={"enabled": True})
        now = timezone.now()
        profiles = {}
        for first_name, last_name, birth_year in (
            ("Lea", "Vater", 2012),
            ("Tina", "Teilnahme", 2001),
            ("Oskar", "Offen", 2000),
        ):
            participant, _ = _owned_row(
                Participant,
                camp=camp,
                first_name=first_name,
                last_name=last_name,
                defaults={
                    "email": f"{first_name.lower()}.{last_name.lower()}@example.test",
                    "birth_date": date(birth_year, 6, 10),
                    "is_child": birth_year == 2012,
                    "status": Participant.Status.ACTIVE,
                    "arrival_date": camp.starts_on,
                    "departure_date": camp.ends_on,
                },
                update=False,
            )
            profiles[first_name], _ = _owned_row(ConsentProfile, participant=participant, update=False)
        guardian, _ = _owned_row(
            ConsentGuardianContact,
            profile=profiles["Lea"],
            email="viktor.vater@example.test",
            defaults={
                "name": "Viktor Vater",
                "status": ConsentGuardianContact.Status.VERIFIED,
                "verification_basis": "Synthetischer Prüfvermerk für die lokale Demo. Keine echte Vertretungsprüfung.",
                "verified_by": admin,
                "verified_at": now,
            },
            update=False,
        )
        definition_model = CampConsentDefinitionVersion
        rule, _ = _owned_row(
            definition_model,
            camp=camp,
            key="demo-lagerregeln",
            version=1,
            defaults={
                "kind": definition_model.Kind.RULE,
                "title": "Lagerregeln: Treffpunkte und Nachtruhe",
                "text": "Melde dich bei der Lagerleitung an. Ab 22 Uhr gilt Nachtruhe. "
                "Der Sammelpunkt ist am Vereinsheim.",
            },
            update=False,
        )
        rule.publish()
        guardian_form, _ = _owned_row(
            definition_model,
            camp=camp,
            key="demo-ausflug",
            version=1,
            defaults={
                "kind": definition_model.Kind.DECLARATION,
                "title": "Einverständnis für den Ausflug",
                "text": "Beispiel für die Zustimmung einer vertretungsberechtigten Person.",
                "target_group": definition_model.TargetGroup.MINORS,
                "declarant_role": definition_model.DeclarantRole.GUARDIAN,
                "form_schema": [
                    {"key": "ausflug", "type": "checkbox", "label": "Ich stimme der Teilnahme zu.", "required": True}
                ],
            },
            update=False,
        )
        guardian_form.publish()
        _owned_row(
            definition_model,
            camp=camp,
            key="demo-material",
            version=1,
            defaults={
                "kind": definition_model.Kind.DECLARATION,
                "title": "Materialbedarf (Entwurf)",
                "text": "Beispiel für eine noch nicht veröffentlichte Online-Erklärung.",
                "required": False,
                "form_schema": [
                    {"key": "bedarf", "type": "textarea", "label": "Welches Material brauchst du?", "required": False}
                ],
            },
            update=False,
        )

        for name, status in [("Tina", ConsentSubmission.Status.APPROVED), ("Lea", ConsentSubmission.Status.REJECTED)]:
            _owned_row(
                ConsentSubmission,
                profile=profiles[name],
                definition=rule,
                revision=1,
                defaults={
                    "status": status,
                    "reviewed_by": admin,
                    "reviewed_at": now,
                    "rejection_reason": "Die Bestätigung bitte noch einmal vollständig ausfüllen."
                    if status == ConsentSubmission.Status.REJECTED
                    else "",
                    "signature_strokes": [[[10, 20], [30, 40]]],
                },
                update=False,
            )
        _owned_row(
            ConsentSubmission,
            profile=profiles["Lea"],
            definition=guardian_form,
            revision=1,
            defaults={"guardian_contact": guardian, "answers": {"ausflug": True}},
            update=False,
        )
        LocalSeedOwnership.objects.create(
            seed_key=CONSENT_DEMO_SEED_KEY, model_label=camp._meta.label_lower, object_id=str(camp.pk)
        )

    def _seed_visual_demo(self, camps: dict[str, Camp], admin: Any) -> None:
        """Populate worked scenarios without taking over the default kiosk camp."""
        lead = self._user("local-lead", "leitung@example.test", VISUAL_DEMO_PASSWORD, "Lina", "Leitung", True, True)
        set_user_role(lead, ROLE_ADMIN, preserve_existing_permissions=True)
        self._user("local-visitor", "gast@example.test", VISUAL_DEMO_PASSWORD, "Gerd", "Gast", False, True)

        today = timezone.localdate()
        worked, _created = _owned_row(
            Camp,
            name=VISUAL_DEMO_CAMP,
            year=VISUAL_DEMO_YEAR,
            defaults={
                "starts_on": today - timedelta(days=2),
                "ends_on": today + timedelta(days=6),
                "is_active": False,
                "shift_ratio_per_night": Decimal("0.3000"),
            },
            update=False,
        )
        consent = Camp.objects.get(name="Demo: Lagerregeln und Unterlagen", year=2027)
        _require_owned(consent)
        self._seed_visual_rule_pdf(consent, admin)
        maintenance, _created = _owned_row(
            Camp,
            name="Demo: Kiosk in Wartung",
            year=VISUAL_DEMO_YEAR,
            defaults={
                "starts_on": worked.starts_on,
                "ends_on": worked.ends_on,
                "is_active": False,
                "kiosk_maintenance_enabled": True,
                "kiosk_maintenance_message": "Lokale Demo: Die Abrechnung wird vorbereitet.",
            },
            update=False,
        )
        empty, _created = _owned_row(
            Camp,
            name="Demo: Leeres Lager mit wenigen Funktionen",
            year=VISUAL_DEMO_YEAR,
            defaults={"is_active": False, "starts_on": worked.starts_on},
            update=False,
        )
        pre_camp = camps[PRE_CAMP_NAME]
        for camp in (worked, consent, maintenance, pre_camp):
            self._seed_kiosk_access(camp, admin)
        for camp in (pre_camp, empty):
            for feature in ("drinks", "shifts", "expenses"):
                _owned_row(
                    CampFeatureOverride, camp=camp, feature_id=feature, defaults={"enabled": False}, update=False
                )

        people = (
            (
                worked,
                (
                    ("Mira", "Morgen"),
                    ("Jonas", "Wiesen"),
                    ("Amir", "Silber"),
                    ("Elif", "Grün"),
                    ("Lotte", "Seebach"),
                    ("Noa", "Kiesel"),
                    ("Robin", "Feld"),
                    ("Fatima", "Abendrot"),
                    ("Felix", "Tann"),
                    ("Nele", "Nord"),
                    ("Sofia", "Hafen"),
                    ("Amin", "Brücke"),
                    ("Ida", "Kranich"),
                    ("Emil", "Fluss"),
                    ("Lio", "Ort"),
                    ("Juna", "Pfad"),
                    ("Maximilian-Alexander", "Sonnenberg-Westerhagen-Rheinaue"),
                    ("Emma", "Stern"),
                ),
            ),
            (
                consent,
                (
                    ("Paul", "Vater"),
                    ("Maja", "Ried"),
                    ("Luca", "Ried"),
                    ("Romy", "Platz"),
                    ("Theo", "Linde"),
                    ("Pia", "Bahn"),
                    ("Mara", "Hain"),
                    ("Ayla", "Ufer"),
                    ("Olaf", "Birke"),
                    ("Lina", "Eiche"),
                    ("Mila", "Sand"),
                    ("Joel", "Moos"),
                ),
            ),
            (
                pre_camp,
                (
                    ("Selma", "Bach"),
                    ("Niko", "Tor"),
                    ("Vera", "Mühle"),
                    ("Juri", "Berg"),
                    ("Hanna", "Quell"),
                    ("Tim", "Regen"),
                ),
            ),
            (
                camps[ARCHIVED_CAMP_NAME],
                (
                    ("Mona", "West"),
                    ("Ivo", "Aue"),
                    ("Jana", "Ost"),
                    ("Finn", "Kern"),
                    ("Ada", "Tal"),
                ),
            ),
        )
        contacts = {
            ("Paul", "Vater"): (("Viktor Vater", "viktor.vater@example.test"),),
            ("Maja", "Ried"): (("Nora Ried", "nora.ried@example.test"), ("David Wald", "david.wald@example.test")),
            ("Luca", "Ried"): (("Nora Ried", "nora.ried@example.test"),),
        }
        meal_day = timezone.localdate(worked.created_at)
        for camp, names in people:
            for index, (first, last) in enumerate(names):
                minor = (first, last) in contacts or camp == consent and index < 6
                status = (
                    Participant.Status.SETTLED
                    if camp == camps[ARCHIVED_CAMP_NAME]
                    else Participant.Status.PENDING_APPROVAL
                    if camp == pre_camp and index == 0
                    else Participant.Status.ACTIVE
                )
                participant, _created = _owned_row(
                    Participant,
                    camp=camp,
                    first_name=first,
                    last_name=last,
                    defaults={
                        "email": f"demo-{camp.pk}-{index + 1}@example.test",
                        "birth_date": date(2013 if minor else 1990 + index % 8, 4, 12),
                        "is_child": minor,
                        "arrival_date": camp.starts_on,
                        "departure_date": camp.ends_on,
                        "status": status,
                    },
                    update=False,
                )
                if camp == consent:
                    self._seed_visual_contacts(participant, contacts.get((first, last), ()), admin)
                if camp == worked:
                    self._seed_visual_bookings(participant, meal_day, index)
                if (first, last) in {
                    ("Mira", "Morgen"),
                    ("Maximilian-Alexander", "Sonnenberg-Westerhagen-Rheinaue"),
                    ("Paul", "Vater"),
                }:
                    pin, created = _owned_row(ParticipantPin, participant=participant, update=False)
                    if created or pin.must_set_pin:
                        pin.set_pin("2468", changed_by=admin)
                        pin.save()

        for name, price in (
            ("Apfelschorle", "1.50"),
            ("Wasser 0,5 l", "1.00"),
            ("Kaffee", "1.20"),
            ("Traubensaft", "2.00"),
        ):
            _owned_row(
                PriceRule,
                camp=worked,
                name=name,
                defaults={"kind": PriceRule.Kind.DRINK, "unit_price": Decimal(price)},
                update=False,
            )
        for index, name in enumerate(("Startleitung", "Küchendienst", "Platzdienst")):
            _owned_row(
                Shift,
                camp=worked,
                name=name,
                date=meal_day + timedelta(days=index),
                defaults={"start_time": time(10), "end_time": time(13), "required_slots": 2},
                update=False,
            )

    @staticmethod
    def _seed_visual_rule_pdf(camp: Camp, admin: Any) -> None:
        output = BytesIO()
        document = Canvas(output, invariant=True)
        document.drawString(40, 740, "CampTower - Synthetische Lagerordnung")
        document.drawString(40, 716, "Sammelpunkt am Vereinsheim. Nachtruhe ab 22 Uhr.")
        document.save()
        definition, created = _owned_row(
            CampConsentDefinitionVersion,
            camp=camp,
            key="demo-pdf-lagerordnung",
            version=1,
            defaults={
                "kind": CampConsentDefinitionVersion.Kind.RULE,
                "title": "Synthetische Lagerordnung als PDF",
                "pdf_data": output.getvalue(),
            },
            update=False,
        )
        if created:
            definition.publish()
        tina = ConsentProfile.objects.get(participant__camp=camp, participant__first_name="Tina")
        _require_owned(tina)
        _owned_row(
            ConsentSubmission,
            profile=tina,
            definition=definition,
            revision=1,
            update=False,
            defaults={
                "status": ConsentSubmission.Status.APPROVED,
                "reviewed_at": timezone.now(),
                "reviewed_by": admin,
                "signature_strokes": [[[14, 20], [36, 44]]],
            },
        )
        rejected = ConsentSubmission.objects.filter(
            profile__participant__camp=camp,
            profile__participant__first_name="Lea",
            definition__key="demo-lagerregeln",
            revision=1,
            status=ConsentSubmission.Status.REJECTED,
        ).first()
        if rejected:
            _require_owned(rejected)
            _owned_row(
                ConsentSubmission,
                profile=rejected.profile,
                definition=rejected.definition,
                revision=2,
                update=False,
                defaults={"signature_strokes": [[[12, 21], [33, 45]]]},
            )

    @staticmethod
    def _seed_visual_contacts(participant: Participant, contacts: tuple[tuple[str, str], ...], admin: Any) -> None:
        profile, _created = _owned_row(ConsentProfile, participant=participant, update=False)
        for index, (name, email) in enumerate(contacts):
            verified = index == 0
            _owned_row(
                ConsentGuardianContact,
                profile=profile,
                email=email,
                update=False,
                defaults={
                    "name": name,
                    "status": ConsentGuardianContact.Status.VERIFIED
                    if verified
                    else ConsentGuardianContact.Status.PENDING,
                    "verification_basis": "Synthetischer lokaler Prüfvermerk." if verified else "",
                    "verified_by": admin if verified else None,
                    "verified_at": timezone.now() if verified else None,
                },
            )

    @staticmethod
    def _mark_demo_kiosk_sale(charge: Charge) -> None:
        """Backfill the actor only on owned demo sales, preserving existing attributions."""
        if charge.kind in {Charge.Kind.DRINK, Charge.Kind.FOOD} and charge.kiosk_booked_by_id is None:
            charge.kiosk_booked_by_id = charge.participant_id
            charge.save(update_fields=["kiosk_booked_by"])

    @staticmethod
    def _seed_visual_bookings(participant: Participant, meal_day: date, index: int) -> None:
        for kind, description, unit_price, quantity in (
            (Charge.Kind.DRINK, "Apfelschorle", "1.50", 1 + index % 3),
            (Charge.Kind.DRINK, "Wasser 0,5 l", "1.00", 1),
            (Charge.Kind.FOOD, "Abendessen · warmes Buffet", "8.50", 1),
        ):
            charge, _created = _owned_row(
                Charge,
                participant=participant,
                kind=kind,
                description=description,
                update=False,
                defaults={"quantity": Decimal(quantity), "unit_price": Decimal(unit_price), "occurred_on": meal_day},
            )
            Command._mark_demo_kiosk_sale(charge)
        for meal in (MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER):
            _owned_row(
                MealSignup,
                participant=participant,
                meal_date=meal_day,
                meal=meal,
                update=False,
                defaults={"variant": MealSignup.Variant.NORMAL if index % 3 else MealSignup.Variant.VEGAN},
            )

    @staticmethod
    def _acquire_seed_lock() -> None:
        lock, _created = FirstAdminBootstrapLock.objects.get_or_create(pk=1)
        FirstAdminBootstrapLock.objects.filter(pk=lock.pk).update(id=lock.pk)
        FirstAdminBootstrapLock.objects.select_for_update().get(pk=1)

    @staticmethod
    def _is_retryable_lock_error(error: OperationalError) -> bool:
        message = str(error).lower()
        return any(
            marker in message
            for marker in (
                "database is locked",
                "database table is locked",
                "could not obtain lock",
                "lock not available",
            )
        )

    def _seed_users(self) -> dict[str, Any]:
        users = {
            "admin": self._user(
                "local-admin", "local-admin@example.test", ADMIN_PASSWORD, "Local", "Admin", True, True
            ),
            "editor": self._user(
                "local-editor", "local-editor@example.test", EDITOR_PASSWORD, "Local", "Editor", False, True
            ),
            "huebers": self._user(
                "local-huebers", "local-huebers@example.test", HUEBERS_PASSWORD, "Local", "Huebers", False, True
            ),
            "inactive": self._user(
                "local-inactive", "local-inactive@example.test", INACTIVE_PASSWORD, "Local", "Inactive", False, False
            ),
        }
        if self.realistic_demo:
            for role, name in (("editor", "Eva Einsatz"), ("huebers", "Hanna Hübers"), ("inactive", "Ivo Inaktiv")):
                user = users[role]
                user.first_name, user.last_name = name.split(" ", 1)
                user.save(update_fields=["first_name", "last_name"])
        set_user_role(users["admin"], ROLE_ADMIN, preserve_existing_permissions=True)
        users["admin"].is_superuser = True
        users["admin"].is_active = True
        users["admin"].save(update_fields=["is_superuser", "is_active"])
        set_user_role(users["editor"], ROLE_EDITOR, preserve_existing_permissions=True)
        set_user_role(users["huebers"], ROLE_HUEBERS, preserve_existing_permissions=True)
        set_user_role(users["inactive"], ROLE_EDITOR, preserve_existing_permissions=True)
        users["inactive"].is_active = False
        users["inactive"].save(update_fields=["is_active"])
        return users

    @staticmethod
    def _user(
        username: str,
        email: str,
        password: str,
        first_name: str,
        last_name: str,
        is_staff: bool,
        is_active: bool,
    ) -> Any:
        user, created = _owned_row(User, username=username, update=False)
        if created or not check_password(password, user.password):
            user.set_password(password)

        user.email = email
        if created or username != "local-admin":
            user.first_name = first_name
            user.last_name = last_name
        user.is_staff = is_staff
        user.is_active = is_active
        user.save()
        return user

    def _day(self, offset: int) -> date:
        return self.active_day + timedelta(days=offset)

    def _billing_day(self) -> date:
        return self._day(0 if self.rolling_calendar else 1)

    def _seed_camps(self) -> dict[str, Camp]:
        owned_ids = list(
            LocalSeedOwnership.objects.filter(seed_key=SEED_KEY, model_label=Camp._meta.label_lower).values_list(
                "object_id", flat=True
            )
        )
        foreign_active = Camp.objects.filter(is_active=True).exclude(pk__in=owned_ids).first()
        if foreign_active is not None:
            raise CommandError(
                "Das lokale Seed benötigt ein aktives Lager, würde aber das fremde aktive Lager "
                f"'{foreign_active.name}' deaktivieren. Seed abgebrochen."
            )

        camps: dict[str, Camp] = {}
        current = (
            Camp.objects.filter(pk__in=owned_ids, is_active=True).first()
            if self.visual_demo and not self.rolling_calendar
            else None
        )
        camps[ACTIVE_CAMP_NAME] = self._camp(
            ACTIVE_CAMP_NAME,
            self.active_day.year,
            starts_on=self._day(-3),
            ends_on=self._day(7),
            is_active=current is None or current.name == ACTIVE_CAMP_NAME,
            meal_booking_cutoff_time=time(12, 0),
            allow_breakfast_prebooking_before_camp=True,
            allow_dinner_prebooking_before_camp=True,
            shift_ratio_per_night=Decimal("0.2000"),
            show_kiosk_invoices=True,
        )
        self.fresh_active_camp = str(camps[ACTIVE_CAMP_NAME].pk) not in owned_ids
        pre_start = self._day(21) if self.rolling_calendar else FIXED_PRE_CAMP_START
        archived_start = self._day(-30) if self.rolling_calendar else FIXED_ARCHIVED_CAMP_START
        camps[PRE_CAMP_NAME] = self._camp(
            PRE_CAMP_NAME,
            pre_start.year,
            starts_on=pre_start,
            ends_on=pre_start + timedelta(days=9),
            is_active=current is not None and current.name == PRE_CAMP_NAME,
            allow_breakfast_prebooking_before_camp=True,
            allow_dinner_prebooking_before_camp=False,
        )
        camps[ARCHIVED_CAMP_NAME] = self._camp(
            ARCHIVED_CAMP_NAME,
            archived_start.year,
            starts_on=archived_start,
            ends_on=archived_start + timedelta(days=9),
            is_active=current is not None and current.name == ARCHIVED_CAMP_NAME,
            show_kiosk_invoices=False,
        )
        return camps

    @staticmethod
    def _camp(name: str, year: int, *, starts_on: date, **defaults: Any) -> Camp:
        ownership = LocalSeedOwnership.objects.filter(
            seed_key=SEED_KEY, model_label=Camp._meta.label_lower
        ).values_list("object_id", flat=True)
        owned_camps = Camp.objects.select_for_update().filter(name=name, pk__in=map(int, ownership))
        matching_year = list(owned_camps.filter(year=year)[:2])
        if len(matching_year) > 1:
            raise CommandError(f"Mehrdeutiger Seed-Schlüssel bei Lager '{name}' im Jahr {year}.")
        # Prefer an explicitly owned camp for this year. If historical owned rows
        # span several years and none matches, create the requested year instead
        # of guessing which unrelated historical record should be migrated.
        camp = matching_year[0] if matching_year else None
        if camp is None:
            existing = list(owned_camps[:2])
            if len(existing) == 1:
                camp = existing[0]
        if camp is not None:
            if Camp.objects.filter(name=name, year=year).exclude(pk=camp.pk).exists():
                raise CommandError(f"Seed-Konflikt bei Lager '{name}' im Jahr {year}.")
            if name == ACTIVE_CAMP_NAME and camp.starts_on is not None and camp.starts_on != starts_on:
                Command._move_owned_fixture_dates(camp, starts_on - camp.starts_on)
            if camp.year != year:
                Camp.objects.filter(pk=camp.pk).update(year=year)
        return _owned_row(Camp, name=name, year=year, defaults={"starts_on": starts_on, **defaults})[0]

    @staticmethod
    def _move_owned_fixture_dates(camp: Camp, delta: timedelta) -> None:
        """Move date-keyed seed fixtures in place, never touching unowned rows."""
        specs: tuple[tuple[type[Model], str, str], ...] = (
            (AttendanceDay, "date", "participant__camp"),
            (MealSignup, "meal_date", "participant__camp"),
            (MealPlanEntry, "meal_date", "camp"),
            (MealBookingOverride, "meal_date", "camp"),
            (MealOrder, "meal_date", "camp"),
        )
        for model, field, scope in specs:
            owned_ids = LocalSeedOwnership.objects.filter(
                seed_key=SEED_KEY, model_label=model._meta.label_lower
            ).values_list("object_id", flat=True)
            queryset = model._default_manager.filter(pk__in=map(int, owned_ids), **{scope: camp})
            # Moving later dates first for a forward shift frees the overlapping unique keys.
            order = f"-{field}" if delta.days > 0 else field
            for pk, value in list(queryset.order_by(order).values_list("pk", field)):
                try:
                    queryset.filter(pk=pk).update(**{field: value + delta})
                except IntegrityError as error:
                    raise CommandError(f"Seed-Konflikt beim Verschieben von {model._meta.label_lower}.") from error

    @staticmethod
    def _seed_kiosk_access(camp: Camp, admin: Any) -> None:
        access, _created = _owned_row(CampKioskAccess, camp=camp, update=False)
        if not access.check_pin(SHARED_KIOSK_PIN):
            access.set_pin(SHARED_KIOSK_PIN, changed_by=admin)
            access.save(update_fields=["pin_hash", "generation", "rotated_at", "changed_by", "updated_at"])

    def _seed_participants(self, camp: Camp, archived_camp: Camp, admin: Any) -> dict[str, Participant]:
        participants = {
            "adult": self._participant(
                camp,
                "AdultComplete",
                "Synthetic",
                email="adultcomplete@example.test",
                phone="+49 000 1001",
                birth_date=date(1990, 1, 2),
                arrival_date=self._day(-3),
                departure_date=self._day(7),
                status=Participant.Status.ACTIVE,
                attendance_tracking_enabled=True,
            ),
            "child": self._participant(
                camp,
                "ChildPartial",
                "Synthetic",
                email="childpartial@example.test",
                birth_date=date(2015, 5, 6),
                arrival_date=self._day(-1),
                departure_date=self._day(4),
                is_child=True,
                status=Participant.Status.REGISTERED,
                attendance_tracking_enabled=True,
            ),
            "infant": self._participant(
                camp,
                "InfantNoDob",
                "Synthetic",
                email="infantnodob@example.test",
                birth_date=date(2024, 6, 1),
                status=Participant.Status.REGISTERED,
                attendance_tracking_enabled=True,
            ),
            "missing_dob": self._participant(
                camp,
                "MissingDob",
                "Synthetic",
                status=Participant.Status.REGISTERED,
            ),
            "archived": self._participant(
                archived_camp,
                "ArchivedSettled",
                "Synthetic",
                email="archivedsettled@example.test",
                birth_date=date(1985, 3, 4),
                status=Participant.Status.SETTLED,
                archived_at=timezone.now(),
                archived_by=admin,
            ),
        }

        pin, _created = _owned_row(ParticipantPin, update=False, participant=participants["adult"])
        if not pin.check_pin("2468"):
            pin.set_pin("2468", changed_by=admin)
            pin.save(
                update_fields=[
                    "pin_hash",
                    "must_set_pin",
                    "failed_attempts",
                    "locked_until",
                    "changed_by",
                    "updated_at",
                ]
            )

        locked_pin, _created = _owned_row(ParticipantPin, update=False, participant=participants["child"])
        if not locked_pin.check_pin("8642"):
            locked_pin.set_pin("8642", changed_by=admin)
        locked_pin.locked_until = timezone.now() + timedelta(minutes=5)
        locked_pin.save(
            update_fields=["pin_hash", "must_set_pin", "failed_attempts", "locked_until", "changed_by", "updated_at"]
        )
        _owned_row(ParticipantPin, update=False, participant=participants["infant"])
        _owned_row(ParticipantPin, update=False, participant=participants["missing_dob"])
        _owned_row(ParticipantPin, update=False, participant=participants["archived"])
        return participants

    def _switch_owned_lookup(
        self, model: type[Model], scope: dict[str, Any], old: dict[str, str], new: dict[str, str]
    ) -> None:
        rows = model._default_manager.select_for_update().filter(**scope)
        previous = rows.filter(**old)
        if not self.realistic_demo:
            owners = LocalSeedOwnership.objects.filter(
                seed_key=SEED_KEY, model_label=model._meta.label_lower
            ).values_list("object_id", flat=True)
            previous = previous.filter(pk__in=list(owners))
        matches = list(previous[:2])
        if not matches:
            return
        if len(matches) > 1:
            raise CommandError(f"Mehrdeutiger Seed-Schlüssel bei {model._meta.label_lower}.")
        _require_owned(matches[0])
        if rows.filter(**new).exists():
            raise CommandError(f"Seed-Konflikt beim Umbenennen von {model._meta.label_lower}.")
        rows.filter(pk=matches[0].pk).update(**new)

    def _person_names(self, model: type[Model], key: str, **scope: Any) -> dict[str, str]:
        names = {"first_name": key, "last_name": "Synthetic"}
        first, last = PERSONAS[key]
        display = {"first_name": first, "last_name": last}
        old, new = (names, display) if self.realistic_demo else (display, names)
        self._switch_owned_lookup(model, scope, old, new)
        return new

    def _label(self, model: type[Model], field: str, key: str, display: str, **scope: Any) -> str:
        old, new = (key, display) if self.realistic_demo else (display, key)
        self._switch_owned_lookup(model, scope, {field: old}, {field: new})
        return new

    def _participant(self, camp: Camp, first_name: str, last_name: str, **defaults: Any) -> Participant:
        names = {"first_name": first_name, "last_name": last_name}
        if first_name in PERSONAS and last_name == "Synthetic":
            names = self._person_names(Participant, first_name, camp=camp)
        participant, _created = _owned_row(
            Participant,
            camp=camp,
            first_name=names["first_name"],
            last_name=names["last_name"],
            defaults=defaults,
        )
        return participant

    def _seed_family(self, participants: dict[str, Participant]) -> None:
        adult = participants["adult"]
        child_names = self._person_names(ParticipantFamilyMember, "FamilyChild", guardian=adult)
        companion_names = self._person_names(ParticipantFamilyMember, "FamilyCompanion", guardian=adult)
        inactive_names = self._person_names(ParticipantFamilyMember, "InactiveFamily", guardian=adult)
        family, _created = _owned_row(
            ParticipantFamilyMember,
            guardian=adult,
            first_name=child_names["first_name"],
            last_name=child_names["last_name"],
            defaults={
                "role": ParticipantFamilyMember.Role.CHILD,
                "email": "familychild@example.test",
                "birth_date": date(2016, 2, 3),
                "arrival_date": self._day(-1),
                "departure_date": self._day(4),
                "is_active": True,
                "attendance_tracking_enabled": True,
            },
        )
        companion, _created = _owned_row(
            ParticipantFamilyMember,
            guardian=adult,
            first_name=companion_names["first_name"],
            last_name=companion_names["last_name"],
            defaults={
                "role": ParticipantFamilyMember.Role.COMPANION,
                "email": "familycompanion@example.test",
                "phone": "+49 000 1002",
                "birth_date": date(1988, 4, 5),
                "is_active": True,
            },
        )
        _owned_row(
            ParticipantFamilyMember,
            guardian=adult,
            first_name=inactive_names["first_name"],
            last_name=inactive_names["last_name"],
            defaults={"role": ParticipantFamilyMember.Role.CHILD, "is_active": False},
        )
        family_pin, _created = _owned_row(ParticipantFamilyMemberPin, update=False, family_member=companion)
        if not family_pin.check_pin("9753"):
            family_pin.set_pin("9753")
            family_pin.save(update_fields=["pin_hash", "must_set_pin", "failed_attempts", "locked_until", "updated_at"])
        _owned_row(ParticipantFamilyMemberPin, update=False, family_member=family)
        _owned_row(
            ParticipantBookingLink,
            inviter=adult,
            invitee=participants["child"],
            defaults={"status": ParticipantBookingLink.Status.ACCEPTED},
        )

    def _seed_attendance(self, camp: Camp, participants: dict[str, Participant]) -> None:
        adult = participants["adult"]
        child = participants["child"]
        infant = participants["infant"]
        family = ParticipantFamilyMember.objects.get(
            guardian=adult, first_name=PERSONAS["FamilyChild"][0] if self.realistic_demo else "FamilyChild"
        )
        for attendance_date, is_present, comment in (
            (self._day(-3), True, ""),
            (self._day(-2), False, "Seed attendance note"),
            (self._day(-1), True, ""),
            (self._day(6), True, ""),
        ):
            _owned_row(
                AttendanceDay,
                participant=adult,
                family_member=None,
                date=attendance_date,
                defaults={"is_present": is_present, "comment": comment},
            )
        assert camp.starts_on is not None
        assert camp.ends_on is not None
        _owned_row(
            AttendanceDay,
            participant=infant,
            family_member=None,
            date=camp.starts_on - timedelta(days=4),
            defaults={"is_present": True},
        )
        _owned_row(
            AttendanceDay,
            participant=infant,
            family_member=None,
            date=camp.ends_on + timedelta(days=3),
            defaults={"is_present": False},
        )
        _owned_row(
            AttendanceDay,
            participant=child,
            family_member=None,
            date=self._day(0),
            defaults={"is_present": True},
        )
        _owned_row(
            AttendanceDay,
            participant=adult,
            family_member=family,
            date=self._day(0),
            defaults={"is_present": True},
        )

    def _seed_meals(self, camp: Camp, participants: dict[str, Participant], admin: Any) -> None:
        dates = (self._day(0), self._day(1))
        for meal_date in dates:
            for meal in (MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER):
                _owned_row(
                    MealPlanEntry,
                    camp=camp,
                    meal_date=meal_date,
                    meal=meal,
                    defaults={
                        "description": (
                            "Brötchen, Obst und Haferflocken"
                            if meal == MealSignup.Meal.BREAKFAST
                            else "Ofengemüse mit Reis und Kräuterdip"
                        )
                        if self.realistic_demo
                        else "Synthetisches Testmenü"
                    },
                )
        _owned_row(
            MealBookingOverride,
            camp=camp,
            meal_date=dates[0],
            meal=MealSignup.Meal.DINNER,
            defaults={"state": MealBookingOverride.State.CLOSED, "changed_by": admin},
        )
        _owned_row(
            MealBookingOverride,
            camp=camp,
            meal_date=dates[1],
            meal=MealSignup.Meal.DINNER,
            defaults={"state": MealBookingOverride.State.OPEN, "changed_by": admin},
        )
        _owned_row(
            MealOrder,
            camp=camp,
            meal_date=dates[0],
            defaults={"ordered_by": admin, "is_sent": True},
        )
        meal_charge = self._charge(
            participants["adult"],
            Charge.Kind.FOOD,
            "Seed meal booking",
            Decimal("12.00"),
            family_member=None,
        )
        _owned_row(
            MealSignup,
            participant=participants["adult"],
            family_member=None,
            meal_date=dates[0],
            meal=MealSignup.Meal.BREAKFAST,
            defaults={"variant": MealSignup.Variant.VEGAN, "charge": meal_charge, "status": MealSignup.Status.ACTIVE},
        )
        retracted_charge = self._charge(
            participants["adult"],
            Charge.Kind.FOOD,
            "Seed retracted meal",
            Decimal("8.00"),
            family_member=None,
        )
        _owned_row(
            MealSignup,
            participant=participants["adult"],
            family_member=None,
            meal_date=dates[1],
            meal=MealSignup.Meal.DINNER,
            defaults={
                "variant": MealSignup.Variant.NORMAL,
                "charge": retracted_charge,
                "status": MealSignup.Status.RETRACTED,
                "retracted_at": timezone.now(),
            },
        )
        family = ParticipantFamilyMember.objects.get(
            guardian=participants["adult"],
            first_name=PERSONAS["FamilyChild"][0] if self.realistic_demo else "FamilyChild",
        )
        family_charge = self._charge(
            participants["adult"],
            Charge.Kind.FOOD,
            "Seed child meal booking",
            Decimal("5.00"),
            family_member=family,
        )
        _owned_row(
            MealSignup,
            participant=participants["adult"],
            family_member=family,
            meal_date=dates[0],
            meal=MealSignup.Meal.DINNER,
            defaults={
                "variant": MealSignup.Variant.VEGAN_CHILD,
                "charge": family_charge,
                "status": MealSignup.Status.ACTIVE,
            },
        )

    def _seed_financials(self, camp: Camp, participants: dict[str, Participant], admin: Any) -> None:
        adult = participants["adult"]
        self._price_rules(camp)
        self._charge(adult, Charge.Kind.CAMP_FLAT, "Seed camp flat", Decimal("100.00"))
        self._charge(adult, Charge.Kind.DRINK, "Seed drink", Decimal("3.00"))
        donation = self._charge(adult, Charge.Kind.DONATION, "Seed donation", Decimal("15.00"))
        deleted = self._charge(adult, Charge.Kind.OTHER, "Seed deleted charge", Decimal("7.00"))
        deleted.deleted_at = timezone.now()
        deleted.deleted_by = admin
        deleted.save(update_fields=["deleted_at", "deleted_by", "updated_at"])
        _owned_row(
            BookingAuditLog,
            update=False,
            charge=deleted,
            action=BookingAuditLog.Action.DELETED,
            defaults={
                "participant": adult,
                "changed_by": admin,
                "before": {"deleted": False},
                "after": {"deleted": True},
            },
        )
        _owned_row(
            BookingAuditLog,
            update=False,
            charge=donation,
            action=BookingAuditLog.Action.RESTORED,
            defaults={
                "participant": adult,
                "changed_by": admin,
                "before": {"deleted": True},
                "after": {"deleted": False},
            },
        )
        for amount, note in (
            (Decimal("0.00"), "No payment"),
            (Decimal("25.00"), "Partial payment"),
            (Decimal("200.00"), "Overpayment"),
        ):
            _owned_row(
                Payment,
                participant=adult,
                amount=amount,
                note=note,
                defaults={"paid_on": self._billing_day(), "method": "Bar"},
            )
        for index, cost_center in enumerate(Expense.CostCenter.values, start=1):
            status = (
                Expense.Status.APPROVED if cost_center == Expense.CostCenter.FOOD_BREAKFAST else Expense.Status.PENDING
            )
            expense = _owned_row(
                Expense,
                camp=camp,
                description=self._label(
                    Expense, "description", f"Seed expense {cost_center}", EXPENSE_DESCRIPTIONS[cost_center], camp=camp
                ),
                defaults={
                    "participant": adult,
                    "category": (
                        Expense.CostCenter(cost_center).label if self.realistic_demo else "Unterkunft/Verpflegung"
                    ),
                    "amount": Decimal(index * 10),
                    "paid_on": self._billing_day(),
                    "reimbursable": True,
                    "status": status,
                    "allocation_method": Expense.AllocationMethod.COST_CENTER,
                    "cost_center": cost_center,
                    "approved_at": timezone.now() if status == Expense.Status.APPROVED else None,
                    "approved_by": admin if status == Expense.Status.APPROVED else None,
                },
            )[0]
            if status == Expense.Status.APPROVED:
                _owned_row(
                    ExpenseAllocation,
                    expense=expense,
                    participant=adult,
                    defaults={"amount": Decimal(index * 10)},
                )
        for version, run_type in ((1, SettlementRun.RunType.MANUAL), (2, SettlementRun.RunType.DAILY_BACKUP)):
            run, _created = _owned_row(
                SettlementRun,
                camp=camp,
                version=version,
                defaults={"run_type": run_type, "calculated_by": admin, "participant_count": 1},
            )
            _owned_row(
                Settlement,
                run=run,
                participant=adult,
                defaults={
                    "calculated_by": admin,
                    "participant_name": adult.full_name,
                    "participant_status": adult.status,
                    "total_gross": Decimal("125.00"),
                    "total_subsidy": Decimal("0.00"),
                    "total_due": Decimal("125.00"),
                    "total_paid": Decimal("225.00"),
                    "total_advanced": Decimal("40.00"),
                    "balance": Decimal("-100.00"),
                    "data": {"source": "local-seed", "cost_centers": [Expense.CostCenter.FOOD_BREAKFAST]},
                },
            )

    def _price_rules(self, camp: Camp) -> None:
        rules: tuple[tuple[Any, str, Decimal, dict[str, Any]], ...] = (
            (
                PriceRule.Kind.CAMP_FLAT,
                "Seed 1 week",
                Decimal("100.00"),
                {"camp_flat_duration": PriceRule.CampFlatDuration.ONE_WEEK},
            ),
            (PriceRule.Kind.NIGHT, "Seed night", Decimal("10.00"), {}),
            (PriceRule.Kind.MEAL, "Seed vegan breakfast", Decimal("8.00"), {"meal_type": PriceRule.MealType.BREAKFAST}),
            (PriceRule.Kind.DRINK, "Seed drink price", Decimal("3.00"), {}),
            (PriceRule.Kind.OTHER, "Seed other", Decimal("5.00"), {}),
            (PriceRule.Kind.DONATION, "Seed donation", Decimal("0.00"), {}),
        )
        for kind, name, unit_price, extra in rules:
            _owned_row(
                PriceRule,
                camp=camp,
                name=self._label(PriceRule, "name", name, PRICE_LABELS[name], camp=camp),
                defaults={
                    "kind": kind,
                    "unit_price": unit_price,
                    "is_default": kind != PriceRule.Kind.DONATION,
                    **extra,
                },
            )
        _owned_row(
            PriceRule,
            camp=camp,
            name=self._label(PriceRule, "name", "Seed archived price", PRICE_LABELS["Seed archived price"], camp=camp),
            defaults={"kind": PriceRule.Kind.OTHER, "unit_price": Decimal("9.00"), "is_archived": True},
        )

    def _seed_realistic_examples(self, camp: Camp, adult: Participant) -> dict[str, Participant]:
        statuses = {
            "registered": Participant.Status.REGISTERED,
            "pending": Participant.Status.PENDING_APPROVAL,
            "cancelled": Participant.Status.CANCELLED,
        }
        roles = {"lead": KjfpRole.LEADER, "staff": KjfpRole.STAFF, "observer": KjfpRole.INTERN}
        # A local operator may have changed subsidy eligibility since the first launch.
        eligibility = (
            {
                (first, last): youth
                for first, last, youth in camp.participants.values_list("first_name", "last_name", "is_youth_group")
            }
            if settings.LOCAL_TEST_INSTANCE
            else {}
        )
        people = {}
        for index, (first_name, last_name, age, profile) in enumerate(ROSTER):
            status = statuses.get(profile, Participant.Status.ACTIVE)
            people[first_name] = self._participant(
                camp,
                first_name,
                last_name,
                email=f"{first_name.casefold()}.lager@example.test",
                birth_date=date(self.active_day.year - age, 1 + index % 12, 1 + (index * 7) % 28),
                status=status,
                is_child=age < 18,
                is_youth_group=eligibility.get((first_name, last_name), profile == "youth"),
                is_companion=profile == "companion",
                kjfp_role=roles.get(profile, ""),
                arrival_date=self._day(-2 if age < 18 else -3),
                departure_date=self._day(4 if age < 18 else 7),
                attendance_tracking_enabled=status == Participant.Status.ACTIVE,
            )
            if status == Participant.Status.ACTIVE:
                self._seed_demo_account(people[first_name], index)
        if settings.LOCAL_TEST_INSTANCE:
            self._seed_local_rule_examples(camp, people, adult)
        for name, person, slots, offset, start_hour in (
            ("Küchendienst", people["Mara"], 1, 0, 17),
            ("Abenddienst", adult, 2, 1, 19),
            ("Materialausgabe", None, 2, 1, 10),
            ("Frühstück vorbereiten", people["Nils"], 3, 2, 7),
        ):
            day = self._day(offset)
            shift, created = _owned_row(
                Shift,
                camp=camp,
                name=name,
                defaults={
                    "date": day,
                    "start_time": time(start_hour),
                    "end_time": time(start_hour + 1),
                    "required_slots": slots,
                },
                update=False,
            )
            if not created and shift.date != day:
                Shift.objects.filter(pk=shift.pk).update(date=day)
            if created and person is not None:
                _owned_row(
                    ShiftAssignment,
                    shift=shift,
                    participant=person,
                    family_member=None,
                    defaults={"offered_for_exchange": name == "Abenddienst"},
                    update=False,
                )
        _owned_row(
            Expense,
            camp=camp,
            description="Privater Einkauf ohne Lagerbezug",
            defaults={
                "participant": adult,
                "category": "Sonstiges",
                "amount": Decimal("12.50"),
                "paid_on": self._billing_day(),
                "status": Expense.Status.REJECTED,
                "rejection_reason": "Der Einkauf war nicht für die Gemeinschaft.",
            },
        )

        return people

    @staticmethod
    def _seed_local_rule_examples(camp: Camp, people: dict[str, Participant], adult: Participant) -> None:
        """Show seed-owned published rules, explicit acceptance states and a kiosk notice."""
        for name in ("Mara", "Nils", "Oona"):
            pin, _ = _owned_row(ParticipantPin, participant=people[name], update=False)
            if not pin.pin_hash and not pin.changed_by_id and not pin.failed_attempts and not pin.locked_until:
                pin.set_pin("2468")
                pin.save(update_fields=["pin_hash", "must_set_pin", "updated_at"])

        for title, body in (
            ("Treffpunkt für die Morgenrunde", "Wir treffen uns um 9 Uhr vor dem Vereinsheim."),
            ("Trinkflaschen auffüllen", "Frisches Trinkwasser gibt es neben dem Speisesaal."),
        ):
            if not CampAnnouncement.objects.filter(camp=camp, title=title).exists():
                _owned_row(CampAnnouncement, camp=camp, title=title, defaults={"body": body}, update=False)

        if not CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").exists():
            _owned_row(CampFeatureOverride, camp=camp, feature_id="consent", defaults={"enabled": True})

        companion = ParticipantFamilyMember.objects.get(
            guardian=adult, first_name=PERSONAS["FamilyCompanion"][0], last_name=PERSONAS["FamilyCompanion"][1]
        )
        _require_owned(companion)
        for key, title, text in (
            (
                "local-demo-rule-hint",
                "Nachtruhe im Lager",
                "Ab 22 Uhr gilt Nachtruhe. Bitte verhaltet euch in der Nähe der Zelte leise.",
            ),
            (
                "local-demo-fire",
                "Feuerstelle",
                "Ein Lagerfeuer ist nur an der markierten Feuerstelle mit der Lagerleitung erlaubt.",
            ),
        ):
            # Never grant approval for existing rules, including edited or newer versions.
            if CampConsentDefinitionVersion.objects.filter(camp=camp, key=key).exists():
                continue
            definition, _ = _owned_row(
                CampConsentDefinitionVersion,
                camp=camp,
                key=key,
                version=1,
                defaults={"kind": CampConsentDefinitionVersion.Kind.RULE, "title": title, "text": text},
            )
            definition.publish()
            for person in (adult, people["Mara"], people["Nils"], companion):
                profile, created = ConsentProfile.objects.get_or_create(
                    family_member=person if isinstance(person, ParticipantFamilyMember) else None,
                    participant=person if isinstance(person, Participant) else None,
                )
                if created:
                    _mark_owned(profile)
                _owned_row(
                    ConsentSubmission,
                    profile=profile,
                    definition=definition,
                    revision=1,
                    defaults={"status": ConsentSubmission.Status.APPROVED, "reviewed_at": timezone.now()},
                    update=False,
                )

    def _seed_demo_account(self, person: Participant, index: int) -> None:
        """Show varied transactions on the rolling demo date, using stable, owned keys."""
        for offset, kind, description, price in (
            (0, Charge.Kind.DRINK, "Apfelschorle (0,5 l)", "3.00"),
            (1, Charge.Kind.OTHER, "Material für den Workshop", "5.00"),
            (2, Charge.Kind.FOOD, "Grillabend", "6.50"),
        ):
            if offset == 2 and index % 2:
                continue
            charge, _created = _owned_row(
                Charge,
                participant=person,
                family_member=None,
                kind=kind,
                description=description,
                defaults={
                    "quantity": Decimal(1 + index % 3 if kind == Charge.Kind.DRINK else 1),
                    "unit_price": Decimal(price),
                    "occurred_on": self._day(-offset),
                },
            )
            Command._mark_demo_kiosk_sale(charge)
        if index % 4 != 3:
            _owned_row(
                Payment,
                participant=person,
                note="Anzahlung zum Lagerbeginn",
                defaults={
                    "amount": Decimal(("40.00", "100.00", "175.00")[index % 4]),
                    "paid_on": self._day(-2),
                    "method": "Bar" if index % 2 else "Überweisung",
                },
            )

    def _charge(
        self,
        participant: Participant,
        kind: str,
        description: str,
        unit_price: Decimal,
        *,
        family_member: ParticipantFamilyMember | None = None,
    ) -> Charge:
        charge, _created = _owned_row(
            Charge,
            participant=participant,
            family_member=family_member,
            kind=kind,
            description=description,
            defaults={"quantity": Decimal("1.00"), "unit_price": unit_price, "occurred_on": self._billing_day()},
        )
        return charge
