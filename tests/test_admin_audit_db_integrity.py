import importlib
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

import billing.admin as billing_admin
from billing.models import (
    BookingAuditLog,
    Charge,
    CreditPayout,
    Expense,
    Payment,
    PaymentAuditLog,
)
from billing.permissions import EDITOR_GROUP
from billing.services import charge_audit_snapshot, payment_audit_snapshot
from tests.factories import (
    ActorFactory,
    ChargeFactory,
    ExpenseFactory,
    GroupFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    PaymentFactory,
    SuperUserActorFactory,
)


@pytest.mark.django_db
def test_charge_admin_disables_hard_delete_and_locks_soft_deleted_ledger_fields():
    admin_user = SuperUserActorFactory(username="charge-admin")
    active_charge = ChargeFactory(description="Aktive Buchung", unit_price=Decimal("12.00"))
    deleted_charge = ChargeFactory(
        participant=active_charge.participant,
        description="Gelöschte Buchung",
        unit_price=Decimal("15.00"),
        deleted_at=timezone.now(),
        deleted_by=admin_user,
    )
    request = RequestFactory().get("/admin/billing/charge/")
    request.user = admin_user
    charge_admin = billing_admin.ChargeAdmin(Charge, AdminSite())

    assert charge_admin.has_delete_permission(request) is False
    assert charge_admin.has_delete_permission(request, active_charge) is False
    assert charge_admin.has_delete_permission(request, deleted_charge) is False

    ledger_fields = {
        "participant",
        "family_member",
        "kiosk_booked_by",
        "kind",
        "description",
        "quantity",
        "unit_price",
        "foerdersatz",
        "occurred_on",
    }
    assert set(charge_admin.get_readonly_fields(request)).isdisjoint(ledger_fields)
    assert set(charge_admin.get_readonly_fields(request, active_charge)).isdisjoint(ledger_fields)
    assert set(charge_admin.get_readonly_fields(request, deleted_charge)) >= (
        ledger_fields | {"deleted_at", "deleted_by"}
    )


@pytest.mark.django_db
def test_deleted_charge_admin_change_is_read_only_and_active_remains_editable(client):
    admin_user = SuperUserActorFactory(username="charge-form-admin")
    participant = ParticipantFactory()
    other_participant = ParticipantFactory(camp=participant.camp)
    family_member = ParticipantFamilyMemberFactory(guardian=participant)
    active_charge = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Aktiv Original",
        quantity=Decimal("1.00"),
        unit_price=Decimal("8.00"),
        foerdersatz=Decimal("0.2500"),
        occurred_on=date(2025, 7, 2),
    )
    deleted_charge = ChargeFactory(
        participant=participant,
        family_member=family_member,
        kiosk_booked_by=participant,
        kind=Charge.Kind.DRINK,
        description="Gelöscht Original",
        quantity=Decimal("2.00"),
        unit_price=Decimal("3.50"),
        foerdersatz=Decimal("0.5000"),
        occurred_on=date(2025, 7, 3),
        deleted_at=timezone.now(),
        deleted_by=admin_user,
    )
    client.force_login(admin_user)

    get_response = client.get(reverse("admin:billing_charge_change", args=[deleted_charge.pk]))
    assert get_response.status_code == 200
    body = get_response.content.decode()
    for field_name in (
        "participant",
        "family_member",
        "kiosk_booked_by",
        "kind",
        "description",
        "quantity",
        "unit_price",
        "foerdersatz",
        "occurred_on",
    ):
        assert f'name="{field_name}"' not in body

    post_deleted = client.post(
        reverse("admin:billing_charge_change", args=[deleted_charge.pk]),
        {
            "participant": other_participant.pk,
            "family_member": "",
            "kiosk_booked_by": other_participant.pk,
            "kind": Charge.Kind.OTHER,
            "description": "Manipuliert",
            "quantity": "9.00",
            "unit_price": "99.99",
            "foerdersatz": "0.9000",
            "occurred_on": "2030-01-02",
            "_save": "Speichern",
        },
    )
    deleted_charge.refresh_from_db()
    assert post_deleted.status_code == 302
    assert deleted_charge.participant == participant
    assert deleted_charge.family_member == family_member
    assert deleted_charge.kiosk_booked_by == participant
    assert deleted_charge.kind == Charge.Kind.DRINK
    assert deleted_charge.description == "Gelöscht Original"
    assert deleted_charge.quantity == Decimal("2.00")
    assert deleted_charge.unit_price == Decimal("3.50")
    assert deleted_charge.foerdersatz == Decimal("0.5000")
    assert deleted_charge.occurred_on == date(2025, 7, 3)

    post_active = client.post(
        reverse("admin:billing_charge_change", args=[active_charge.pk]),
        {
            "participant": participant.pk,
            "family_member": "",
            "kind": Charge.Kind.OTHER,
            "description": "Aktiv Korrigiert",
            "quantity": "3.00",
            "unit_price": "9.50",
            "foerdersatz": "0.1000",
            "occurred_on": "2025-07-04",
            "_save": "Speichern",
        },
    )
    active_charge.refresh_from_db()
    assert post_active.status_code == 302
    assert active_charge.kind == Charge.Kind.OTHER
    assert active_charge.description == "Aktiv Korrigiert"
    assert active_charge.quantity == Decimal("3.00")
    assert active_charge.unit_price == Decimal("9.50")
    assert active_charge.foerdersatz == Decimal("0.1000")
    assert active_charge.occurred_on == date(2025, 7, 4)


