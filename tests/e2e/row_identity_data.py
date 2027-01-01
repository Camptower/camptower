"""Small, synthetic cases for the comparison-table browser regression."""

from datetime import time, timedelta
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.utils import timezone
from tests.factories import (
    ActorFactory,
    CampFactory,
    ChargeFactory,
    ExpenseFactory,
    ParticipantFactory,
    PaymentFactory,
    PriceRuleFactory,
)

from billing.kiosk_security import login_user_key
from billing.models import Camp, Charge, EmailBatch, EmailDelivery, Expense, LoginAttempt, PriceRule, Shift
from billing.services import create_settlement_run


def row_identity_cases(*, include_balances=False):
    today = timezone.localdate()
    suffix = uuid4().hex[:8]
    camp = CampFactory(
        name=f"A3 Vergleich {suffix}", year=today.year, starts_on=today, ends_on=today + timedelta(days=2)
    )
    person = ParticipantFactory(camp=camp, first_name="Ada", last_name="Beispiel", actual_nights=2)
    PriceRuleFactory(camp=camp, kind=PriceRule.Kind.NIGHT, name="Übernachtung", is_default=True)
    for kind in (Charge.Kind.DRINK, Charge.Kind.OTHER):
        ChargeFactory(participant=person, kind=kind, description="Sommerangebot")
    ExpenseFactory(
        participant=person,
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=Expense.CostCenter.MATERIALS,
        amount=Decimal("39.90"),
    )
    for start in (time(7), time(14)):
        Shift.objects.create(camp=camp, name="Tagesdienst", date=today, start_time=start)
    if include_balances:
        _add_balances(camp)
    run = create_settlement_run(camp, get_user_model().objects.get(username="admin"))
    batch = EmailBatch.objects.create(camp=camp, kind=EmailBatch.Kind.INFORMATION, subject="A3-Test", body="Test")
    EmailDelivery.objects.create(
        batch=batch,
        recipient_email="synthetische-lange-empfangsadresse@example.test",
        recipient_names=["Ada Beispiel"],
        dedupe_key="a3-test",
        subject=batch.subject,
        body_text=batch.body,
        status="failed",
    )
    username = f"a3-gesperrt-{suffix}"
    ActorFactory(username=username, first_name="Ada", last_name="Beispielkonto")
    LoginAttempt.objects.create(
        client_key=f"user:{login_user_key(username)}", failure_timestamps=[timezone.now().timestamp()] * 5
    )
    return {"camp": camp.pk, "person": person.pk, "run": run.pk, "batch": batch.pk, "locked": username}


def _add_balances(camp):
    for name, amount in (("Anna", "39.90"), ("Britta", "1234.56"), ("Clara", "1234567.89")):
        person = ParticipantFactory(camp=camp, first_name=name, last_name="Beispiel" * 10, actual_nights=0)
        PaymentFactory(participant=person, amount=Decimal(amount))
    person = ParticipantFactory(camp=camp, first_name="Anton", last_name="Muster", actual_nights=0)
    ChargeFactory(participant=person, unit_price=Decimal("39.90"))


def row_identity_edge_cases():
    data = row_identity_cases(include_balances=True)
    camp = Camp.objects.get(pk=data["camp"])
    batch = EmailBatch.objects.get(pk=data["batch"])
    EmailDelivery.objects.create(
        batch=batch,
        recipient_email="organisation.teilnehmerabrechnungen.ferienlager.sommer@verwaltung.example.test",
        recipient_names=["Alexandra Beispiel", "Maximilian Mustermann", "Hanna Beispiel"],
        dedupe_key="a3-long",
        subject=batch.subject,
        body_text=batch.body,
        status="failed",
    )
    for start, end in ((time(13, 30), None), (None, time(13, 30)), (time(0), time(14)), (None, None)):
        Shift.objects.create(camp=camp, name="Abenddienst", date=timezone.localdate(), start_time=start, end_time=end)
    for _ in range(2):
        Shift.objects.create(camp=camp, name="Küchendienst", date=timezone.localdate(), start_time=time(10))
    return data
