from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from billing.forms import ExpenseAdminForm, SharedExpenseApprovalForm
from billing.models import CustomCostCenter, Expense
from billing.services import (
    approve_shared_expense,
    create_custom_cost_center,
    create_settlement_run,
    get_cost_center_evaluation,
    set_custom_cost_center_active,
)
from tests.factories import ActorFactory, CampFactory, ExpenseFactory, ParticipantFactory


@pytest.mark.django_db
def test_admin_can_create_custom_cost_center_and_name_is_immutable():
    camp = CampFactory()
    admin = ActorFactory()

    center = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=admin)

    assert center.camp == camp
    assert center.name == "Kletterausrüstung"
    assert center.is_active is True
    assert center.created_by == admin
    assert center.code.startswith("custom_")

    center.name = "Umbenannt"
    with pytest.raises(ValidationError, match="Name"):
        center.save()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        "Unterkunft/Verpflegung - Frühstück",
        "förderungen",
        "Ohne Kostenstelle",
        "Lagerpauschale",
        "Ungültig\nName",
        "x" * 81,
    ],
)
def test_custom_cost_center_rejects_blank_reserved_control_and_long_names(name):
    camp = CampFactory()

    with pytest.raises(ValidationError):
        create_custom_cost_center(camp=camp, name=name, created_by=ActorFactory())


@pytest.mark.django_db
def test_custom_cost_center_names_are_unique_per_camp_case_insensitively():
    camp = CampFactory()
    create_custom_cost_center(camp=camp, name="Straße", created_by=ActorFactory())

    with pytest.raises(ValidationError):
        create_custom_cost_center(camp=camp, name="STRASSE", created_by=ActorFactory())


@pytest.mark.django_db
def test_custom_cost_center_name_can_repeat_in_another_camp():
    name = "Bastelmaterial"
    first = create_custom_cost_center(camp=CampFactory(name="Lager A", year=2025), name=name, created_by=ActorFactory())
    second = create_custom_cost_center(
        camp=CampFactory(name="Lager B", year=2025), name=name, created_by=ActorFactory()
    )

    assert first.pk != second.pk


@pytest.mark.django_db
def test_approval_form_offers_builtin_and_only_active_custom_centers_for_camp():
    camp = CampFactory()
    active = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=ActorFactory())
    inactive = create_custom_cost_center(camp=camp, name="Alte Ausrüstung", created_by=ActorFactory())
    set_custom_cost_center_active(camp=camp, cost_center_id=inactive.pk, is_active=False, changed_by=ActorFactory())
    other_camp = create_custom_cost_center(
        camp=CampFactory(name="Fremdes Lager", year=2026), name="Fremde Ausrüstung", created_by=ActorFactory()
    )

    form = SharedExpenseApprovalForm(camp=camp)
    choices = dict(form.fields["cost_center"].choices)

    assert Expense.CostCenter.TRAVEL in choices
    assert active.code in choices
    assert inactive.code not in choices
    assert other_camp.code not in choices


def test_approval_form_without_camp_context_initializes_with_builtin_choices_only():
    form = SharedExpenseApprovalForm()

    assert Expense.CostCenter.TRAVEL in dict(form.fields["cost_center"].choices)


@pytest.mark.django_db
def test_approval_form_rejects_custom_center_from_another_camp():
    camp = CampFactory()
    expense = ExpenseFactory(camp=camp, participant=ParticipantFactory(camp=camp), status=Expense.Status.PENDING)
    foreign_center = create_custom_cost_center(
        camp=CampFactory(name="Fremdes Lager", year=2026), name="Fremd", created_by=ActorFactory()
    )
    form = SharedExpenseApprovalForm(
        data={"allocation_method": Expense.AllocationMethod.COST_CENTER, "cost_center": foreign_center.code},
        instance=expense,
        camp=camp,
    )

    assert not form.is_valid()
    assert "cost_center" in form.errors


@pytest.mark.django_db
def test_expense_admin_form_offers_centers_for_selected_camp():
    camp = CampFactory()
    center = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=ActorFactory())
    foreign = create_custom_cost_center(
        camp=CampFactory(name="Fremdes Lager", year=2026), name="Andere", created_by=ActorFactory()
    )
    expense = ExpenseFactory(camp=camp, participant=ParticipantFactory(camp=camp))

    form = ExpenseAdminForm(data={"camp": str(camp.pk)}, instance=expense)

    assert center.code in dict(form.fields["cost_center"].choices)
    assert foreign.code not in dict(form.fields["cost_center"].choices)


