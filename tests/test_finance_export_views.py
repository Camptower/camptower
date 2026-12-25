"""Finance downloads use the finance role and the camp from the URL."""

from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from billing.permissions import ADMIN_GROUP, EDITOR_GROUP, HUEBERS_GROUP
from tests.factories import CampFactory, GroupFactory, ParticipantFactory, PaymentFactory, UserFactory

pytestmark = pytest.mark.django_db
PERIOD = {"start": "2025-01-01", "end": "2025-12-31"}


@pytest.fixture
def access(client):
    def login(role):
        user = UserFactory()
        user.groups.add(GroupFactory(name=role))
        client.force_login(user)

    return login


@pytest.mark.parametrize("role", [ADMIN_GROUP, EDITOR_GROUP])
def test_excel_download(client, access, role):
    camp = CampFactory()
    PaymentFactory(participant=ParticipantFactory(camp=camp))
    access(role)
    url = reverse("camp-finance-export", args=[camp.pk])
    response = client.post(url, {**PERIOD, "format": "xlsx"})
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert response["Content-Disposition"].endswith('.xlsx"')
    assert load_workbook(BytesIO(response.content))["Buchungen"].max_row == 2


def test_restricted_downloads(client, access):
    url = reverse("camp-finance-export", args=[CampFactory().pk])
    assert client.get(url).status_code == 302
    access(HUEBERS_GROUP)
    assert client.post(url, {**PERIOD, "format": "xlsx"}).status_code == 302
    access(EDITOR_GROUP)
    assert client.post(url, {**PERIOD, "format": "datev"}).status_code == 403


@pytest.mark.parametrize("changes", [{"end": "2024-12-31"}, {"start": ""}, {"format": "zip"}])
def test_reject_invalid_request(client, access, changes):
    access(ADMIN_GROUP)
    url = reverse("camp-finance-export", args=[CampFactory().pk])
    response = client.post(url, {**PERIOD, "format": "xlsx", **changes})
    assert response.status_code == 400
    assert "Content-Disposition" not in response


@pytest.mark.parametrize("config", ["", '{"1":{},"1":{}}', '{"1":{"rules":[null]}}', "[]", "{"])
def test_datev_config_fails_closed(client, access, settings, config):
    settings.DATEV_EXPORT_CONFIG = config
    access(ADMIN_GROUP)
    camp = CampFactory()
    PaymentFactory(participant=ParticipantFactory(camp=camp))
    url = reverse("camp-finance-export", args=[camp.pk])
    response = client.post(url, {**PERIOD, "format": "datev"})
    assert response.status_code == 400
    assert "DATEV" in response.content.decode()
    assert "Content-Disposition" not in response


def test_finance_entry_and_profile_scope(client, access, settings):
    import csv
    import json

    access(ADMIN_GROUP)
    camp = CampFactory()
    other = CampFactory(name="Anderes Lager")
    payment = PaymentFactory(participant=ParticipantFactory(camp=camp), method="Bar")
    PaymentFactory(participant=ParticipantFactory(camp=other), method="Bar")
    url = reverse("camp-finance-export", args=[camp.pk])
    assert url in client.get(reverse("camp-finance-details", args=[camp.pk])).content.decode()
    page = client.get(url)
    assert page.status_code == 200
    assert b"2025-01-01" in page.content
    assert b"2025-12-31" in page.content
    payload = {**PERIOD, "format": "datev"}
    profile = {
        "header": {
            "consultant_number": "12345",
            "client_number": "67890",
            "fiscal_year_start": "2025-01-01",
            "account_length": 4,
            "batch_name": "Testlager",
            "currency": "EUR",
            "chart_of_accounts": "42",
        },
        "rules": [
            {
                "kind": "payment",
                "category": "Bar",
                "account": "1234",
                "counter_account": "5678",
                "side": "S",
                "kost1_sphere": "1",
            }
        ],
    }
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(other.pk): profile})
    assert client.post(url, payload).status_code == 400
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): profile})
    response = client.post(url, payload)
    assert response.status_code == 200
    assert "EXTF_" in response["Content-Disposition"]
    header, columns, row = list(csv.reader(response.content.decode("cp1252").splitlines(), delimiter=";"))
    assert header[26] == "42"
    assert len(columns) == len(row) == 125
    assert row[:2] == ["10,00", "S"]
    assert row[6:8] == ["1234", "5678"]
    assert row[columns.index("KOST1 - Kostenstelle")] == "1"
    assert str(payment.pk) in row[10]
