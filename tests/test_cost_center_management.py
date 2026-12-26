"""Integration contracts for camp administrators and expense approvers."""

from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from billing.forms import ExpenseAdminForm, SharedExpenseApprovalForm
from billing.kjfp import build_kjfp_report
from billing.models import Expense
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from billing.services import create_settlement_run
from tests.factories import CampFactory, ExpenseFactory, GroupFactory, ParticipantFactory, UserFactory

pytestmark = pytest.mark.django_db


def test_logged_in_admin_fixture_has_admin_role_and_no_usable_password(logged_in_admin, client):
    assert not logged_in_admin.is_staff
    assert not logged_in_admin.is_superuser
    assert logged_in_admin.groups.filter(name=ADMIN_GROUP).exists()
    assert not logged_in_admin.has_usable_password()
    assert client.session["_auth_user_id"] == str(logged_in_admin.pk)


def test_admin_manages_center_and_editor_uses_it_for_expense(client, logged_in_admin):
    camp = CampFactory()
    expense = ExpenseFactory(participant=ParticipantFactory(camp=camp))
    manage = reverse("camp-cost-centers", args=[camp.pk])
    finance = reverse("camp-finance-details", args=[camp.pk])
    assert client.get(manage).status_code == 405
    response = client.post(manage, {"action": "create", "name": "  Werkstatt  "})
    assert response.url == f"{finance}#custom-cost-centers"
    center = camp.custom_cost_centers.get()
    assert center.name == "Werkstatt"
    assert center.created_by == logged_in_admin
    assert center.is_active

    editor = UserFactory()
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    assert manage not in client.get(finance).content.decode()
    approval_url = reverse("shared-expense-approve", args=[expense.pk])
    assert "Werkstatt" in client.get(approval_url).content.decode()
    payload = {"allocation_method": Expense.AllocationMethod.COST_CENTER, "cost_center": center.code}
    assert client.post(approval_url, payload).url == reverse("camp-expenses", args=[camp.pk])
    expense.refresh_from_db()
    assert expense.approved_by == editor
    assert expense.status == Expense.Status.APPROVED
    assert expense.cost_center == center.code

    client.force_login(logged_in_admin)
    later = ExpenseFactory(participant=expense.participant)
    later_url = reverse("shared-expense-approve", args=[later.pk])
    for action, active in (("deactivate", False), ("activate", True)):
        assert client.post(manage, {"action": action, "cost_center_id": center.pk}).url == response.url
        center.refresh_from_db()
        assert center.is_active is active
        assert ("Werkstatt" in client.get(later_url).content.decode()) is active
        assert client.get(finance).context["cost_centers"][center.code]["expense_total"] == expense.amount
        if not active:
            assert client.post(later_url, payload).context["form"].has_error("cost_center")
            later.refresh_from_db()
            assert later.status == Expense.Status.PENDING


def test_management_rejects_foreign_ids_invalid_input_and_unknown_actions(client, logged_in_admin):
    camp = CampFactory()
    other = CampFactory(name="Anderes Lager")
    url = reverse("camp-cost-centers", args=[camp.pk])
    client.post(url, {"action": "create", "name": "Werkstatt"})
    center = camp.custom_cost_centers.get()
    for name in (" ", "werkstatt", "Fahrtkosten", "X" * 81, "Test\x01"):
        response = client.post(url, {"action": "create", "name": name})
        assert response.context["cost_center_form"].has_error("name")
    assert camp.custom_cost_centers.count() == 1
    foreign = reverse("camp-cost-centers", args=[other.pk])
    payload = {"action": "deactivate", "cost_center_id": center.pk}
    assert client.post(foreign, payload).status_code == 404
    assert client.post(url, {"action": "delete", "cost_center_id": center.pk}).status_code == 400
    for invalid_id in ("", "abc", "-1", "9" * 90):
        assert client.post(url, {**payload, "cost_center_id": invalid_id}).status_code == 400
    center.refresh_from_db()
    assert center.is_active
    assert not other.custom_cost_centers.exists()


@pytest.mark.parametrize("role", [None, EDITOR_GROUP])
def test_management_denies_non_admin_writes(client, logged_in_admin, role):
    camp = CampFactory()
    url = reverse("camp-cost-centers", args=[camp.pk])
    client.post(url, {"action": "create", "name": "Werkstatt"})
    center = camp.custom_cost_centers.get()
    client.logout()
    if role:
        editor = UserFactory()
        editor.groups.add(GroupFactory(name=role))
        client.force_login(editor)
    for payload in ({"action": "create", "name": "Zelte"}, {"action": "deactivate", "cost_center_id": center.pk}):
        response = client.post(url, payload)
        assert response.status_code == 302
        assert "next=" in response.url
    assert camp.custom_cost_centers.get().is_active


