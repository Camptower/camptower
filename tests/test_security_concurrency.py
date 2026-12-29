from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from threading import Barrier, Event, Lock, local
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import DataError, IntegrityError, close_old_connections, connection, connections, transaction
from django.db.models import QuerySet
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from billing import services as billing_services
from billing import views as billing_views
from billing.email_forms import InformationEmailForm
from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME
from billing.models import (
    BookingAuditLog,
    Camp,
    CampAnnouncement,
    Charge,
    CreditPayout,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
    Expense,
    ExpenseAllocation,
    FirstAdminBootstrapLock,
    MealBookingOverride,
    MealOrder,
    MealSignup,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    PaymentAuditLog,
    PriceRule,
)
from billing.services import (
    approve_shared_expense,
    calculate_participant_settlement,
    charge_audit_snapshot,
    create_credit_payout,
    create_manual_charge,
    payment_audit_snapshot,
    restore_booking_from_audit_log,
    restore_payment_from_audit_log,
)
from tests.factories import (
    CampFactory,
    ChargeFactory,
    ExpenseFactory,
    ParticipantFactory,
    PaymentFactory,
    PriceRuleFactory,
    SuperUserFactory,
)
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db(transaction=True)


def _require_postgresql() -> None:
    if connection.vendor != "postgresql":
        pytest.skip("Regression requires PostgreSQL database semantics")


def _postgresql_credit_payout(amount: Decimal, *, camp=None):
    participant = ParticipantFactory(camp=camp) if camp is not None else ParticipantFactory()
    ChargeFactory(participant=participant, kind=Charge.Kind.OTHER, unit_price=Decimal("100.00"))
    PaymentFactory(participant=participant, amount=Decimal("150.00"))
    payout = CreditPayout(
        participant=participant,
        amount=amount,
        method=CreditPayout.Method.CASH,
        created_by=SuperUserFactory(),
        idempotency_key=uuid4(),
    )
    return participant, payout


def _pause_after_first_state_read(state_reader, initial_read, continue_event):
    """Pause only the first booking lookup so the locked recheck can run independently."""
    state_lock = Lock()
    state_calls = 0

    def pause_after_initial_state_read(*args, **kwargs):
        nonlocal state_calls
        state = state_reader(*args, **kwargs)
        with state_lock:
            state_calls += 1
            is_initial_read = state_calls == 1
        if is_initial_read:
            initial_read.set()
            assert continue_event.wait(timeout=10)
        return state

    return pause_after_initial_state_read


def _pause_state_read(state_reader, initial_read, continue_event):
    """Coordinate the retraction read with the independently committed change."""

    def pause_after_initial_state_read(*args, **kwargs):
        state = state_reader(*args, **kwargs)
        initial_read.set()
        assert continue_event.wait(timeout=10)
        return state

    return pause_after_initial_state_read


def test_expense_approval_waits_for_camp_settlement_lock(monkeypatch):
    _require_postgresql()
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    expense = ExpenseFactory(
        camp=camp,
        participant=participant,
        amount=Decimal("100.00"),
        allocation_method=Expense.AllocationMethod.ALL_ACTIVE,
        status=Expense.Status.PENDING,
    )
    approval_lock_attempted = Event()
    approval_finished = Event()
    approval_thread = local()
    observed_lock_models = []
    observed_lock_models_guard = Lock()
    real_select_for_update = QuerySet.select_for_update

    def observe_approval_lock_order(queryset, *args, **kwargs):
        if getattr(approval_thread, "active", False):
            with observed_lock_models_guard:
                observed_lock_models.append(queryset.model)
            approval_lock_attempted.set()
        return real_select_for_update(queryset, *args, **kwargs)

    monkeypatch.setattr(QuerySet, "select_for_update", observe_approval_lock_order)

    def approve_expense():
        close_old_connections()
        try:
            stale_expense = Expense.objects.get(pk=expense.pk)
            approval_thread.active = True
            approve_shared_expense(stale_expense, approved_by=None)
        finally:
            approval_finished.set()
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        with transaction.atomic():
            Camp.objects.select_for_update().get(pk=camp.pk)
            approval_future = executor.submit(approve_expense)
            assert approval_lock_attempted.wait(timeout=10)
            with observed_lock_models_guard:
                assert observed_lock_models == [Camp]
            assert not approval_finished.is_set()
            snapshot = billing_services.create_settlement_run(camp, None).settlements.get()
            assert snapshot.total_due == snapshot.total_advanced == Decimal("0.00")

        approval_future.result(timeout=10)

    expense.refresh_from_db()
    snapshot.refresh_from_db()
    assert snapshot.total_due == snapshot.total_advanced == Decimal("0.00")
    current = billing_services.create_settlement_run(camp, None).settlements.get()
    assert current.total_due == current.total_advanced == Decimal("100.00")
    assert observed_lock_models == [Camp, Expense]
    assert expense.status == Expense.Status.APPROVED
    assert list(ExpenseAllocation.objects.filter(expense=expense).values_list("participant_id", "amount")) == [
        (participant.pk, Decimal("100.00")),
    ]


