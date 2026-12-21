import pytest
from django.urls import reverse

from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory


@pytest.mark.django_db
def test_camp_finance_tables_expose_labeled_heading_and_amount_hooks(client):
    camp = CampFactory()
    ParticipantFactory(camp=camp)
    client.force_login(SuperUserFactory())

    response = client.get(reverse("camp-detail", args=[camp.pk]))

    assert response.status_code == 200
    content = response.content.decode()
    expenses_url = reverse("camp-expenses", args=[camp.pk])
    assert f'href="{expenses_url}"' in content
    expenses_response = client.get(expenses_url)
    assert expenses_response.status_code == 200
    expenses = expenses_response.content.decode()
    assert 'aria-label="Abschnitte der Lagerübersicht"' not in content
    assert 'id="participant-settlements"' not in content
    settlement_url = reverse("camp-participant-settlements", args=[camp.pk])
    assert f'href="{settlement_url}"' in content
    settlement_response = client.get(settlement_url)
    assert settlement_response.status_code == 200
    settlement_html = settlement_response.content.decode()
    assert 'id="participant-settlements"' in settlement_html
    finance_url = reverse("camp-finance-details", args=[camp.pk])
    assert f'href="{finance_url}"' in content
    finance_response = client.get(finance_url)
    assert finance_response.status_code == 200
    finance = finance_response.content.decode()
    assert 'id="settlement-runs"' in finance
    assert 'finance-table-section"' in finance
    assert 'finance-table-heading"' in finance
    assert 'data-filter-label="Teilnehmerabrechnungen durchsuchen"' in settlement_html
    for attribute in (
        'data-filter-label="Ausstehende Ausgaben suchen"',
        'data-filter-label="Genehmigte Ausgaben suchen"',
        'data-filter-placeholder="Ausstehend suchen …"',
        'data-filter-placeholder="Genehmigt suchen …"',
    ):
        assert attribute in expenses
        assert attribute not in content
    assert expenses.count('finance-table"') == 2
    assert "data-sortable data-filterable" in expenses
    assert finance.count('finance-table"') + expenses.count('finance-table"') >= 3
    assert "finance-amount" in finance
    assert "0,00 €" in finance
    assert "Läufe (" not in content
    assert "Abrechnungslauf erstellen" in finance
    assert 'class="finance-heading-actions"' in finance
    for label in ("Soll gesamt", "Gezahlt", "Förderung", "Saldo nach Guthaben", "Brutto", "Vorgestreckt"):
        assert label in finance
    assert 'id="settlement-runs"' not in content
    assert "Kostenstellenauswertung" not in content
    assert "Archivierte Teilnehmer" not in content
