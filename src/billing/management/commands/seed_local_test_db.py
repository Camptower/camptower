from datetime import date, time, timedelta
from decimal import Decimal
from io import BytesIO
from time import sleep
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, connection, transaction
from django.db.models import Model
from django.utils import timezone
from reportlab.pdfgen.canvas import Canvas

from billing.models import (
    AttendanceDay,
    BookingAuditLog,
    Camp,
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
)
from billing.roles import ROLE_ADMIN, ROLE_EDITOR, ROLE_HUEBERS, set_user_role

User = get_user_model()

ACTIVE_CAMP_NAME = "Local Testlager Active"
PRE_CAMP_NAME = "Local Testlager Pre-Camp"
ARCHIVED_CAMP_NAME = "Local Testlager Archived"
ACTIVE_CAMP_YEAR = 2026

ADMIN_PASSWORD = "LocalAdmin-417-Only!"
EDITOR_PASSWORD = "LocalEditor-417-Only!"
HUEBERS_PASSWORD = "LocalHuebers-417-Only!"
INACTIVE_PASSWORD = "LocalInactive-417-Only!"
SHARED_KIOSK_PIN = "864208"
SEED_LOCK_RETRY_DELAYS = (0.05, 0.15, 0.35, 0.75, 1.5, 2.5, 4.0, 5.0)
SEED_KEY = "local-test-v1"
CONSENT_DEMO_SEED_KEY = "local-test-consent-v1"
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
    help = "Seedet eine idempotente, synthetische lokale Testdatenbank."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--consent-demo", action="store_true", help="Zusätzliche lokale Demo für Lagerunterlagen.")
        parser.add_argument(
            "--visual-demo", action="store_true", help="Zusätzliche Szenarien für die lokale Testinstanz."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        self.visual_demo = bool(options.get("visual_demo"))
        self.consent_demo = bool(options.get("consent_demo")) or self.visual_demo
        if self.consent_demo and (not settings.DEBUG or connection.vendor != "sqlite"):
            raise CommandError("Die Unterlagen-Demo ist nur für lokale SQLite-Testinstanzen mit DEBUG vorgesehen.")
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
            year=ACTIVE_CAMP_YEAR,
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
            year=ACTIVE_CAMP_YEAR,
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
            year=ACTIVE_CAMP_YEAR,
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
    def _seed_visual_bookings(participant: Participant, meal_day: date, index: int) -> None:
        for kind, description, unit_price, quantity in (
            (Charge.Kind.DRINK, "Apfelschorle", "1.50", 1 + index % 3),
            (Charge.Kind.DRINK, "Wasser 0,5 l", "1.00", 1),
            (Charge.Kind.FOOD, "Abendessen · warmes Buffet", "8.50", 1),
        ):
            _owned_row(
                Charge,
                participant=participant,
                kind=kind,
                description=description,
                update=False,
                defaults={"quantity": Decimal(quantity), "unit_price": Decimal(unit_price), "occurred_on": meal_day},
            )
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
        current = Camp.objects.filter(pk__in=owned_ids, is_active=True).first() if self.visual_demo else None
        camps[ACTIVE_CAMP_NAME] = self._camp(
            ACTIVE_CAMP_NAME,
            ACTIVE_CAMP_YEAR,
            starts_on=date(2026, 8, 18),
            ends_on=date(2026, 8, 28),
            is_active=current is None or current.name == ACTIVE_CAMP_NAME,
            meal_booking_cutoff_time=time(12, 0),
            allow_breakfast_prebooking_before_camp=True,
            allow_dinner_prebooking_before_camp=True,
            shift_ratio_per_night=Decimal("0.2000"),
            show_kiosk_invoices=True,
        )
        camps[PRE_CAMP_NAME] = self._camp(
            PRE_CAMP_NAME,
            2027,
            starts_on=date(2027, 7, 1),
            ends_on=date(2027, 7, 10),
            is_active=current is not None and current.name == PRE_CAMP_NAME,
            allow_breakfast_prebooking_before_camp=True,
            allow_dinner_prebooking_before_camp=False,
        )
        camps[ARCHIVED_CAMP_NAME] = self._camp(
            ARCHIVED_CAMP_NAME,
            2025,
            starts_on=date(2025, 7, 1),
            ends_on=date(2025, 7, 10),
            is_active=current is not None and current.name == ARCHIVED_CAMP_NAME,
            show_kiosk_invoices=False,
        )
        return camps

    @staticmethod
    def _camp(name: str, year: int, **defaults: Any) -> Camp:
        camp, _created = _owned_row(Camp, name=name, year=year, defaults=defaults)
        return camp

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
                arrival_date=date(2026, 8, 18),
                departure_date=date(2026, 8, 28),
                status=Participant.Status.ACTIVE,
                attendance_tracking_enabled=True,
            ),
            "child": self._participant(
                camp,
                "ChildPartial",
                "Synthetic",
                email="childpartial@example.test",
                birth_date=date(2015, 5, 6),
                arrival_date=date(2026, 8, 20),
                departure_date=date(2026, 8, 25),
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

    @staticmethod
    def _participant(camp: Camp, first_name: str, last_name: str, **defaults: Any) -> Participant:
        participant, _created = _owned_row(
            Participant,
            camp=camp,
            first_name=first_name,
            last_name=last_name,
            defaults=defaults,
        )
        return participant

    @staticmethod
    def _seed_family(participants: dict[str, Participant]) -> None:
        adult = participants["adult"]
        family, _created = _owned_row(
            ParticipantFamilyMember,
            guardian=adult,
            first_name="FamilyChild",
            last_name="Synthetic",
            defaults={
                "role": ParticipantFamilyMember.Role.CHILD,
                "email": "familychild@example.test",
                "birth_date": date(2016, 2, 3),
                "arrival_date": date(2026, 8, 20),
                "departure_date": date(2026, 8, 25),
                "is_active": True,
                "attendance_tracking_enabled": True,
            },
        )
        companion, _created = _owned_row(
            ParticipantFamilyMember,
            guardian=adult,
            first_name="FamilyCompanion",
            last_name="Synthetic",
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
            first_name="InactiveFamily",
            last_name="Synthetic",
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

    @staticmethod
    def _seed_attendance(camp: Camp, participants: dict[str, Participant]) -> None:
        adult = participants["adult"]
        child = participants["child"]
        infant = participants["infant"]
        family = ParticipantFamilyMember.objects.get(guardian=adult, first_name="FamilyChild")
        for attendance_date, is_present, comment in (
            (date(2026, 8, 18), True, ""),
            (date(2026, 8, 19), False, "Seed attendance note"),
            (date(2026, 8, 20), True, ""),
            (date(2026, 8, 27), True, ""),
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
            date=date(2026, 8, 21),
            defaults={"is_present": True},
        )
        _owned_row(
            AttendanceDay,
            participant=adult,
            family_member=family,
            date=date(2026, 8, 21),
            defaults={"is_present": True},
        )

    def _seed_meals(self, camp: Camp, participants: dict[str, Participant], admin: Any) -> None:
        dates = (date(2026, 8, 21), date(2026, 8, 22))
        for meal_date in dates:
            for meal in (MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER):
                _owned_row(
                    MealPlanEntry,
                    camp=camp,
                    meal_date=meal_date,
                    meal=meal,
                    defaults={"description": "Synthetisches Testmenü"},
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
        family = ParticipantFamilyMember.objects.get(guardian=participants["adult"], first_name="FamilyChild")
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
                defaults={"paid_on": date(2026, 8, 22), "method": "Bar"},
            )
        for index, cost_center in enumerate(Expense.CostCenter.values, start=1):
            status = (
                Expense.Status.APPROVED if cost_center == Expense.CostCenter.FOOD_BREAKFAST else Expense.Status.PENDING
            )
            expense = _owned_row(
                Expense,
                camp=camp,
                description=f"Seed expense {cost_center}",
                defaults={
                    "participant": adult,
                    "category": "Unterkunft/Verpflegung",
                    "amount": Decimal(index * 10),
                    "paid_on": date(2026, 8, 22),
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

    @staticmethod
    def _price_rules(camp: Camp) -> None:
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
                name=name,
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
            name="Seed archived price",
            defaults={"kind": PriceRule.Kind.OTHER, "unit_price": Decimal("9.00"), "is_archived": True},
        )

    @staticmethod
    def _charge(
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
            defaults={"quantity": Decimal("1.00"), "unit_price": unit_price, "occurred_on": date(2026, 8, 22)},
        )
        return charge