@pytest.mark.django_db
def test_non_admin_cannot_execute_charge_admin_soft_delete_or_restore():
    editor = ActorFactory(username="charge-editor", is_staff=True)
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    active_charge = ChargeFactory(description="Bleibt aktiv")
    deleted_charge = ChargeFactory(
        participant=active_charge.participant,
        description="Bleibt gelöscht",
        deleted_at=timezone.now(),
        deleted_by=editor,
    )
    request = RequestFactory().post("/admin/billing/charge/")
    request.user = editor
    request._messages = MagicMock()
    charge_admin = billing_admin.ChargeAdmin(Charge, AdminSite())

    with pytest.raises(PermissionDenied):
        charge_admin.soft_delete_selected_charges(request, Charge.objects.filter(pk=active_charge.pk))
    with pytest.raises(PermissionDenied):
        charge_admin.restore_selected_charges(request, Charge.objects.filter(pk=deleted_charge.pk))

    active_charge.refresh_from_db()
    deleted_charge.refresh_from_db()
    assert active_charge.deleted_at is None
    assert deleted_charge.deleted_at is not None
    assert BookingAuditLog.objects.count() == 0


@pytest.mark.django_db
def test_admin_charge_soft_delete_and_restore_actions_mutate_and_audit_cleanly():
    admin_user = SuperUserActorFactory(username="charge-action-admin")
    charge = ChargeFactory(description="Lagerbuchung", unit_price=Decimal("4.50"))
    expected_before_snapshot = charge_audit_snapshot(charge)
    request = RequestFactory().post("/admin/billing/charge/")
    request.user = admin_user
    request._messages = MagicMock()
    charge_admin = billing_admin.ChargeAdmin(Charge, AdminSite())

    charge_admin.soft_delete_selected_charges(request, Charge.objects.filter(pk=charge.pk))

    charge.refresh_from_db()
    delete_log = BookingAuditLog.objects.get(charge=charge, action=BookingAuditLog.Action.DELETED)
    assert charge.deleted_at is not None
    assert charge.deleted_by == admin_user
    assert delete_log.participant == charge.participant
    assert delete_log.changed_by == admin_user
    assert delete_log.before == expected_before_snapshot
    assert delete_log.after == {}

    request._messages.reset_mock()
    charge_admin.restore_selected_charges(request, Charge.objects.filter(pk=charge.pk))

    charge.refresh_from_db()
    restore_log = BookingAuditLog.objects.get(charge=charge, action=BookingAuditLog.Action.RESTORED)
    assert charge.deleted_at is None
    assert charge.deleted_by is None
    assert restore_log.participant == charge.participant
    assert restore_log.changed_by == admin_user
    assert restore_log.after == charge_audit_snapshot(charge)
    request._messages.add.assert_called_once()