@pytest.mark.django_db
def test_bound_expense_admin_form_accepts_active_custom_center_for_selected_camp():
    camp = CampFactory()
    center = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=ActorFactory())
    form = ExpenseAdminForm(
        data={
            "camp": str(camp.pk),
            "category": "Material",
            "description": "Seile",
            "amount": "12.50",
            "reimbursable": "on",
            "status": Expense.Status.PENDING,
            "rejection_reason": "",
            "allocation_method": Expense.AllocationMethod.COST_CENTER,
            "cost_center": center.code,
            "approved_at": "",
            "approved_by": "",
        }
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["cost_center"] == center.code


@pytest.mark.django_db
def test_bound_expense_admin_form_rejects_unknown_cost_center_without_lookup_error():
    camp = CampFactory()
    form = ExpenseAdminForm(
        data={
            "camp": str(camp.pk),
            "category": "Material",
            "description": "Seile",
            "amount": "12.50",
            "reimbursable": "on",
            "status": Expense.Status.PENDING,
            "rejection_reason": "",
            "allocation_method": Expense.AllocationMethod.COST_CENTER,
            "cost_center": "custom_99999999999999999999999999999999",
            "approved_at": "",
            "approved_by": "",
        }
    )

    assert not form.is_valid()
    assert "cost_center" in form.errors


@pytest.mark.django_db
def test_expense_admin_form_keeps_existing_inactive_custom_assignment_available():
    camp = CampFactory()
    center = create_custom_cost_center(camp=camp, name="Alte Ausrüstung", created_by=ActorFactory())
    expense = ExpenseFactory(camp=camp, participant=ParticipantFactory(camp=camp), cost_center=center.code)
    set_custom_cost_center_active(camp=camp, cost_center_id=center.pk, is_active=False, changed_by=ActorFactory())

    form = ExpenseAdminForm(instance=expense, initial={"camp": camp.pk})

    assert center.code in dict(form.fields["cost_center"].choices)
    # Historical rows remain selectable for an unchanged admin edit, but not for new assignments.
    new_expense_form = ExpenseAdminForm(camp=camp)
    assert center.code not in dict(new_expense_form.fields["cost_center"].choices)


@pytest.mark.django_db
def test_approval_service_accepts_active_custom_center_for_expense_camp():
    camp = CampFactory()
    expense = ExpenseFactory(camp=camp, participant=ParticipantFactory(camp=camp), status=Expense.Status.PENDING)
    center = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=ActorFactory())

    approve_shared_expense(
        expense,
        approved_by=ActorFactory(),
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=center.code,
    )

    expense.refresh_from_db()
    assert expense.status == Expense.Status.APPROVED
    assert expense.cost_center == center.code


@pytest.mark.django_db
def test_approval_with_non_cost_center_method_clears_stale_assignment():
    camp = CampFactory()
    expense = ExpenseFactory(
        camp=camp,
        participant=ParticipantFactory(camp=camp),
        status=Expense.Status.PENDING,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=Expense.CostCenter.TRAVEL,
    )

    approve_shared_expense(
        expense,
        approved_by=ActorFactory(),
        allocation_method=Expense.AllocationMethod.NONE,
    )

    expense.refresh_from_db()
    assert expense.allocation_method == Expense.AllocationMethod.NONE
    assert expense.cost_center == ""


@pytest.mark.django_db
@pytest.mark.parametrize("foreign_or_inactive", ["foreign", "inactive"])
def test_approval_service_rejects_foreign_or_inactive_custom_center(foreign_or_inactive):
    camp = CampFactory()
    expense = ExpenseFactory(camp=camp, participant=ParticipantFactory(camp=camp), status=Expense.Status.PENDING)
    center = create_custom_cost_center(
        camp=CampFactory(name="Fremdes Lager", year=2026) if foreign_or_inactive == "foreign" else camp,
        name="Kletterausrüstung",
        created_by=ActorFactory(),
    )
    if foreign_or_inactive == "inactive":
        set_custom_cost_center_active(camp=camp, cost_center_id=center.pk, is_active=False, changed_by=ActorFactory())

    with pytest.raises(ValidationError):
        approve_shared_expense(
            expense,
            approved_by=ActorFactory(),
            allocation_method=Expense.AllocationMethod.COST_CENTER,
            cost_center=center.code,
        )

    expense.refresh_from_db()
    assert expense.status == Expense.Status.PENDING


@pytest.mark.django_db
def test_approval_service_rejects_inactive_center_even_when_already_on_pending_expense():
    camp = CampFactory()
    center = create_custom_cost_center(camp=camp, name="Vorhanden", created_by=ActorFactory())
    expense = ExpenseFactory(
        camp=camp,
        participant=ParticipantFactory(camp=camp),
        status=Expense.Status.PENDING,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=center.code,
    )
    set_custom_cost_center_active(camp=camp, cost_center_id=center.pk, is_active=False, changed_by=ActorFactory())

    with pytest.raises(ValidationError):
        approve_shared_expense(expense, approved_by=ActorFactory())

    expense.refresh_from_db()
    assert expense.status == Expense.Status.PENDING


@pytest.mark.django_db
def test_deactivated_center_keeps_existing_assignment_and_is_in_settlement_snapshot():
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    expense = ExpenseFactory(
        camp=camp,
        participant=participant,
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        amount=Decimal("42.50"),
    )
    center = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=ActorFactory())
    expense.cost_center = center.code
    expense.save(update_fields=["cost_center"])

    set_custom_cost_center_active(camp=camp, cost_center_id=center.pk, is_active=False, changed_by=ActorFactory())

    evaluation = get_cost_center_evaluation(camp)
    assert evaluation[center.code]["label"] == "Kletterausrüstung"
    assert evaluation[center.code]["expense_total"] == Decimal("42.50")

    run = create_settlement_run(camp, calculated_by=ActorFactory())
    snapshot = next(item for item in run.cost_center_data if item["code"] == center.code)
    assert snapshot["label"] == "Kletterausrüstung"
    assert snapshot["expense_total"] == "42.50"


@pytest.mark.django_db
def test_deactivation_records_actor_and_cannot_reactivate_foreign_center():
    camp = CampFactory()
    admin = ActorFactory()
    center = create_custom_cost_center(camp=camp, name="Kletterausrüstung", created_by=admin)

    changed_by = ActorFactory()
    set_custom_cost_center_active(camp=camp, cost_center_id=center.pk, is_active=False, changed_by=changed_by)
    center.refresh_from_db()

    assert center.is_active is False
    assert center.changed_by == changed_by

    with pytest.raises(CustomCostCenter.DoesNotExist):
        set_custom_cost_center_active(
            camp=CampFactory(name="Fremdes Lager", year=2026),
            cost_center_id=center.pk,
            is_active=True,
            changed_by=ActorFactory(),
        )
