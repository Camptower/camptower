import pytest
from django.urls import reverse

from tests.factories import ChargeFactory, SuperUserFactory


@pytest.mark.django_db
@pytest.mark.parametrize("route", ["expense-create", "charge-edit"])
def test_contextual_forms_keep_validation_on_the_original_endpoint(client, route):
    charge = ChargeFactory()
    client.force_login(SuperUserFactory())
    url = reverse(route, args=[charge.participant.camp_id if route == "expense-create" else charge.pk])
    assert b"data-contextual-form" in client.get(url).content
    response = client.post(url, {"description": "Synthetische Eingabe"}, headers={"Accept": "application/json"})
    assert response.status_code == 422
    assert "Synthetische Eingabe" in response.json()["fields"]
