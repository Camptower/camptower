"""One participant entry per submitted form, even if the response never arrives."""

from decimal import Decimal
from time import time
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone

from billing import views
from billing.models import Charge, Participant, ParticipantFamilyMember, Payment
from billing.permissions import ADMIN_GROUP
from billing.services import calculate_participant_settlement, create_participant_entry, create_settlement_run
from tests.factories import (
    CampFactory,
    GroupFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    SuperUserActorFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["payment-create", "charge-create"])
def entry(request, logged_in_admin):
    participant = ParticipantFactory()
    url = reverse(request.param, args=[participant.pk])
    if request.param == "payment-create":
        return participant, url, Payment, {"amount": "5.00", "paid_on": "2026-07-01", "note": "Beispiel"}
    return (
        participant,
        url,
        Charge,
        {
            "kind": "other",
            "description": "Material",
            "quantity": "2",
            "unit_price": "2.50",
            "foerdersatz": "0",
            "occurred_on": "2026-07-01",
        },
    )


def _form_data(client, url, values):
    response = client.get(url)
    assert "no-store" in response["Cache-Control"]
    form = response.context["form"]
    return {**values, **{field.name: field.value() for field in form.hidden_fields()}}


@pytest.mark.parametrize("dialog", [False, True], ids=["page", "dialog"])
def test_lost_response_and_retry_create_one_entry_and_one_confirmation(client, entry, dialog):
    person, url, model, values = entry
    data = _form_data(client, url, values)
    headers = {"HTTP_ACCEPT": "application/json"} if dialog else {}
    first = client.post(url, data, **headers)
    assert first.status_code == (200 if dialog else 302)
    pk = model.objects.get(participant=person).pk

    # Lose the first response without following the redirect or consuming its message.
    retry = client.post(url, data, **headers)
    assert retry.status_code == first.status_code
    assert list(model.objects.filter(participant=person, deleted_at=None).values_list("pk", flat=True)) == [pk]
    if dialog:
        assert first.json()["saved"] is True
        assert retry.json()["saved"] is True
    else:
        assert retry.url == first.url == reverse("participant-detail", args=[person.pk])
    detail = client.get(reverse("participant-detail", args=[person.pk]))
    assert len(list(detail.context["messages"])) == 1
    settlement = calculate_participant_settlement(person)
    assert settlement.balance == (Decimal("-5.00") if model is Payment else Decimal("5.00"))

    # Once the success has been read, repeated retries should point to that same reference once.
    for _ in range(2):
        assert client.post(url, data, **headers).status_code == first.status_code
    messages = list(client.get(reverse("participant-detail", args=[person.pk])).context["messages"])
    reference = f"Z#{pk:05d}" if model is Payment else f"B#{pk:05d}"
    assert len(messages) == 1
    assert f"{reference} ist bereits gespeichert" in str(messages[0])
    assert model.objects.get().pk == pk


def test_new_forms_allow_equal_values_but_reuse_with_changed_values_fails(client, logged_in_admin, entry):
    person, url, model, values = entry
    first = _form_data(client, url, values)
    second = _form_data(client, url, values)
    assert first["entry_token"] != second["entry_token"]
    assert client.post(url, first).status_code == 302
    run = create_settlement_run(person.camp, logged_in_admin)
    change = {"amount": "9.00"} if model is Payment else {"description": "Geändert"}
    conflict = client.post(url, {**first, **change}, HTTP_ACCEPT="application/json")
    assert conflict.status_code == 422
    assert "bereits verwendet" in conflict.json()["fields"]
    assert model.objects.filter(participant=person).count() == 1
    assert client.post(url, second).status_code == 302
    assert model.objects.filter(participant=person, deleted_at=None).count() == 2
    assert calculate_participant_settlement(person).balance == (
        Decimal("-10.00") if model is Payment else Decimal("10.00")
    )
    assert run.settlements.get(participant=person).balance == (
        Decimal("-5.00") if model is Payment else Decimal("5.00")
    )