def test_credit_payout_postgresql_normalizes_three_decimal_cents_and_keeps_settlement_consistent():
    _require_postgresql()
    participant, payout = _postgresql_credit_payout(Decimal("0.011"))

    CreditPayout.objects.bulk_create([payout])

    stored_payout = CreditPayout.objects.get(idempotency_key=payout.idempotency_key)
    settlement = calculate_participant_settlement(participant)
    assert stored_payout.amount == Decimal("0.01")
    assert settlement.total_payouts == Decimal("0.01")
    assert settlement.balance == Decimal("-49.99")


@pytest.mark.parametrize("invalid_amount", [Decimal("0.001"), Decimal("0.00"), Decimal("-0.01")])
def test_credit_payout_postgresql_rejects_values_invalid_after_numeric_coercion(invalid_amount):
    _require_postgresql()
    _participant, payout = _postgresql_credit_payout(invalid_amount)

    with pytest.raises(IntegrityError), transaction.atomic():
        CreditPayout.objects.bulk_create([payout])

    assert not CreditPayout.objects.filter(idempotency_key=payout.idempotency_key).exists()


def test_credit_payout_postgresql_rejects_numeric_overflow():
    _require_postgresql()
    _participant, payout = _postgresql_credit_payout(Decimal("100000000.00"))

    with pytest.raises(DataError), transaction.atomic():
        CreditPayout.objects.bulk_create([payout])

    assert not CreditPayout.objects.filter(idempotency_key=payout.idempotency_key).exists()


def test_payment_restore_has_one_winner_across_postgresql_connections():
    _require_postgresql()
    admin = SuperUserFactory(username="payment-restore-race-admin")
    payment = PaymentFactory(amount=Decimal("42.50"), paid_on=date(2026, 7, 3), method="Überweisung", note="Original")
    payment.deleted_at = timezone.now()
    payment.deleted_by = admin
    payment.save(update_fields=["deleted_at", "deleted_by"])
    deletion_log = PaymentAuditLog.objects.create(
        participant=payment.participant,
        payment=payment,
        changed_by=admin,
        action=PaymentAuditLog.Action.DELETED,
        before=payment_audit_snapshot(payment),
        after={},
    )
    original_participant = payment.participant
    start_calls = Barrier(2)

    def restore_once() -> str:
        close_old_connections()
        try:
            stale_log = PaymentAuditLog.objects.select_related("payment").get(pk=deletion_log.pk)
            start_calls.wait(timeout=10)
            try:
                restore_payment_from_audit_log(stale_log, admin)
            except ValidationError:
                return "validation_error"
            return "restored"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = sorted(executor.map(lambda _worker: restore_once(), (1, 2)))

    payment.refresh_from_db()
    assert results == ["restored", "validation_error"]
    assert payment.deleted_at is None
    assert payment.participant == original_participant
    assert payment.amount == Decimal("42.50")
    assert payment.paid_on.isoformat() == "2026-07-03"
    assert payment.method == "Überweisung"
    assert payment.note == "Original"
    assert PaymentAuditLog.objects.filter(action=PaymentAuditLog.Action.RESTORED).count() == 1
    assert calculate_participant_settlement(original_participant).total_paid == Decimal("42.50")