def test_current_and_historical_workbooks_retain_the_correct_custom_center(client, logged_in_admin):
    camp = CampFactory()
    url = reverse("camp-cost-centers", args=[camp.pk])
    client.post(url, {"action": "create", "name": "Werkstatt"})
    center = camp.custom_cost_centers.get()
    expense = ExpenseFactory(
        participant=ParticipantFactory(camp=camp),
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        status=Expense.Status.APPROVED,
        cost_center=center.code,
    )
    run = create_settlement_run(camp, logged_in_admin)
    client.post(url, {"action": "deactivate", "cost_center_id": center.pk})
    expense.amount *= 2
    expense.save(update_fields=["amount"])
    for route, pk, total in (("export-workbook", camp.pk, 20), ("settlement-run-workbook", run.pk, 10)):
        response = client.get(reverse(route, args=[pk]))
        assert response.status_code == 200
        sheet = load_workbook(BytesIO(response.content))["Kostenstellen"]
        summary, detail = [row for row in sheet.values if row[0] == "Werkstatt"]
        assert summary == ("Werkstatt", 0, total, -total, 0, 1)
        assert detail[3:5] == (expense.description, total)


def test_custom_expenses_keep_their_label_without_inventing_a_kjfp_category(client, logged_in_admin):
    camp = CampFactory()
    url = reverse("camp-cost-centers", args=[camp.pk])
    client.post(url, {"action": "create", "name": "Reisekosten"})
    center = camp.custom_cost_centers.get()
    expense = ExpenseFactory(
        participant=ParticipantFactory(camp=camp),
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        status=Expense.Status.APPROVED,
        cost_center=center.code,
        amount=Decimal("20.00"),
    )
    client.post(url, {"action": "deactivate", "cost_center_id": center.pk})
    report = build_kjfp_report(camp)
    assert report.expenses == ()
    assert [(row.expense_id, row.cost_center_label) for row in report.excluded_approved_expenses] == [
        (expense.pk, "Reisekosten")
    ]

    travel = ExpenseFactory(
        participant=expense.participant,
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        status=Expense.Status.APPROVED,
        cost_center=Expense.CostCenter.TRAVEL,
        amount=Decimal("30.00"),
    )
    run = create_settlement_run(camp, logged_in_admin)
    assert run.total_advanced == Decimal("50.00")
    assert {row["code"]: row["expense_total"] for row in run.cost_center_data} == {
        "camp_flat": "30.00",
        center.code: "20.00",
    }
    combined = build_kjfp_report(camp)
    assert combined.total_eligible_expenses == Decimal("30.00")
    assert [(row.expense_id, row.kjfp_category_key, row.amount) for row in combined.expenses] == [
        (travel.pk, "travel", Decimal("30.00"))
    ]
    assert combined.excluded_approved_expenses == report.excluded_approved_expenses
    assert combined.excluded_approved_expenses[0].amount == Decimal("20.00")


def test_moving_expense_to_another_camp_does_not_transfer_an_inactive_center(client, logged_in_admin):
    camp = CampFactory()
    other = CampFactory(name="Sommerlager")
    url = reverse("camp-cost-centers", args=[camp.pk])
    client.post(url, {"action": "create", "name": "Werkstatt"})
    center = camp.custom_cost_centers.get()
    expense = ExpenseFactory(
        participant=ParticipantFactory(camp=camp),
        allocation_method=Expense.AllocationMethod.COST_CENTER,
        cost_center=center.code,
    )
    client.post(url, {"action": "deactivate", "cost_center_id": center.pk})
    data = {"camp": str(other.pk), "cost_center": center.code}
    moved = ExpenseAdminForm(data=data, instance=expense)
    assert center.code not in dict(moved.fields["cost_center"].choices)
    assert moved.has_error("cost_center")
    approval = SharedExpenseApprovalForm(camp=camp, instance=expense)
    assert center.code not in dict(approval.fields["cost_center"].choices)


def test_admin_form_uses_posted_camp_even_with_stale_initial_context(client, logged_in_admin):
    camp = CampFactory()
    other = CampFactory(name="Sommerlager")
    client.post(reverse("camp-cost-centers", args=[camp.pk]), {"action": "create", "name": "Werkstatt"})
    center = camp.custom_cost_centers.get()
    form = ExpenseAdminForm(camp=camp, data={"camp": str(other.pk), "cost_center": center.code})
    assert form.has_error("cost_center")


def test_cost_center_name_handles_unicode_casefold_expansion(client, logged_in_admin):
    camp = CampFactory()
    url = reverse("camp-cost-centers", args=[camp.pk])
    name = "ﬃ" * 80
    response = client.post(url, {"action": "create", "name": name})
    assert response.status_code == 302
    assert camp.custom_cost_centers.get().name == name
