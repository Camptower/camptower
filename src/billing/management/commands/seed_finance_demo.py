"""Optional local-only supplement to seed_local_test_db --realistic-demo."""

import json
import os
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from billing.management.commands.seed_local_test_db import Command as LocalSeed
from billing.management.commands.seed_local_test_db import _mark_owned, _require_owned
from billing.models import Camp, Charge, CreditPayout, Expense, LocalSeedOwnership, Participant, Payment
from billing.services import create_credit_payout, create_payment_delete_audit_log, payment_audit_snapshot


def _profile(year: int) -> dict[str, Any]:
    """Fictitious training accounts only. Never install these as application defaults."""

    def rule(
        kind: str, category: str, account: str, counter: str, side: str, sphere: str, **extra: str
    ) -> dict[str, str]:
        return dict(
            kind=kind,
            category=category,
            account=account,
            counter_account=counter,
            side=side,
            kost1_sphere=sphere,
            **extra,
        )

    return {
        "header": {
            "consultant_number": "12345",
            "client_number": "67890",
            "account_length": 4,
            "fiscal_year_start": f"{year}-01-01",
            "currency": "EUR",
            "chart_of_accounts": "42",
            "batch_name": "Finanzdemo",
        },
        "rules": [
            rule("income", "charge:camp_flat", "4100", "1400", "H", "3"),
            rule("payment", "Überweisung", "1200", "1400", "S", "3"),
            rule("payment", "Bar", "1000", "1400", "S", "3"),
            rule("correction", "Bar", "1000", "1400", "S", "3"),
            rule("payout", "bank_transfer", "1200", "1400", "S", "3"),
            rule(
                "expense",
                "Einkauf",
                "6100",
                "1200",
                "H",
                "3",
                cost_center_selector=Expense.CostCenter.MATERIALS,
                kost2_cost_center="MAT",
            ),
            rule(
                "expense",
                "Fahrt",
                "6200",
                "1200",
                "H",
                "1",
                cost_center_selector=Expense.CostCenter.TRAVEL,
                kost2_cost_center="REISE",
            ),
        ],
    }


def _camp(key: str, name: str, day: date) -> tuple[Camp, bool]:
    """Claim a whole scenario once, even when someone later renames or edits it."""
    marker = LocalSeedOwnership.objects.filter(seed_key=key, model_label=Camp._meta.label_lower).first()
    if marker:
        existing = Camp.objects.filter(pk=marker.object_id).first()
        if existing is None:
            raise CommandError("Finanzdemo wurde gelöscht. Bitte eine frische lokale Testdatenbank verwenden.")
        _require_owned(existing)
        return existing, False
    if Camp.objects.filter(name=name, year=day.year).exists():
        raise CommandError("Seed-Konflikt mit einem vorhandenen Lager der Finanzdemo.")
    camp = Camp.objects.create(
        name=name, year=day.year, starts_on=day, ends_on=day + timedelta(days=6), is_active=False
    )
    _mark_owned(camp)
    LocalSeedOwnership.objects.create(seed_key=key, model_label=Camp._meta.label_lower, object_id=str(camp.pk))
    return camp, True


def _expense(camp: Camp, admin: Any, day: date, category: str, text: str, amount: str, center: str) -> None:
    Expense.objects.create(
        camp=camp,
        category=category,
        description=text,
        amount=Decimal(amount),
        status=Expense.Status.APPROVED,
        approved_by=admin,
        approved_at=timezone.now(),
        paid_on=day,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=center,
        reimbursable=False,
    )


def _populate(camp: Camp, admin: Any, day: date) -> None:
    """Create settlement examples and a balanced control pair outside the current year."""

    def fee(first: str, amount: str) -> Participant:
        person = Participant.objects.create(
            camp=camp, first_name=first, last_name="Musterlager", status=Participant.Status.ACTIVE
        )
        Charge.objects.create(
            participant=person,
            kind=Charge.Kind.CAMP_FLAT,
            description="Lagerbeitrag",
            occurred_on=day,
            unit_price=Decimal(amount),
        )
        return person

    def pay(person: Participant, amount: str, method: str = "Überweisung") -> Payment:
        return Payment.objects.create(participant=person, paid_on=day, method=method, amount=Decimal(amount))

    paid = fee("Mira", "120.00")
    pay(paid, "120.00")
    partial = fee("Noah", "150.00")
    pay(partial, "45.00")
    pay(partial, "30.00", "Bar")
    outstanding = fee("Leni", "95.00")
    wrong = pay(outstanding, "15.00", "Bar")
    create_payment_delete_audit_log(wrong, payment_audit_snapshot(wrong), admin)
    wrong.deleted_at = timezone.now()
    wrong.deleted_by = admin
    wrong.save(update_fields=["deleted_at", "deleted_by"])
    refund = fee("Jona", "80.00")
    pay(refund, "100.00")
    create_credit_payout(
        refund,
        Decimal("20.00"),
        CreditPayout.Method.BANK_TRANSFER,
        admin,
        uuid5(NAMESPACE_URL, f"camptower/finance-demo/{camp.pk}/refund"),
        "DEMO-ERSTATTUNG",
    )
    _expense(camp, admin, day, "Einkauf", "Bastelmaterial für die Lagerwoche", "42.75", Expense.CostCenter.MATERIALS)
    _expense(camp, admin, day, "Fahrt", "Fahrt zur ehrenamtlichen Vorbereitung", "18.40", Expense.CostCenter.TRAVEL)
    previous = date(day.year - 1, 12, 15)
    Charge.objects.create(
        participant=paid,
        kind=Charge.Kind.CAMP_FLAT,
        description="Vorbereitungstag",
        occurred_on=previous,
        unit_price=Decimal("25.00"),
    )
    Payment.objects.create(participant=paid, paid_on=previous, method="Überweisung", amount=Decimal("25.00"))


@transaction.atomic
def seed_finance_demo() -> dict[str, Any]:
    """Append isolated finance camps to an explicitly local, already seeded SQLite instance."""
    if not (settings.DEBUG and settings.LOCAL_TEST_INSTANCE and connection.vendor == "sqlite") or any(
        os.getenv(key) for key in ("CI", "GITHUB_ACTIONS")
    ):
        raise CommandError("Die Finanzdemo ist nur für lokale SQLite-Testinstanzen außerhalb der CI vorgesehen.")
    LocalSeed._acquire_seed_lock()
    admin = get_user_model().objects.filter(username="local-admin", is_superuser=True).first()
    if admin is None or not Camp.objects.filter(is_active=True).exists():
        raise CommandError("Zuerst seed_local_test_db --realistic-demo ausführen.")
    _require_owned(admin)
    day = timezone.localdate()
    positive, created = _camp("finance-demo-v1-positive", "Finanzdemo · Lagerwoche", day)
    if created:
        _populate(positive, admin, day)
    negative, created = _camp("finance-demo-v1-negative", "Finanzdemo · Fehlende Kontierung", day)
    if created:
        _expense(negative, admin, day, "Ungeklärt", "Sonderfahrt ohne Zuordnung", "9.90", Expense.CostCenter.TRAVEL)
    return {str(c.pk): _profile(c.year) for c in (positive, negative)}


class Command(BaseCommand):
    help = "Ergänzt lokale Finanzbeispiele und gibt die isolierte DATEV-Testkonfiguration als JSON aus."

    def handle(self, *args: Any, **options: Any) -> str:
        return json.dumps(seed_finance_demo(), ensure_ascii=False)