def test_booking_restore_has_one_winner_across_postgresql_connections():
    _require_postgresql()
    admin = SuperUserFactory(username="booking-restore-race-admin")
    charge = ChargeFactory(unit_price=Decimal("12.50"))
    charge.deleted_at = timezone.now()
    charge.deleted_by = admin
    charge.save(update_fields=["deleted_at", "deleted_by"])
    deletion_log = BookingAuditLog.objects.create(
        participant=charge.participant,
        charge=charge,
        changed_by=admin,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(charge),
        after={},
    )
    start_calls = Barrier(2)

    def restore_once() -> str:
        close_old_connections()
        try:
            stale_log = BookingAuditLog.objects.select_related("charge").get(pk=deletion_log.pk)
            start_calls.wait(timeout=10)
            try:
                with transaction.atomic():
                    restore_booking_from_audit_log(stale_log, admin)
            except ValidationError:
                return "validation_error"
            return "restored"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = sorted(executor.map(lambda _worker: restore_once(), (1, 2)))

    charge.refresh_from_db()
    assert results == ["restored", "validation_error"]
    assert charge.deleted_at is None
    assert BookingAuditLog.objects.filter(charge=charge, action=BookingAuditLog.Action.RESTORED).count() == 1


def test_quick_booking_replay_is_idempotent_across_postgresql_connections(kiosk_client, monkeypatch):
    _require_postgresql()
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    rule = PriceRuleFactory(camp=camp, kind=PriceRule.Kind.DRINK, name="Wasser")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    rendered_response = kiosk_client.get(reverse("kiosk-home"))
    token = rendered_response.context["quick_booking_token"]
    session_key = kiosk_client.session.session_key
    kiosk_access_cookie = kiosk_client.cookies[KIOSK_ACCESS_COOKIE_NAME].value
    authorization_lock_barrier = Barrier(2)
    real_lock_booking_authorization_dependencies = billing_views._lock_booking_authorization_dependencies

    def synchronize_before_authorization_lock(*args, **kwargs):
        authorization_lock_barrier.wait(timeout=10)
        return real_lock_booking_authorization_dependencies(*args, **kwargs)

    monkeypatch.setattr(
        billing_views,
        "_lock_booking_authorization_dependencies",
        synchronize_before_authorization_lock,
    )

    def submit_once() -> int:
        close_old_connections()
        client = Client()
        client.cookies[settings.SESSION_COOKIE_NAME] = session_key
        client.cookies[KIOSK_ACCESS_COOKIE_NAME] = kiosk_access_cookie
        try:
            return client.post(
                reverse("kiosk-home"),
                {
                    "action": "quick",
                    "quick-price_rule": rule.pk,
                    "quick-quantity": 1,
                    "quick-booking-token": token,
                },
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(executor.map(lambda _worker: submit_once(), (1, 2)))

    assert statuses == [302, 302]
    charge = Charge.objects.get(kiosk_confirmation_nonce__isnull=False)
    assert charge.participant == participant
    assert charge.kind == Charge.Kind.DRINK
    assert charge.quantity == Decimal("1")
    assert charge.unit_price == rule.unit_price


def test_credit_payout_same_key_different_participants_has_one_winner(monkeypatch):
    _require_postgresql()
    camp = CampFactory(name="Credit-Payout-Race", year=2025)
    participant_a, _payout_a = _postgresql_credit_payout(Decimal("30.00"), camp=camp)
    participant_b, _payout_b = _postgresql_credit_payout(Decimal("30.00"), camp=camp)
    admin = SuperUserFactory(username="credit-payout-race-admin")
    key = uuid4()
    final_insert_barrier = Barrier(2)
    real_create = CreditPayout.objects.create

    def synchronize_final_insert(*args, **kwargs):
        final_insert_barrier.wait(timeout=10)
        return real_create(*args, **kwargs)

    monkeypatch.setattr(CreditPayout.objects, "create", synchronize_final_insert)

    def submit_once(participant_id: int):
        close_old_connections()
        try:
            try:
                payout = create_credit_payout(
                    participant_id,
                    Decimal("30.00"),
                    CreditPayout.Method.CASH,
                    admin,
                    key,
                )
            except ValidationError as error:
                return "validation_error", str(error)
            except IntegrityError as error:
                return "integrity_error", str(error)
            return "created", payout.pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit_once, (participant_a.pk, participant_b.pk)))

    assert sorted(result[0] for result in results) == ["created", "validation_error"]
    assert all("anderen Zahlungskonto" in result[1] for result in results if result[0] == "validation_error")
    assert not any(result[0] == "integrity_error" for result in results)
    assert CreditPayout.objects.filter(idempotency_key=key).count() == 1