def test_validation_keeps_entry_token_and_original_section(client, entry):
    person, url, model, values = entry
    section = "payments" if model is Payment else "bookings"
    url += f"?section={section}"
    data = _form_data(client, url, values)
    for dialog in (False, True):
        headers = {"HTTP_ACCEPT": "application/json"} if dialog else {}
        response = client.post(url, {"entry_token": data["entry_token"]}, **headers)
        assert response.status_code == (422 if dialog else 200)
        body = response.json()["fields"] if dialog else response.content.decode()
        assert data["entry_token"] in body
        assert "errorlist" in body
        assert not model.objects.exists()
    result = client.post(url, data)
    assert result.url == reverse("participant-detail", args=[person.pk]) + f"?section={section}"
    assert model.objects.filter(participant=person).count() == 1


def test_missing_invalid_expired_or_foreign_token_fails_closed(client, entry, monkeypatch):
    person, url, model, values = entry
    data = _form_data(client, url, values)
    token = data["entry_token"]
    for invalid in (values, {**data, "entry_token": token + "x"}, {**data, "entry_token": [token, token]}):
        result = client.post(url, invalid)
        assert result.status_code == 200
        assert "ungültig oder abgelaufen" in result.content.decode()
    other = ParticipantFactory(camp=person.camp)
    assert client.post(url.replace(f"/{person.pk}/", f"/{other.pk}/"), data).status_code == 200
    other_route = "charge-create" if model is Payment else "payment-create"
    foreign_token = _form_data(client, reverse(other_route, args=[person.pk]), {})["entry_token"]
    assert client.post(url, {**data, "entry_token": foreign_token}).status_code == 200
    other_camp = CampFactory(year=2028)
    Participant.objects.filter(pk=person.pk).update(camp=other_camp)
    assert client.post(url, data).status_code == 200
    Participant.objects.filter(pk=person.pk).update(camp=person.camp)
    with monkeypatch.context() as patch:
        patch.setattr("django.core.signing.time.time", lambda: time() + 86400)
        assert client.post(url, data).status_code == 200
    client.force_login(SuperUserActorFactory())
    assert client.post(url, data).status_code == 200
    assert not model.objects.exists()


def test_expired_or_revoked_authorization_and_archive_block_replay(client, logged_in_admin, entry):
    person, url, model, values = entry
    data = _form_data(client, url, values)
    client.logout()
    assert client.post(url, data).url.startswith(reverse("login"))
    client.force_login(logged_in_admin)
    assert client.post(url, data).status_code == 200
    data = _form_data(client, url, values)
    logged_in_admin.groups.clear()
    assert client.post(url, data).url.startswith(reverse("login"))
    logged_in_admin.groups.add(GroupFactory(name=ADMIN_GROUP))
    Participant.objects.filter(pk=person.pk).update(archived_at=timezone.now())
    assert client.post(url, data).status_code == 404
    assert not model.objects.exists()


def test_retry_after_deletion_neither_restores_nor_replaces_entry(client, entry):
    person, url, model, values = entry
    data = _form_data(client, url, values)
    assert client.post(url, data).status_code == 302
    record = model.objects.get(participant=person)
    delete = "payment-delete" if model is Payment else "charge-delete"
    assert client.post(reverse(delete, args=[record.pk])).status_code == 302
    retry = client.post(url, data, HTTP_ACCEPT="application/json")
    assert retry.status_code == 422
    assert "bereits verwendet" in retry.json()["fields"]
    assert not model.objects.filter(deleted_at=None).exists()
    assert model.objects.count() == 1
    assert record.audit_logs.get().action == "deleted"
    assert calculate_participant_settlement(person).balance == Decimal("0.00")
    restore = "payment-audit-restore" if model is Payment else "booking-audit-restore"
    assert client.post(reverse(restore, args=[record.audit_logs.get().pk])).status_code == 302
    assert client.post(url, data).status_code == 302
    assert model.objects.get(deleted_at=None).pk == record.pk
    assert record.audit_logs.count() == 2


