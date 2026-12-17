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
    assert 'aria-label="Abschnitte der Lagerübersicht"' not in content
    assert 'id="participant-settlements"' in content
    assert 'id="settlement-runs"' in content
    assert 'finance-table-section"' in content
    assert 'finance-table-heading"' in content
    assert 'data-filter-label="Teilnehmerabrechnungen durchsuchen"' in content
    assert 'data-filter-label="Ausstehende Ausgaben suchen"' in content
    assert 'data-filter-label="Genehmigte Ausgaben suchen"' in content
    assert 'data-filter-placeholder="Ausstehend suchen …"' in content
    assert 'data-filter-placeholder="Genehmigt suchen …"' in content
    assert content.count('finance-table"') >= 3
    assert "finance-amount" in content
    assert "0,00 €" in content
    assert "Läufe (" not in content
    assert "Abrechnungslauf erstellen" in content
    assert 'class="finance-heading-actions"' in content
    assert "camp-finance-actions" in content
