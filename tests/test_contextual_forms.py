from decimal import Decimal

import pytest
from django.urls import reverse

from billing.models import Charge
from tests.factories import ChargeFactory, ParticipantFactory, SuperUserFactory


@pytest.mark.django_db
@pytest.mark.parametrize(("quantity", "contextual"), [("0", True), ("-0.01", False)])
def test_charge_quantity_correction_reuses_the_original_entry_token(client, quantity, contextual):
    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())
    url = reverse("charge-create", args=[participant.pk])
    token = client.get(url).context["form"]["entry_token"].value()
    payload = {
        "kind": Charge.Kind.OTHER,
        "description": "Korrektur Menge",
        "quantity": quantity,
        "unit_price": "10.00",
        "foerdersatz": "50",
        "entry_token": token,
    }
    headers = {"Accept": "application/json" if contextual else "text/html"}
    response = client.post(url, payload, headers=headers)
    assert response.status_code == (422 if contextual else 200)
    assert not Charge.objects.exists()
    html = response.json()["fields"] if contextual else response.content.decode()
    assert "charge_quantity_positive" not in html
    assert "Die Menge muss größer als 0 sein." in html
    assert 'id="id_quantity_error"' in html
    assert 'aria-describedby="id_quantity_error"' in html
    if not contextual:
        assert "autofocus" in str(response.context["form"]["quantity"])
    assert 'min="0.01"' in html
    assert f'value="{token}"' in html
    assert payload["description"] in html

    payload["quantity"] = "0.01"
    for _ in range(2):
        response = client.post(url, payload, headers=headers)
        if contextual:
            assert response.status_code == 200 and response.json() == {"saved": True}
        else:
            assert response.status_code == 302
        assert Charge.objects.get().quantity == Decimal("0.01")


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


@pytest.mark.django_db
def test_profile_offers_passkey_management_in_context(client, settings):
    settings.PASSKEY_ENABLED = True
    client.force_login(SuperUserFactory())
    assert b"data-passkey-dialog" in client.get(reverse("own-profile")).content
    assert b"data-contextual-passkeys" in client.get(reverse("passkey-manage")).content
