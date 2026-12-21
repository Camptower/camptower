from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from billing.permissions import EDITOR_GROUP
from tests.factories import GroupFactory, ParticipantFactory, PriceRuleFactory, SuperUserFactory, UserFactory


@pytest.mark.django_db
def test_participant_detail_sections_are_separate_pages_with_contextual_navigation(client):
    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())
    base = reverse("participant-detail", args=[participant.pk])

    overview = client.get(base)
    assert overview.status_code == 200
    assert b"Teilnehmerkennzahlen" in overview.content
    assert b"participant-bookings" not in overview.content
    assert b"manual-charge-dialog" not in overview.content
    assert f'href="{base}?section=bookings"'.encode() in overview.content

    bookings = client.get(base, {"section": "bookings"})
    assert bookings.status_code == 200
    assert b"Buchungen" in bookings.content
    assert b"manual-charge-dialog" in bookings.content
    assert b"participant-payments" not in bookings.content
    assert b'aria-current="page"' in bookings.content

    unknown = client.get(base, {"section": "unknown"})
    assert unknown.status_code == 404


@pytest.mark.django_db
def test_participant_profile_section_keeps_existing_pii_gate(client):
    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())

    response = client.get(
        reverse("participant-detail", args=[participant.pk]),
        {"section": "profile"},
    )

    assert response.status_code == 200
    assert b"Stammdaten und Aufenthalt" in response.content
    assert b"participant-bookings" not in response.content

    editor = UserFactory(username="section-editor")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    denied = client.get(
        reverse("participant-detail", args=[participant.pk]),
        {"section": "profile"},
    )
    assert denied.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("section", "visible_id", "hidden_id"),
    [
        ("payments", b"participant-payments", b"participant-payment-log"),
        ("payment-log", b"participant-payment-log", b"participant-payments"),
        ("automatic", b"participant-automatic", b"participant-bookings"),
        ("payouts", b"participant-payouts", b"participant-snapshots"),
        ("family", b"participant-family", b"participant-audit"),
        ("snapshots", b"participant-snapshots", b"participant-family"),
        ("audit", b"participant-audit", b"participant-snapshots"),
    ],
)
def test_participant_section_renders_only_its_destination(client, section, visible_id, hidden_id):
    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())

    response = client.get(reverse("participant-detail", args=[participant.pk]), {"section": section})

    assert response.status_code == 200
    assert visible_id in response.content
    assert hidden_id not in response.content
    assert response.content.count(b'aria-current="page"') == 1


@pytest.mark.django_db
def test_editor_gets_only_allowed_person_actions_in_contextual_navigation(client):
    participant = ParticipantFactory()
    editor = UserFactory(username="section-editor-actions")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)

    response = client.get(reverse("participant-detail", args=[participant.pk]))

    assert response.status_code == 200
    content = response.content
    assert b"Aktionen" in content
    assert b"Teilnehmer bearbeiten" in content
    assert b"Position buchen" in content
    assert b"PIN setzen" not in content
    assert b"PIN sperren" not in content
    assert b"Teilnehmer archivieren" not in content


@pytest.mark.django_db
def test_manual_booking_returns_to_its_selected_section_and_keeps_legacy_default(client):
    participant = ParticipantFactory()
    rule = PriceRuleFactory(camp=participant.camp, name="Kiosk-Getränk", unit_price=Decimal("2.00"))
    client.force_login(SuperUserFactory())
    base = reverse("participant-detail", args=[participant.pk])
    payload = {
        "action": "add_manual_charge",
        "price_rule_id": str(rule.pk),
        "quantity": "1",
        "description": "",
        "occurred_on": "2025-07-02",
    }

    section_response = client.post(f"{base}?section=bookings", payload)
    assert section_response["Location"] == f"{base}?section=bookings"

    legacy_response = client.post(base, payload)
    assert legacy_response["Location"] == base