@pytest.mark.django_db
def test_charge_admin_restore_handles_validation_error_cleanly_and_propagates_unexpected_error(monkeypatch):
    admin_user = SuperUserActorFactory(username="charge-restore-admin")
    valid_charge = ChargeFactory(description="Gültig", deleted_at=timezone.now(), deleted_by=admin_user)
    invalid_charge = ChargeFactory(
        participant=valid_charge.participant,
        description="Ungültig",
        deleted_at=timezone.now(),
        deleted_by=admin_user,
    )
    BookingAuditLog.objects.create(
        participant=valid_charge.participant,
        charge=valid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(valid_charge),
        after={},
    )
    BookingAuditLog.objects.create(
        participant=None,
        charge=invalid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(invalid_charge),
        after={},
    )
    request = RequestFactory().post("/admin/billing/charge/")
    request.user = admin_user
    request._messages = MagicMock()
    charge_admin = billing_admin.ChargeAdmin(Charge, AdminSite())

    charge_admin.restore_selected_charges(
        request, Charge.objects.filter(pk__in=[valid_charge.pk, invalid_charge.pk]).order_by("pk")
    )

    valid_charge.refresh_from_db()
    invalid_charge.refresh_from_db()
    assert valid_charge.deleted_at is None
    assert invalid_charge.deleted_at is not None
    assert BookingAuditLog.objects.filter(charge=valid_charge, action=BookingAuditLog.Action.RESTORED).exists()
    assert not BookingAuditLog.objects.filter(charge=invalid_charge, action=BookingAuditLog.Action.RESTORED).exists()
    request._messages.add.assert_called_once()

    # Verify unexpected errors are not swallowed by a broad `except Exception` and roll back the batch.
    valid_charge.deleted_at = timezone.now()
    valid_charge.deleted_by = admin_user
    valid_charge.save(update_fields=["deleted_at", "deleted_by"])
    BookingAuditLog.objects.create(
        participant=valid_charge.participant,
        charge=valid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(valid_charge),
        after={},
    )
    BookingAuditLog.objects.create(
        participant=invalid_charge.participant,
        charge=invalid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(invalid_charge),
        after={},
    )

    original_restore = billing_admin.restore_booking_from_audit_log

    def fail_on_second(audit_log, changed_by):
        if audit_log.charge_id == invalid_charge.pk:
            raise RuntimeError("unexpected database error")
        return original_restore(audit_log, changed_by)

    monkeypatch.setattr(billing_admin, "restore_booking_from_audit_log", fail_on_second)
    restore_count_before = BookingAuditLog.objects.filter(action=BookingAuditLog.Action.RESTORED).count()

    with pytest.raises(RuntimeError, match="unexpected database error"):
        charge_admin.restore_selected_charges(
            request, Charge.objects.filter(pk__in=[valid_charge.pk, invalid_charge.pk]).order_by("pk")
        )

    valid_charge.refresh_from_db()
    invalid_charge.refresh_from_db()
    assert valid_charge.deleted_at is not None
    assert invalid_charge.deleted_at is not None
    assert BookingAuditLog.objects.filter(action=BookingAuditLog.Action.RESTORED).count() == restore_count_before


@pytest.mark.django_db
def test_booking_audit_log_admin_permissions_and_readonly_fields():
    admin_user = SuperUserActorFactory(username="booking-audit-admin")
    charge = ChargeFactory()
    audit_log = BookingAuditLog.objects.create(
        participant=charge.participant,
        charge=charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before={},
        after={},
    )
    request = RequestFactory().get("/admin/billing/bookingauditlog/")
    request.user = admin_user
    audit_admin = billing_admin.BookingAuditLogAdmin(BookingAuditLog, AdminSite())

    assert audit_admin.has_add_permission(request) is False
    assert audit_admin.has_delete_permission(request) is False
    assert audit_admin.has_delete_permission(request, audit_log) is False
    assert audit_admin.has_change_permission(request) is False
    assert audit_admin.has_change_permission(request, audit_log) is False
    assert "restore_charges_from_audit_log" in audit_admin.actions
    assert set(audit_admin.readonly_fields) >= {
        "participant",
        "charge",
        "action",
        "changed_by",
        "before",
        "after",
        "created_at",
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("model", "object_name", "restore_action", "relation", "factory", "snapshot"),
    [
        (
            BookingAuditLog,
            "bookingauditlog",
            "restore_charges_from_audit_log",
            "charge",
            ChargeFactory,
            charge_audit_snapshot,
        ),
        (
            PaymentAuditLog,
            "paymentauditlog",
            "restore_payments_from_audit_log",
            "payment",
            PaymentFactory,
            payment_audit_snapshot,
        ),
    ],
)
def test_audit_log_admin_details_are_view_only_and_restore_action_remains(
    client, model, object_name, restore_action, relation, factory, snapshot
):
    admin_user = SuperUserActorFactory(username=f"{object_name}-view-admin")
    deleted_entry = factory(deleted_at=timezone.now(), deleted_by=admin_user)
    audit_log = model.objects.create(
        participant=deleted_entry.participant,
        changed_by=admin_user,
        action=model.Action.DELETED,
        before=snapshot(deleted_entry),
        **{relation: deleted_entry},
    )
    client.force_login(admin_user)

    change_url = reverse(f"admin:billing_{object_name}_change", args=[audit_log.pk])
    get_response = client.get(change_url)
    assert get_response.status_code == 200
    assert b'name="_save"' not in get_response.content
    assert b'name="_continue"' not in get_response.content

    post_response = client.post(change_url, {"_save": "Save"})
    assert post_response.status_code == 403
    list_url = reverse(f"admin:billing_{object_name}_changelist")
    list_response = client.get(list_url)
    assert list_response.status_code == 200
    assert f'value="{restore_action}"'.encode() in list_response.content
    deleted_entry.refresh_from_db()
    assert deleted_entry.deleted_at is not None
    restore_response = client.post(list_url, {"action": restore_action, "_selected_action": audit_log.pk, "index": "0"})
    assert restore_response.status_code == 302
    deleted_entry.refresh_from_db()
    assert deleted_entry.deleted_at is None
    assert model.objects.filter(action=model.Action.RESTORED, **{relation: deleted_entry}).exists()


