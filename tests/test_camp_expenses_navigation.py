from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from billing.models import Expense
from tests.factories import CampFactory, ExpenseFactory, ParticipantFactory, UserFactory


@pytest.mark.django_db
def test_reject_expense_only_notifies_once_after_correcting_the_reason(client, django_capture_on_commit_callbacks):
    user = UserFactory()
    user.groups.add(Group.objects.get_or_create(name="Bearbeiter")[0])
    client.force_login(user)
    first = ExpenseFactory(status=Expense.Status.PENDING, description="Erster Antrag")
    expense = ExpenseFactory(participant=first.participant, status=Expense.Status.PENDING, description="Zweiter Antrag")
    url = reverse("shared-expense-reject", args=[expense.pk])
    before = list(Expense.objects.order_by("pk").values())

    with django_capture_on_commit_callbacks() as callbacks:
        response = client.post(url, {"rejection_reason": "   "})
    assert list(Expense.objects.order_by("pk").values()) == before
    assert not callbacks
    assert response.status_code == 422
    html = response.content.decode().split('id="reject-dialog"', 1)[1]
    assert "Zweiter Antrag" in html and "Erster Antrag" not in html
    assert f'action="{url}"' in html
    assert 'aria-invalid="true"' in html and "Bitte gib eine Begründung an." in html
    assert "autofocus" in html.split('<textarea id="rejection-reason"', 1)[1].split(">", 1)[0]

    with django_capture_on_commit_callbacks() as callbacks:
        response = client.post(url, {"rejection_reason": "  Doppelter Beleg  "})
    assert response.status_code == 302
    assert response.url == reverse("camp-expenses", args=[expense.camp_id])
    assert len(callbacks) == 1
    assert Expense.objects.values().get(pk=first.pk) == before[0]
    expense.refresh_from_db()
    assert expense.status == Expense.Status.REJECTED
    assert expense.rejection_reason == "Doppelter Beleg"
    assert expense.approved_by == user
    with django_capture_on_commit_callbacks() as callbacks:
        assert client.post(url, {"rejection_reason": "   "}).status_code == 404
    assert not callbacks
    expense.refresh_from_db()
    assert expense.rejection_reason == "Doppelter Beleg"


@pytest.mark.django_db
def test_camp_overview_reuses_dashboard_expense_count_for_sidebar(client):
    user = UserFactory()
    user.groups.add(Group.objects.get_or_create(name="Admin")[0])
    camp = CampFactory()
    client.force_login(user)

    with CaptureQueriesContext(connection) as queries:
        response = client.get(reverse("camp-detail", args=[camp.pk]))

    expense_queries = [query["sql"] for query in queries if '"billing_expense"' in query["sql"]]
    assert len(expense_queries) == 1
    assert response.context["dashboard"]["expenses"]["pending_count"] == 0
    assert "Auslagen" in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["Admin", "Bearbeiter", "Huebers"])
def test_expenses_navigation_uses_selected_camp_and_pending_count(client, role):
    user = UserFactory()
    user.groups.add(Group.objects.get_or_create(name=role)[0])
    camp = CampFactory(name="Abnahmelager")
    other = CampFactory(name="Anderes Lager", is_active=False)
    participant = ParticipantFactory(camp=camp)
    for camp_with_expenses, description in [(camp, "Brot"), (camp, "Gemüse"), (other, "Anderer Beleg")]:
        Expense.objects.create(
            camp=camp_with_expenses, description=description, amount=Decimal("12.50"), status=Expense.Status.PENDING
        )
    client.force_login(user)
    url = f"/camps/{camp.pk}/expenses/"
    if role == "Huebers":
        assert client.get(url).status_code == 302
        return

    overview = client.get(reverse("camp-detail", args=[camp.pk])).content.decode()
    assert "Ausstehende Gemeinschaftsausgaben" not in overview
    assert "Genehmigte Gemeinschaftsausgaben" not in overview
    assert "Kostenstellenauswertung" not in overview
    finance_url = reverse("camp-finance-details", args=[camp.pk])
    finance = client.get(finance_url)
    assert finance.status_code == 200
    assert "Kostenstellenauswertung" in finance.content.decode()
    assert 'id="camp-expenses"' not in overview
    assert "Auslagen öffnen" not in overview
    assert overview.count(f'href="{url}"') == 2  # Dashboard card and Finance sidebar link.
    assert "2 ausstehende Gemeinschaftsausgaben" in overview
    finance_menu = overview.split('data-camp-nav-group="finance"', 1)[1].split("</details>", 1)[0]
    summary, links = finance_menu.split("</summary>", 1)
    assert "2 ausstehende Gemeinschaftsausgaben" in summary
    assert "2 ausstehende Gemeinschaftsausgaben" in links
    assert "camp-nav-count" not in overview.split('data-camp-nav-group="finance"', 1)[0]

    page = client.get(url)
    assert page.status_code == 200
    assert "Ausstehende Gemeinschaftsausgaben" in page.content.decode()
    assert "Anderer Beleg" not in page.content.decode()
    pending = list(Expense.objects.filter(camp=camp))
    assert (
        client.post(
            reverse("shared-expense-approve", args=[pending[0].pk]),
            {
                "allocation_method": Expense.AllocationMethod.COST_CENTER,
                "cost_center": Expense.CostCenter.FOOD_BREAKFAST,
            },
        ).url
        == url
    )
    page = client.get(url)
    assert "1 ausstehende Gemeinschaftsausgabe" in page.content.decode()
    assert (
        client.post(
            reverse("shared-expense-reject", args=[pending[1].pk]), {"rejection_reason": "Synthetischer Test"}
        ).url
        == url
    )
    assert "camp-expense-count" not in client.get(url).content.decode()
    assert "1 ausstehende Gemeinschaftsausgabe" in client.get(f"/camps/{other.pk}/expenses/").content.decode()

    create = reverse("expense-create", args=[camp.pk])
    assert client.get(create).context["cancel_url"] == url
    response = client.post(
        create,
        {
            "participant": participant.pk,
            "category": "Verbrauchsmaterial",
            "description": "Manueller Beleg",
            "amount": "4.50",
        },
    )
    assert response.url == url
    assert Expense.objects.filter(camp=camp, description="Manueller Beleg").exists()


@pytest.mark.django_db
def test_rejection_returns_to_expenses_if_another_decision_was_saved(client, monkeypatch):
    from billing import services
    from tests.factories import ExpenseFactory, SuperUserFactory

    expense = ExpenseFactory(status=Expense.Status.PENDING)
    client.force_login(SuperUserFactory())
    reject = services.reject_shared_expense

    def decide_before_rejection(expense, **kwargs):
        Expense.objects.filter(pk=expense.pk).update(status=Expense.Status.APPROVED)
        return reject(expense, **kwargs)

    monkeypatch.setattr(services, "reject_shared_expense", decide_before_rejection)
    response = client.post(reverse("shared-expense-reject", args=[expense.pk]), follow=True)
    expense.refresh_from_db()
    assert expense.status == Expense.Status.APPROVED
    assert response.status_code == 200
    assert "zwischenzeitlich bearbeitet" in response.content.decode()
    assert f"Antrag abgelehnt: {expense.description}" not in response.content.decode()