@pytest.mark.django_db
def test_section_actions_return_to_the_same_person_and_accept_only_allowed_sections(client):
    from tests.factories import ChargeFactory

    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())
    detail = reverse("participant-detail", args=[participant.pk])
    charge = ChargeFactory(participant=participant)
    delete = reverse("charge-delete", args=[charge.pk])
    bookings = client.get(detail, {"section": "bookings"})
    assert f'formaction="{delete}?section=bookings"'.encode() in bookings.content
    assert client.post(f"{delete}?section=bookings").url == f"{detail}?section=bookings"
    batch = reverse("charge-batch-delete", args=[participant.pk])
    assert client.post(f"{batch}?section=bookings").url == f"{detail}?section=bookings"
    assert client.post(f"{batch}?section=//example.test").url == detail

    edit = reverse("participant-edit", args=[participant.pk])
    invalid = client.post(f"{edit}?section=profile", {"first_name": ""})
    assert invalid.context["form"].errors
    assert f'href="{detail}?section=profile"'.encode() in invalid.content

    editor = UserFactory(username="return-editor")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    assert f'href="{detail}?section=profile"'.encode() not in client.get(f"{edit}?section=profile").content


@pytest.mark.django_db
def test_admin_profile_section_edits_only_profile_fields_inline_and_keeps_scope(client):
    participant = ParticipantFactory(
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.test",
        phone="0201 100",
        birth_date=date(1990, 1, 2),
        postal_code="45127",
        gender="w",
        arrival_date=date(2026, 7, 1),
        departure_date=date(2026, 7, 8),
        notes="Unverändert",
    )
    client.force_login(SuperUserFactory())
    detail = reverse("participant-detail", args=[participant.pk])
    profile_url = f"{detail}?section=profile"

    response = client.get(profile_url)
    assert response.status_code == 200
    assert b'id="participant-profile"' in response.content
    assert f'href="{profile_url}&amp;edit=1"'.encode() in response.content
    profile_markup = response.content.split(b'id="participant-profile"', 1)[1].split(b"</section>", 1)[0]
    assert b"Teilnehmer bearbeiten" not in profile_markup

    # The no-JavaScript fallback shows the same profile form on the same detail route.
    fallback = client.get(f"{profile_url}&edit=1")
    assert fallback.status_code == 200
    assert b'id="participant-profile-form"' in fallback.content
    assert fallback.context["profile_editing"]
    assert set(fallback.context["profile_form"].fields) == {
        "email",
        "phone",
        "birth_date",
        "postal_code",
        "gender",
        "kjfp_role",
        "arrival_date",
        "departure_date",
    }

    payload = {
        "action": "update_profile",
        "email": "ada.updated@example.test",
        "phone": "0201 200",
        "birth_date": "1991-02-03",
        "postal_code": "45128",
        "gender": "d",
        "kjfp_role": "L",
        "arrival_date": "2026-07-02",
        "departure_date": "2026-07-09",
    }
    saved = client.post(profile_url, {**payload, "first_name": "Other", "notes": "Changed"})
    assert saved.status_code == 302
    assert saved["Location"] == profile_url
    participant.refresh_from_db()
    for field in fallback.context["profile_form"].fields:
        assert str(getattr(participant, field)) == payload[field]
    assert participant.booked_nights == 7
    assert (participant.first_name, participant.last_name, participant.notes) == ("Ada", "Lovelace", "Unverändert")

    invalid = client.post(
        profile_url,
        {**payload, "arrival_date": "2026-07-10", "departure_date": "2026-07-09"},
    )
    assert invalid.status_code == 200
    assert invalid.context["profile_form"].errors["departure_date"]
    participant.refresh_from_db()
    assert participant.arrival_date == date(2026, 7, 2)
    assert invalid.context["participant"].arrival_date == participant.arrival_date
    assert invalid.context["profile_form"]["arrival_date"].value() == "2026-07-10"

    switch = reverse("camp-quick-feature", args=[participant.camp_id, "kjfp"])
    assert client.post(switch, {"enabled": "0"}).status_code == 302
    assert "kjfp_role" not in client.get(profile_url).context["profile_form"].fields
    assert client.post(profile_url, {**payload, "kjfp_role": "M"}).status_code == 302
    participant.refresh_from_db()
    assert participant.kjfp_role == "L"

    editor = UserFactory(username="profile-edit-restricted")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    denied = client.post(profile_url, {**payload, "email": "other@example.test"})
    assert denied.status_code == 404
    participant.refresh_from_db()
    assert participant.email == "ada.updated@example.test"