@pytest.mark.django_db
def test_non_admin_cannot_restore_charges_from_booking_audit_log():
    editor = ActorFactory(username="booking-audit-editor", is_staff=True)
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    deleted_charge = ChargeFactory(deleted_at=timezone.now(), deleted_by=editor)
    audit_log = BookingAuditLog.objects.create(
        participant=deleted_charge.participant,
        charge=deleted_charge,
        changed_by=editor,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(deleted_charge),
        after={},
    )
    request = RequestFactory().post("/admin/billing/bookingauditlog/")
    request.user = editor
    request._messages = MagicMock()
    audit_admin = billing_admin.BookingAuditLogAdmin(BookingAuditLog, AdminSite())

    with pytest.raises(PermissionDenied):
        audit_admin.restore_charges_from_audit_log(request, BookingAuditLog.objects.filter(pk=audit_log.pk))

    deleted_charge.refresh_from_db()
    assert deleted_charge.deleted_at is not None
    assert BookingAuditLog.objects.count() == 1


@pytest.mark.django_db
def test_booking_audit_log_admin_restores_deleted_charge_and_skips_non_restorable_cleanly(monkeypatch):
    admin_user = SuperUserActorFactory(username="booking-audit-restore-admin")
    valid_charge = ChargeFactory(description="Wiederherstellbar", deleted_at=timezone.now(), deleted_by=admin_user)
    non_restorable_charge = ChargeFactory(
        participant=valid_charge.participant,
        description="Ohne Teilnehmer-Zuordnung",
        deleted_at=timezone.now(),
        deleted_by=admin_user,
    )
    active_charge = ChargeFactory(participant=valid_charge.participant, description="Bereits aktiv")
    valid_log = BookingAuditLog.objects.create(
        participant=valid_charge.participant,
        charge=valid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(valid_charge),
        after={},
    )
    invalid_log = BookingAuditLog.objects.create(
        participant=None,
        charge=non_restorable_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(non_restorable_charge),
        after={},
    )
    active_log = BookingAuditLog.objects.create(
        participant=active_charge.participant,
        charge=active_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(active_charge),
        after={},
    )
    restored_type_log = BookingAuditLog.objects.create(
        participant=valid_charge.participant,
        charge=valid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.RESTORED,
        before={},
        after={},
    )
    request = RequestFactory().post("/admin/billing/bookingauditlog/")
    request.user = admin_user
    request._messages = MagicMock()
    audit_admin = billing_admin.BookingAuditLogAdmin(BookingAuditLog, AdminSite())

    audit_admin.restore_charges_from_audit_log(
        request,
        BookingAuditLog.objects.filter(
            pk__in=[valid_log.pk, invalid_log.pk, active_log.pk, restored_type_log.pk]
        ).order_by("pk"),
    )

    valid_charge.refresh_from_db()
    non_restorable_charge.refresh_from_db()
    assert valid_charge.deleted_at is None
    assert valid_charge.deleted_by is None
    assert non_restorable_charge.deleted_at is not None
    assert BookingAuditLog.objects.filter(charge=valid_charge, action=BookingAuditLog.Action.RESTORED).count() == 2
    assert not BookingAuditLog.objects.filter(
        charge=non_restorable_charge, action=BookingAuditLog.Action.RESTORED
    ).exists()
    request._messages.add.assert_called_once()

    # Verify unexpected errors are not swallowed by a broad `except Exception` and roll back the batch.
    valid_charge.deleted_at = timezone.now()
    valid_charge.deleted_by = admin_user
    valid_charge.save(update_fields=["deleted_at", "deleted_by"])
    second_valid_log = BookingAuditLog.objects.create(
        participant=valid_charge.participant,
        charge=valid_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(valid_charge),
        after={},
    )
    second_invalid_log = BookingAuditLog.objects.create(
        participant=non_restorable_charge.participant,
        charge=non_restorable_charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before=charge_audit_snapshot(non_restorable_charge),
        after={},
    )

    original_restore = billing_admin.restore_booking_from_audit_log

    def fail_on_second(audit_log, changed_by):
        if audit_log.pk == second_invalid_log.pk:
            raise RuntimeError("unexpected audit restore failure")
        return original_restore(audit_log, changed_by)

    monkeypatch.setattr(billing_admin, "restore_booking_from_audit_log", fail_on_second)
    restore_count_before = BookingAuditLog.objects.filter(action=BookingAuditLog.Action.RESTORED).count()

    with pytest.raises(RuntimeError, match="unexpected audit restore failure"):
        audit_admin.restore_charges_from_audit_log(
            request,
            BookingAuditLog.objects.filter(pk__in=[second_valid_log.pk, second_invalid_log.pk]).order_by("pk"),
        )

    valid_charge.refresh_from_db()
    non_restorable_charge.refresh_from_db()
    assert valid_charge.deleted_at is not None
    assert non_restorable_charge.deleted_at is not None
    assert BookingAuditLog.objects.filter(action=BookingAuditLog.Action.RESTORED).count() == restore_count_before


