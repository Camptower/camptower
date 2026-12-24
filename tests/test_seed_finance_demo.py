"""Exercise the local finance seed and both real download endpoints."""

import csv
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from billing.models import Camp, Charge, CreditPayout, Expense, Payment, PaymentAuditLog
from billing.services import calculate_camp_settlements

pytestmark = pytest.mark.django_db


def seed():
    output = StringIO()
    call_command("seed_finance_demo", stdout=output)
    return json.loads(output.getvalue())


@pytest.fixture
def local(settings, monkeypatch):
    settings.DEBUG = settings.LOCAL_TEST_INSTANCE = True
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)


@pytest.mark.parametrize("guard", ["DEBUG", "LOCAL_TEST_INSTANCE", "CI", "GITHUB_ACTIONS"])
def test_refuses_outside_local_demo(local, settings, monkeypatch, guard):
    if guard in ("DEBUG", "LOCAL_TEST_INSTANCE"):
        setattr(settings, guard, False)
    else:
        monkeypatch.setenv(guard, "true")
    with pytest.raises(CommandError, match="lokale SQLite"):
        seed()
    assert not Camp.objects.exists()


def test_realistic_seed_repeat_downloads_and_manual_edits(local, settings, client):
    if connection.vendor != "sqlite":
        with pytest.raises(CommandError, match="lokale SQLite"):
            seed()
        return
    call_command("seed_local_test_db", realistic_demo=True, verbosity=0)
    active = Camp.objects.get(is_active=True)
    profiles = seed()
    assert seed() == profiles
    assert Camp.objects.get(is_active=True) == active
    camp = Camp.objects.get(name="Finanzdemo · Lagerwoche")
    negative = Camp.objects.get(name="Finanzdemo · Fehlende Kontierung")
    assert set(profiles) == {str(camp.pk), str(negative.pk)}
    assert sorted(s.balance for s in calculate_camp_settlements(camp)) == [0, 0, 75, 95]
    assert not Expense.objects.filter(camp=camp).exclude(receipt="").exists()
    assert Expense.objects.filter(camp=camp).values("cost_center").distinct().order_by().count() == 2
    settings.DATEV_EXPORT_CONFIG = json.dumps(profiles)
    client.force_login(get_user_model().objects.get(username="local-admin"))

    def download(target, fmt, year):
        return client.post(
            reverse("camp-finance-export", args=[target.pk]),
            {
                "format": fmt,
                "start": f"{year}-01-01",
                "end": f"{year}-12-31",
            },
        )

    year = timezone.localdate().year
    assert camp.year == year
    expected = {
        "income": (4, "445.00"),
        "payment": (5, "310.00"),
        "expense": (2, "-61.15"),
        "correction": (1, "-15.00"),
        "payout": (1, "-20.00"),
    }
    for _ in range(2):
        book = load_workbook(BytesIO(download(camp, "xlsx", year).content))
        rows = list(book["Buchungen"].values)[1:]
        assert Counter(row[1] for row in rows) == {kind: item[0] for kind, item in expected.items()}
        for kind, (_, amount) in expected.items():
            assert sum(Decimal(str(row[4])) for row in rows if row[1] == kind) == Decimal(amount)
        assert dict((row[0], row[1]) for row in book["Summen"].values)["Netto-Zahlungsbewegung"] == 275
        response = download(camp, "datev", year)
        assert response.status_code == 200
        head, cols, *entries = csv.reader(StringIO(response.content.decode("cp1252")), delimiter=";")
        assert head[26] == "42"
        assert len(entries) == len(rows) == 13
        assert {row[36] for row in entries} == {"1", "3"}
        assert {row[37] for row in entries if row[37]} == {"MAT", "REISE"}
        assert all(len(row) == len(cols) == 125 for row in entries)
        for item, source in zip(entries, rows, strict=True):
            assert Decimal(item[0].replace(",", ".")) == abs(Decimal(str(source[4])))
            assert (
                item[1] == {"income": "H", "payment": "S", "correction": "H", "expense": "S", "payout": "H"}[source[1]]
            )
    assert CreditPayout.objects.filter(participant__camp=camp).count() == 1
    assert PaymentAuditLog.objects.filter(participant__camp=camp).count() == 1
    previous = load_workbook(BytesIO(download(camp, "xlsx", year - 1).content))
    assert [r[4] for r in list(previous["Buchungen"].values)[1:]] == [25, 25]
    missing = download(negative, "datev", year)
    assert missing.status_code == 400 and "keine DATEV-Kontierung" in missing.content.decode()
    assert "Content-Disposition" not in missing
    original = Payment.objects.filter(participant__camp=camp).first()
    original.note = "Manuell angepasst"
    original.save()
    charge = Charge.objects.filter(participant__camp=camp).first()
    charge.description = "Eigener Beitrag"
    charge.save()
    camp.name = "Manuell umbenannt"
    camp.save()
    assert seed() == profiles
    original.refresh_from_db()
    charge.refresh_from_db()
    assert original.note == "Manuell angepasst" and charge.description == "Eigener Beitrag"
    assert not Camp.objects.filter(name="Finanzdemo · Lagerwoche").exists()


def test_foreign_name_collision_rolls_back_both_camps(local):
    if connection.vendor != "sqlite":
        pytest.skip("Local demo requires SQLite")
    call_command("seed_local_test_db", realistic_demo=True, verbosity=0)
    other = Camp.objects.create(name="Finanzdemo · Fehlende Kontierung", year=date.today().year, is_active=False)
    with pytest.raises(CommandError, match="Konflikt"):
        seed()
    assert not Camp.objects.filter(name="Finanzdemo · Lagerwoche").exists()
    assert not Expense.objects.filter(camp=other).exists()