def test_manual_charge_revalidates_after_concurrent_camp_period_change(monkeypatch):
    _require_postgresql()
    camp = CampFactory(starts_on=date(2025, 7, 1), ends_on=date(2025, 7, 4))
    participant = ParticipantFactory(camp=camp)
    rule = PriceRuleFactory(camp=camp)
    camp_update_locked = Event()
    allow_camp_update_commit = Event()
    booking_reached_camp_lock = Event()
    booking_finished = Event()
    real_lock_manual_charge_camp = billing_services._lock_manual_charge_camp

    def signal_before_camp_lock(camp_id):
        booking_reached_camp_lock.set()
        return real_lock_manual_charge_camp(camp_id)

    monkeypatch.setattr(billing_services, "_lock_manual_charge_camp", signal_before_camp_lock)

    def create_booking():
        close_old_connections()
        try:
            try:
                create_manual_charge(
                    participant,
                    rule,
                    quantity=1,
                    description="Parallel",
                    occurred_on=date(2025, 7, 2),
                )
            except ValidationError as error:
                return "rejected", error.code
            return "created", None
        finally:
            booking_finished.set()
            connections.close_all()

    def update_camp_period():
        close_old_connections()
        try:
            with transaction.atomic():
                locked_camp = Camp.objects.select_for_update().get(pk=camp.pk)
                locked_camp.starts_on = date(2025, 7, 3)
                locked_camp.save(update_fields=["starts_on", "updated_at"])
                camp_update_locked.set()
                assert allow_camp_update_commit.wait(timeout=10)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        update_future = executor.submit(update_camp_period)
        assert camp_update_locked.wait(timeout=10)
        booking_future = executor.submit(create_booking)
        assert booking_reached_camp_lock.wait(timeout=10)
        assert not booking_finished.wait(timeout=0.5)
        allow_camp_update_commit.set()
        update_future.result(timeout=10)
        booking_result = booking_future.result(timeout=10)

    assert booking_result == ("rejected", "manual_charge_date_outside_camp")
    assert not Charge.objects.filter(participant=participant).exists()
    camp.refresh_from_db()
    assert camp.starts_on == date(2025, 7, 3)


def test_first_admin_bootstrap_allows_only_one_winner_across_postgresql_connections(monkeypatch, settings):
    import secrets

    _require_postgresql()
    settings.FIRST_ADMIN_SETUP_TOKEN = secrets.token_urlsafe(32)
    FirstAdminBootstrapLock.objects.all().delete()
    initial_check_barrier = Barrier(2)
    exists_calls = 0
    exists_lock = Lock()
    real_exists = User.objects.exists

    def synchronized_empty_check() -> bool:
        nonlocal exists_calls
        result = real_exists()
        with exists_lock:
            exists_calls += 1
            call_number = exists_calls
        if call_number <= 2 and not result:
            initial_check_barrier.wait(timeout=10)
        return result

    monkeypatch.setattr(User.objects, "exists", synchronized_empty_check)

    def submit_setup(username: str) -> int:
        close_old_connections()
        try:
            return (
                Client()
                .post(
                    reverse("setup"),
                    {
                        "setup_token": settings.FIRST_ADMIN_SETUP_TOKEN,
                        "username": username,
                        "email": f"{username}@example.org",
                        "password1": "strong-test-pass-123",
                        "password2": "strong-test-pass-123",
                    },
                )
                .status_code
            )
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(executor.map(submit_setup, ("race-admin-a", "race-admin-b")))

    assert statuses == [200, 302]
    assert User.objects.count() == 1
    assert FirstAdminBootstrapLock.objects.filter(pk=1).exists()