@pytest.mark.django_db
def test_booking_audit_log_is_append_only():
    charge = ChargeFactory()
    audit_log = BookingAuditLog.objects.create(
        participant=charge.participant,
        charge=charge,
        action=BookingAuditLog.Action.UPDATED,
        before={"description": "Alt"},
        after={"description": "Neu"},
    )

    with pytest.raises(ValidationError):
        audit_log.save()
    audit_log.action = BookingAuditLog.Action.DELETED
    with pytest.raises(ValidationError):
        audit_log.save()
    with pytest.raises(ValidationError):
        audit_log.delete()
    with pytest.raises(ValidationError):
        BookingAuditLog.objects.filter(pk=audit_log.pk).update(action=BookingAuditLog.Action.DELETED)
    with pytest.raises(ValidationError):
        BookingAuditLog.objects.filter(pk=audit_log.pk).delete()

    audit_log.refresh_from_db()
    assert audit_log.action == BookingAuditLog.Action.UPDATED


@pytest.mark.django_db
def test_payment_audit_log_is_append_only():
    payment = PaymentFactory()
    audit_log = PaymentAuditLog.objects.create(
        participant=payment.participant,
        payment=payment,
        action=PaymentAuditLog.Action.DELETED,
        before={"amount": "10.00"},
        after={},
    )

    with pytest.raises(ValidationError):
        audit_log.save()
    audit_log.action = PaymentAuditLog.Action.RESTORED
    with pytest.raises(ValidationError):
        audit_log.save()
    with pytest.raises(ValidationError):
        audit_log.delete()
    with pytest.raises(ValidationError):
        PaymentAuditLog.objects.filter(pk=audit_log.pk).update(action=PaymentAuditLog.Action.RESTORED)
    with pytest.raises(ValidationError):
        PaymentAuditLog.objects.filter(pk=audit_log.pk).delete()

    audit_log.refresh_from_db()
    assert audit_log.action == PaymentAuditLog.Action.DELETED


@pytest.mark.django_db
def test_credit_payout_is_append_only_on_instance_and_queryset():
    payout = CreditPayout.objects.create(
        participant=ParticipantFactory(),
        amount=Decimal("15.00"),
        method=CreditPayout.Method.CASH,
        created_by=SuperUserActorFactory(username="payout-creator"),
        idempotency_key=uuid4(),
        note="Original",
    )

    with pytest.raises(ValidationError):
        payout.save()
    payout.note = "Manipuliert"
    with pytest.raises(ValidationError):
        payout.save()
    with pytest.raises(ValidationError):
        payout.delete()
    with pytest.raises(ValidationError):
        CreditPayout.objects.filter(pk=payout.pk).update(note="Manipuliert")
    with pytest.raises(ValidationError):
        CreditPayout.objects.filter(pk=payout.pk).delete()

    payout.refresh_from_db()
    assert payout.note == "Original"