def test_retry_cannot_overwrite_a_later_audited_edit(client, logged_in_admin):
    person = ParticipantFactory()
    url = reverse("charge-create", args=[person.pk])
    original = {"kind": "other", "quantity": "1", "description": "Material", "unit_price": "5", "foerdersatz": "0"}
    data = _form_data(client, url, original)
    assert client.post(url, data).status_code == 302
    charge = person.charges.get()
    edit = reverse("charge-edit", args=[charge.pk])
    assert "entry_token" not in client.get(edit).context["form"].fields
    assert client.post(edit, {**original, "unit_price": "7"}).status_code == 302
    assert client.post(url, data, HTTP_ACCEPT="application/json").status_code == 422
    assert person.charges.get().entry_nonce == charge.entry_nonce
    assert charge.audit_logs.count() == 1
    assert calculate_participant_settlement(person).balance == Decimal("7.00")


@pytest.mark.parametrize("change", ["archive", "camp", "inactive", "role"])
def test_entry_rechecks_access_after_form_validation(client, logged_in_admin, entry, change, monkeypatch):
    person, url, model, values = entry
    data = _form_data(client, url, values)

    def change_access(**kwargs):
        if change == "archive":
            Participant.objects.filter(pk=person.pk).update(archived_at=timezone.now())
        elif change == "camp":
            Participant.objects.filter(pk=person.pk).update(camp=CampFactory(year=2028))
        elif change == "inactive":
            type(logged_in_admin).objects.filter(pk=logged_in_admin.pk).update(is_active=False)
        else:
            logged_in_admin.groups.clear()
        return create_participant_entry(**kwargs)

    monkeypatch.setattr(views, "create_participant_entry", change_access)
    response = client.post(url, data, HTTP_ACCEPT="application/json")
    if change in {"role", "inactive"}:
        assert response.status_code == 403
    else:
        assert response.status_code == 422
        assert "nicht mehr verfügbar" in response.json()["entry_error"]
    assert not model.objects.exists()


def test_charge_rechecks_guardian_before_inserting(client, logged_in_admin, monkeypatch):
    person = ParticipantFactory()
    member = ParticipantFamilyMemberFactory(guardian=person)
    other = ParticipantFactory(camp=person.camp)
    url = reverse("charge-create", args=[person.pk])
    values = {"kind": "other", "quantity": "1", "description": "Material", "unit_price": "5", "foerdersatz": "0"}
    data = _form_data(client, url, {**values, "family_member": member.pk})

    def move_member(**kwargs):
        ParticipantFamilyMember.objects.filter(pk=member.pk).update(guardian=other)
        return create_participant_entry(**kwargs)

    monkeypatch.setattr(views, "create_participant_entry", move_member)
    response = client.post(url, data, HTTP_ACCEPT="application/json")
    assert response.status_code == 422
    assert "Zielmitglied" in response.json()["entry_error"]
    assert not Charge.objects.exists()


def test_entry_requires_an_authenticated_actor():
    with pytest.raises(PermissionDenied):
        create_participant_entry(
            participant=ParticipantFactory(), actor_id=None, nonce=uuid4(), model=Payment, values={}
        )


def test_rolled_back_insert_does_not_consume_the_form(client, entry, monkeypatch):
    person, url, model, values = entry
    data = _form_data(client, url, values)
    save = model.save

    def failing_save(obj, *args, **kwargs):
        save(obj, *args, **kwargs)
        raise IntegrityError("unrelated constraint")

    with monkeypatch.context() as patch:
        patch.setattr(model, "save", failing_save)
        with pytest.raises(IntegrityError, match="unrelated constraint"):
            client.post(url, data)
    assert not model.objects.exists()
    assert client.post(url, data).status_code == 302
    assert model.objects.get().participant == person
