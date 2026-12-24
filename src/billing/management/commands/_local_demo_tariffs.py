"""One-time tariff examples for the opt-in local SQLite roster."""

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import CommandError
from django.db import connection, transaction

from billing.models import Camp, Charge, LocalSeedOwnership, Participant
from billing.services import (
    assign_custom_tariff_group,
    create_custom_tariff_group,
    set_custom_tariff_group_active,
    set_tariff_mode,
)

_EXAMPLES = (
    ("Amira", "Sommerförderung", "0.75"),
    ("Bela", "Grundförderung", "0.50"),
    ("Clara", "Frühbucher", "0.25"),
    ("David", "", ""),
)


@transaction.atomic
def seed_local_tariffs(
    camp: Camp, people: dict[str, Participant], *, fresh_camp: bool, seed_key: str, admin: Any
) -> None:
    """Add examples once, leaving existing modes, rates and later manual edits intact."""
    if not (settings.DEBUG and settings.LOCAL_TEST_INSTANCE and connection.vendor == "sqlite" and camp.is_active):
        return
    owners = LocalSeedOwnership.objects.filter(seed_key=seed_key)
    for record in (camp, admin):
        if not owners.filter(model_label=record._meta.label_lower, object_id=str(record.pk)).exists():
            raise CommandError("Tarifbeispiele benötigen ein eigenes Demolager und ein eigenes Demokonto.")

    # A camp marker survives changed labels, cleared assignments and deleted demo charges.
    _, first_run = LocalSeedOwnership.objects.get_or_create(
        seed_key=f"{seed_key}-tariffs", model_label=Camp._meta.label_lower, object_id=str(camp.pk)
    )
    if not first_run:
        return
    if fresh_camp:
        camp = set_tariff_mode(camp=camp, mode=Camp.TariffMode.GROUP, changed_by=admin)

    owned_people = set(owners.filter(model_label=Participant._meta.label_lower).values_list("object_id", flat=True))
    for name, label, factor in _EXAMPLES:
        person = people[name]
        if person.camp_id != camp.pk or str(person.pk) not in owned_people:
            raise CommandError("Tarifbeispiele benötigen eigene Personen im Demolager.")
        if label and not camp.custom_tariff_groups.filter(name_key=label.casefold()).exists():
            group = create_custom_tariff_group(camp=camp, name=label, subsidy_rate=Decimal(factor), created_by=admin)
            if (
                person.is_youth_group
                and person.status == Participant.Status.ACTIVE
                and not person.archived_at
                and person.tariff_group_id is None
                and person.tariff_group_changed_at is None
            ):
                assign_custom_tariff_group(
                    camp=camp, participant_id=person.pk, tariff_group_id=group.pk, changed_by=admin
                )
            if name == "Clara":
                set_custom_tariff_group_active(camp=camp, tariff_group_id=group.pk, is_active=False, changed_by=admin)
        if fresh_camp:
            person.hilfssatz = Decimal("0.5")
            person.berufssatz = Decimal("0.8")
            person.save(update_fields=["hilfssatz", "berufssatz", "updated_at"])
        if (
            person.status == Participant.Status.ACTIVE
            and not person.archived_at
            and not person.charges.filter(description="Kletterkurs").exists()
        ):
            course = Charge.objects.create(
                participant=person,
                kind=Charge.Kind.OTHER,
                description="Kletterkurs",
                unit_price=Decimal("20.00"),
                foerdersatz=Decimal("0.40"),
            )
            LocalSeedOwnership.objects.create(
                seed_key=seed_key, model_label=Charge._meta.label_lower, object_id=str(course.pk)
            )