@pytest.mark.parametrize("pin_kind", ["participant", "family_member"])
def test_pin_failure_counter_is_atomic_across_postgresql_connections(pin_kind):
    _require_postgresql()
    participant = ParticipantFactory()
    if pin_kind == "participant":
        pin = participant.pin
        pin.set_pin("2468")
        pin.save()
        pin_model = ParticipantPin
    else:
        family_member = ParticipantFamilyMember.objects.create(
            guardian=participant,
            first_name="Kind",
            last_name="Muster",
            role=ParticipantFamilyMember.Role.COMPANION,
        )
        pin, _created = ParticipantFamilyMemberPin.objects.get_or_create(family_member=family_member)
        pin.set_pin("2468")
        pin.save()
        pin_model = ParticipantFamilyMemberPin

    pin_id = pin.pk
    loaded_barrier = Barrier(2)

    def submit_wrong_pin() -> bool:
        close_old_connections()
        try:
            stale_pin = pin_model.objects.get(pk=pin_id)
            loaded_barrier.wait(timeout=10)
            return stale_pin.check_pin("9999")
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: submit_wrong_pin(), range(2)))

    pin.refresh_from_db()
    assert results == [False, False]
    assert pin.failed_attempts == 2


def test_manual_close_committed_after_initial_read_blocks_concurrent_meal_booking(kiosk_client, monkeypatch):
    _require_postgresql()
    today = timezone.localdate()
    meal_date = today + timedelta(days=2)
    camp = CampFactory(starts_on=today, ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("7.00"),
    )
    manager = User.objects.create_superuser(username="meal-manager-booking", password="test-password")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    initial_state_read = Event()
    continue_booking = Event()
    from billing import views

    real_meal_booking_state = views.meal_booking_state
    monkeypatch.setattr(
        views,
        "meal_booking_state",
        _pause_after_first_state_read(real_meal_booking_state, initial_state_read, continue_booking),
    )

    def submit_booking() -> int:
        close_old_connections()
        try:
            return kiosk_client.post(
                reverse("kiosk-home"),
                {
                    "action": "meal",
                    "meal-meal_dates": [meal_date.isoformat()],
                    "meal-meal": MealSignup.Meal.DINNER,
                    "meal-variant": MealSignup.Variant.NORMAL,
                    "meal-target": [f"participant-{participant.pk}"],
                    f"meal-variant-participant-{participant.pk}": MealSignup.Variant.NORMAL,
                },
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        booking_future = executor.submit(submit_booking)
        assert initial_state_read.wait(timeout=10)
        manager_client = Client()
        manager_client.force_login(manager)
        try:
            response = manager_client.post(
                reverse("meal-booking-override", args=[camp.pk]),
                {
                    "meal_date": meal_date.isoformat(),
                    "meal": MealSignup.Meal.DINNER,
                    "state": MealBookingOverride.State.CLOSED,
                },
            )
        finally:
            continue_booking.set()
        booking_status = booking_future.result(timeout=10)

    assert response.status_code == 302
    assert booking_status == 302
    assert MealBookingOverride.objects.filter(
        camp=camp,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        state=MealBookingOverride.State.CLOSED,
    ).exists()
    assert not MealSignup.objects.filter(participant=participant, meal_date=meal_date).exists()
    assert not Charge.objects.filter(participant=participant, occurred_on=meal_date).exists()


def test_manual_close_committed_after_initial_read_blocks_concurrent_meal_retraction(kiosk_client, monkeypatch):
    _require_postgresql()
    today = timezone.localdate()
    meal_date = today + timedelta(days=2)
    camp = CampFactory(starts_on=today, ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=meal_date,
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    manager = User.objects.create_superuser(username="meal-manager-retraction", password="test-password")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    initial_state_read = Event()
    continue_retraction = Event()
    from billing import services

    real_meal_booking_state = services.meal_booking_state

    monkeypatch.setattr(
        services,
        "meal_booking_state",
        _pause_state_read(real_meal_booking_state, initial_state_read, continue_retraction),
    )

    def submit_retraction() -> int:
        close_old_connections()
        try:
            return kiosk_client.post(
                reverse("kiosk-home"),
                {"action": "meal_retract", "meal_signup_id": signup.pk},
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        retraction_future = executor.submit(submit_retraction)
        assert initial_state_read.wait(timeout=10)
        manager_client = Client()
        manager_client.force_login(manager)
        try:
            response = manager_client.post(
                reverse("meal-booking-override", args=[camp.pk]),
                {
                    "meal_date": meal_date.isoformat(),
                    "meal": MealSignup.Meal.DINNER,
                    "state": MealBookingOverride.State.CLOSED,
                },
            )
        finally:
            continue_retraction.set()
        retraction_status = retraction_future.result(timeout=10)

    signup.refresh_from_db()
    charge.refresh_from_db()
    assert response.status_code == 302
    assert retraction_status == 200
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None


def test_order_sent_after_initial_read_blocks_concurrent_meal_booking(kiosk_client, monkeypatch):
    _require_postgresql()
    today = timezone.localdate()
    meal_date = today + timedelta(days=1)
    camp = CampFactory(starts_on=today, ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("7.00"),
    )
    manager = User.objects.create_superuser(username="meal-manager-order-booking", password="test-password")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    initial_state_read = Event()
    continue_booking = Event()
    from billing import views

    real_meal_booking_state = views.meal_booking_state
    monkeypatch.setattr(
        views,
        "meal_booking_state",
        _pause_after_first_state_read(real_meal_booking_state, initial_state_read, continue_booking),
    )

    def submit_booking() -> int:
        close_old_connections()
        try:
            return kiosk_client.post(
                reverse("kiosk-home"),
                {
                    "action": "meal",
                    "meal-meal_dates": [meal_date.isoformat()],
                    "meal-meal": MealSignup.Meal.DINNER,
                    "meal-variant": MealSignup.Variant.NORMAL,
                    "meal-target": [f"participant-{participant.pk}"],
                    f"meal-variant-participant-{participant.pk}": MealSignup.Variant.NORMAL,
                },
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        booking_future = executor.submit(submit_booking)
        assert initial_state_read.wait(timeout=10)
        manager_client = Client()
        manager_client.force_login(manager)
        try:
            response = manager_client.post(reverse("meal-order-mark-sent", args=[camp.pk]))
        finally:
            continue_booking.set()
        booking_status = booking_future.result(timeout=10)

    assert response.status_code == 302
    assert booking_status == 302
    assert MealOrder.objects.filter(camp=camp, meal_date=meal_date, is_sent=True).exists()
    assert not MealSignup.objects.filter(participant=participant, meal_date=meal_date).exists()
    assert not Charge.objects.filter(participant=participant, occurred_on=meal_date).exists()


def test_order_sent_after_initial_read_blocks_concurrent_meal_retraction(kiosk_client, monkeypatch):
    _require_postgresql()
    today = timezone.localdate()
    meal_date = today + timedelta(days=1)
    camp = CampFactory(starts_on=today, ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=meal_date,
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    manager = User.objects.create_superuser(username="meal-manager-order-retraction", password="test-password")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    initial_state_read = Event()
    continue_retraction = Event()
    from billing import services

    real_meal_booking_state = services.meal_booking_state

    monkeypatch.setattr(
        services,
        "meal_booking_state",
        _pause_state_read(real_meal_booking_state, initial_state_read, continue_retraction),
    )

    def submit_retraction() -> int:
        close_old_connections()
        try:
            return kiosk_client.post(
                reverse("kiosk-home"),
                {"action": "meal_retract", "meal_signup_id": signup.pk},
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        retraction_future = executor.submit(submit_retraction)
        assert initial_state_read.wait(timeout=10)
        manager_client = Client()
        manager_client.force_login(manager)
        try:
            response = manager_client.post(reverse("meal-order-mark-sent", args=[camp.pk]))
        finally:
            continue_retraction.set()
        retraction_status = retraction_future.result(timeout=10)

    signup.refresh_from_db()
    charge.refresh_from_db()
    assert response.status_code == 302
    assert retraction_status == 200
    assert MealOrder.objects.filter(camp=camp, meal_date=meal_date, is_sent=True).exists()
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None


def test_marking_order_sent_waits_for_booking_camp_lock(kiosk_client, monkeypatch):
    _require_postgresql()
    today = timezone.localdate()
    meal_date = today + timedelta(days=1)
    camp = CampFactory(starts_on=today, ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("7.00"),
    )
    manager = User.objects.create_superuser(username="meal-manager-order-lock", password="test-password")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    booking_holds_camp_lock = Event()
    release_booking = Event()
    order_camp_lock_attempted = Event()
    request_context = local()
    from billing import views

    real_lock_kiosk_price_rules = views._lock_kiosk_price_rules
    real_fetch_all = QuerySet._fetch_all

    def pause_booking_after_authoritative_state_check(locked_camp):
        booking_holds_camp_lock.set()
        assert release_booking.wait(timeout=10)
        return real_lock_kiosk_price_rules(locked_camp)

    def observe_order_camp_lock(queryset):
        if (
            getattr(request_context, "is_order_request", False)
            and queryset._result_cache is None
            and queryset.query.select_for_update
            and queryset.model.__name__ == "Camp"
        ):
            order_camp_lock_attempted.set()
        real_fetch_all(queryset)

    monkeypatch.setattr(views, "_lock_kiosk_price_rules", pause_booking_after_authoritative_state_check)
    monkeypatch.setattr(QuerySet, "_fetch_all", observe_order_camp_lock)

    def submit_booking() -> int:
        close_old_connections()
        try:
            return kiosk_client.post(
                reverse("kiosk-home"),
                {
                    "action": "meal",
                    "meal-meal_dates": [meal_date.isoformat()],
                    "meal-meal": MealSignup.Meal.DINNER,
                    "meal-variant": MealSignup.Variant.NORMAL,
                    "meal-target": [f"participant-{participant.pk}"],
                    f"meal-variant-participant-{participant.pk}": MealSignup.Variant.NORMAL,
                },
            ).status_code
        finally:
            connections.close_all()

    def submit_order() -> int:
        close_old_connections()
        request_context.is_order_request = True
        manager_client = Client()
        manager_client.force_login(manager)
        try:
            return manager_client.post(reverse("meal-order-mark-sent", args=[camp.pk])).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        booking_future = executor.submit(submit_booking)
        assert booking_holds_camp_lock.wait(timeout=10)
        order_future = executor.submit(submit_order)
        try:
            assert order_camp_lock_attempted.wait(timeout=10)
            assert not order_future.done()
        finally:
            release_booking.set()
        assert booking_future.result(timeout=10) == 302
        assert order_future.result(timeout=10) == 302

    assert MealSignup.objects.filter(participant=participant, meal_date=meal_date).exists()
    assert MealOrder.objects.filter(camp=camp, meal_date=meal_date, is_sent=True).exists()


@pytest.mark.parametrize("kind", ["charge", "payment"])
def test_parallel_delete_creates_one_audit_entry_across_postgresql_connections(kind, monkeypatch):
    _require_postgresql()
    admin = SuperUserFactory(username=f"{kind}-delete-race-admin")
    if kind == "charge":
        record = ChargeFactory(unit_price=Decimal("12.50"))
        route_name = "charge-delete"
        audit_model = BookingAuditLog
        snapshot_name = "charge_audit_snapshot"
    else:
        record = PaymentFactory(amount=Decimal("12.50"))
        route_name = "payment-delete"
        audit_model = PaymentAuditLog
        snapshot_name = "payment_audit_snapshot"
    before_snapshot = getattr(billing_views, snapshot_name)
    stale_reads = Barrier(2)
    ready = Barrier(2)

    def synchronized_snapshot(value):
        result = before_snapshot(value)
        if not connection.in_atomic_block:
            stale_reads.wait(timeout=10)
        return result

    monkeypatch.setattr(billing_views, snapshot_name, synchronized_snapshot)
    clients = [Client(), Client()]
    for client in clients:
        client.force_login(admin)

    def delete_once(client):
        close_old_connections()
        try:
            ready.wait(timeout=10)
            return client.post(reverse(route_name, args=[record.pk])).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(executor.map(delete_once, clients))

    record.refresh_from_db()
    assert statuses == [302, 404]
    assert record.deleted_at is not None
    assert audit_model.objects.filter(action=audit_model.Action.DELETED).count() == 1


def test_simultaneous_confirmation_consumes_one_information_preview(client, logged_in_admin, monkeypatch):
    """Both requests read the same authorized session before racing to enqueue this preview."""
    _require_postgresql()
    person = ParticipantFactory(email="participant@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.save()
    url = reverse("information-email-compose", args=[person.camp_id])
    data = {
        "participants": [person.pk],
        "channels": "email",
        "show_in_kiosk": "on",
        "subject": "Briefing",
        "body": "Morgen um 9 Uhr.",
    }
    preview = client.post(url, {**data, "action": "preview"})
    token = preview.context["preview_token"]
    assert token
    session_key = client.session.session_key
    ready = Barrier(2)
    validate = InformationEmailForm.is_valid

    def validate_together(form):
        valid = validate(form)
        assert valid
        ready.wait(timeout=10)
        return valid

    monkeypatch.setattr(InformationEmailForm, "is_valid", validate_together)

    def confirm():
        close_old_connections()
        try:
            browser = Client()
            browser.cookies[settings.SESSION_COOKIE_NAME] = session_key
            return browser.post(url, {**data, "action": "confirm", "preview_token": token}).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(confirm) for _ in range(2)]
        assert sorted(result.result(timeout=15) for result in results) == [200, 302]

    assert EmailBatch.objects.count() == EmailDelivery.objects.count() == CampAnnouncement.objects.count() == 1


@pytest.mark.parametrize("kind", ["payment", "charge"])
@pytest.mark.parametrize("new_form", [False, True], ids=["retry", "two-intents"])
def test_concurrent_participant_entries_across_connections(client, logged_in_admin, kind, new_form, monkeypatch):
    """Submit the actual page and dialog endpoints in parallel after both forms validated."""
    if connection.vendor == "sqlite" and connection.is_in_memory_db():
        pytest.skip("Concurrent requests need PostgreSQL or file-backed SQLite")
    person = ParticipantFactory()
    url = reverse(f"{kind}-create", args=[person.pk])
    if kind == "payment":
        form_class = billing_views.PaymentForm
        values = {"amount": "5", "paid_on": "2026-07-02"}
        entries = person.payments
    else:
        form_class = billing_views.ChargeForm
        values = {"kind": "other", "description": "Material", "quantity": "1", "unit_price": "5", "foerdersatz": "0"}
        entries = person.charges

    def open_form():
        form = client.get(url).context["form"]
        return {**values, **{field.name: field.value() for field in form.hidden_fields()}}

    first = open_form()
    second = open_form() if new_form else first
    session_key = client.session.session_key
    ready = Barrier(2)
    validate = form_class.is_valid

    def validate_together(form):
        valid = validate(form)
        assert valid
        ready.wait(timeout=10)
        return valid

    monkeypatch.setattr(form_class, "is_valid", validate_together)

    def post(data, accept):
        close_old_connections()
        try:
            browser = Client()
            browser.cookies[settings.SESSION_COOKIE_NAME] = session_key
            return browser.post(url, data, HTTP_ACCEPT=accept).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        page = pool.submit(post, first, "text/html")
        dialog = pool.submit(post, second, "application/json")
        assert (page.result(timeout=15), dialog.result(timeout=15)) == (302, 200)

    assert entries.filter(deleted_at=None).count() == (2 if new_form else 1)
    due = Decimal("10.00") if new_form else Decimal("5.00")
    assert calculate_participant_settlement(person).balance == (-due if kind == "payment" else due)


def test_entry_retry_waits_for_payment_deletion_without_blocking_its_audit(client, logged_in_admin, monkeypatch):
    """The participant lock must allow the deleting transaction's deferred audit FK check."""
    _require_postgresql()
    person = ParticipantFactory()
    url = reverse("payment-create", args=[person.pk])
    token = client.get(url).context["form"]["entry_token"].value()
    data = {"amount": "5", "paid_on": "2026-07-02", "entry_token": token}
    assert client.post(url, data).status_code == 302
    payment = person.payments.get()
    retry_client = Client()
    retry_client.cookies[settings.SESSION_COOKIE_NAME] = client.session.session_key
    reaching_payment = Event()
    select_for_update = QuerySet.select_for_update

    def observe_lock(queryset, *args, **kwargs):
        if queryset.model is type(payment):
            reaching_payment.set()
        return select_for_update(queryset, *args, **kwargs)

    def retry():
        try:
            return retry_client.post(url, data, HTTP_ACCEPT="application/json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            assert client.post(reverse("payment-delete", args=[payment.pk])).status_code == 302
            monkeypatch.setattr(QuerySet, "select_for_update", observe_lock)
            replay = pool.submit(retry)
            assert reaching_payment.wait(timeout=10)
        assert replay.result(timeout=10) == 422
    assert person.payments.get().deleted_at is not None
    assert payment.audit_logs.get().action == PaymentAuditLog.Action.DELETED