@pytest.mark.django_db
def test_participant_delete_clears_audit_log_foreign_keys_via_set_null():
    admin_user = SuperUserActorFactory(username="participant-delete-admin")
    participant = ParticipantFactory()
    charge = ChargeFactory(participant=participant)
    payment = PaymentFactory(participant=participant)
    booking_log = BookingAuditLog.objects.create(
        participant=participant,
        charge=charge,
        changed_by=admin_user,
        action=BookingAuditLog.Action.DELETED,
        before={},
        after={},
    )
    payment_log = PaymentAuditLog.objects.create(
        participant=participant,
        payment=payment,
        changed_by=admin_user,
        action=PaymentAuditLog.Action.DELETED,
        before={},
        after={},
    )

    participant.delete()

    booking_log.refresh_from_db()
    payment_log.refresh_from_db()
    assert booking_log.participant_id is None
    assert booking_log.charge_id is None
    assert payment_log.participant_id is None
    assert payment_log.payment_id is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"quantity": Decimal("0.00")},
        {"quantity": Decimal("-1.00")},
        {"unit_price": Decimal("-0.01")},
        {"foerdersatz": Decimal("-0.0001")},
        {"foerdersatz": Decimal("1.0001")},
    ],
)
def test_charge_database_check_constraints_reject_invalid_values(invalid_fields):
    participant = ParticipantFactory()
    valid_charge = ChargeFactory(participant=participant)

    with pytest.raises(IntegrityError), transaction.atomic():
        Charge.objects.create(
            participant=participant,
            kind=Charge.Kind.OTHER,
            description="Ungültige Buchung",
            quantity=invalid_fields.get("quantity", Decimal("1.00")),
            unit_price=invalid_fields.get("unit_price", Decimal("10.00")),
            foerdersatz=invalid_fields.get("foerdersatz", Decimal("0")),
        )

    with pytest.raises(IntegrityError), transaction.atomic():
        Charge.objects.filter(pk=valid_charge.pk).update(**invalid_fields)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "valid_fields",
    [
        {"quantity": Decimal("0.01"), "unit_price": Decimal("0.00"), "foerdersatz": Decimal("0")},
        {"quantity": Decimal("0.01"), "unit_price": Decimal("0.00"), "foerdersatz": Decimal("1")},
    ],
)
def test_charge_database_check_constraints_accept_valid_boundaries(valid_fields):
    charge = ChargeFactory(**valid_fields)
    charge.refresh_from_db()

    assert charge.quantity == valid_fields["quantity"]
    assert charge.unit_price == valid_fields["unit_price"]
    assert charge.foerdersatz == valid_fields["foerdersatz"]


@pytest.mark.django_db
def test_payment_database_check_constraint_rejects_negative_and_accepts_zero():
    participant = ParticipantFactory()
    zero_payment = PaymentFactory(participant=participant, amount=Decimal("0.00"))
    zero_payment.refresh_from_db()
    assert zero_payment.amount == Decimal("0.00")

    with pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.create(
            participant=participant,
            amount=Decimal("-0.01"),
            paid_on=date(2025, 7, 1),
        )

    with pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.filter(pk=zero_payment.pk).update(amount=Decimal("-0.01"))


@pytest.mark.django_db
def test_expense_allows_negative_refund_amount():
    refund_expense = ExpenseFactory(amount=Decimal("-50.00"))
    refund_expense.refresh_from_db()
    assert refund_expense.amount == Decimal("-50.00")

    Expense.objects.filter(pk=refund_expense.pk).update(amount=Decimal("-75.00"))
    refund_expense.refresh_from_db()
    assert refund_expense.amount == Decimal("-75.00")


def test_default_database_enables_conn_health_checks():
    assert settings.DATABASES["default"].get("CONN_HEALTH_CHECKS") is True

    settings_module = importlib.import_module("config.settings")
    reloaded = importlib.reload(settings_module)
    assert reloaded.DATABASES["default"].get("CONN_HEALTH_CHECKS") is True
