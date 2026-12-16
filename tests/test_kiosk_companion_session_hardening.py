from datetime import timedelta
from decimal import Decimal
from importlib import import_module

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from billing.kiosk_access import KIOSK_FAMILY_MEMBER_SESSION_KEY, KIOSK_PARTICIPANT_SESSION_KEY
from billing.models import (
    CampFeatureOverride,
    Charge,
    ParticipantBookingLink,
    ParticipantFamilyMember,
    Settlement,
    SettlementRun,
)
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from billing.views import (
    _accepted_booking_link_between,
    _accepted_booking_links,
    _is_kiosk_quick_charge_cancelable,
)
from tests.conftest import AuthorizedKioskClient
from tests.factories import (
    CampFactory,
    ExpenseFactory,
    GroupFactory,
    ParticipantFactory,
    SuperUserFactory,
    UserFactory,
)
from tests.kiosk_helpers import authenticate_kiosk_session


def _active_camp(*, show_kiosk_invoices: bool = True):
    today = timezone.localdate()
    return CampFactory(
        is_active=True,
        show_kiosk_invoices=show_kiosk_invoices,
        starts_on=today - timedelta(days=2),
        ends_on=today + timedelta(days=7),
    )


def _participant_with_pin(camp, *, first_name: str = "Ada", last_name: str = "Lovelace", pin: str = "1357", **kwargs):
    participant = ParticipantFactory(camp=camp, first_name=first_name, last_name=last_name, **kwargs)
    participant.pin.set_pin(pin)
    participant.pin.save()
    return participant


def _companion_with_pin(guardian, *, first_name: str = "Grace", last_name: str = "Hopper", pin: str = "2468"):
    companion = ParticipantFamilyMember.objects.create(
        guardian=guardian,
        first_name=first_name,
        last_name=last_name,
        role=ParticipantFamilyMember.Role.COMPANION,
        is_active=True,
    )
    companion.pin.set_pin(pin)
    companion.pin.save()
    return companion


def _authenticate(client: AuthorizedKioskClient, participant, *, family_member=None) -> None:
    session = client.session
    if family_member is None:
        session.pop(KIOSK_FAMILY_MEMBER_SESSION_KEY, None)
    authenticate_kiosk_session(session, participant, family_member=family_member)
    session.save()


@pytest.mark.django_db
@pytest.mark.parametrize("route_name", ["kiosk-home", "central-kiosk-home"])
def test_companion_cannot_update_guardian_attendance_dates_while_guardian_can(kiosk_client, route_name):
    camp = _active_camp()
    today = timezone.localdate()
    initial_arrival = today - timedelta(days=1)
    initial_departure = today + timedelta(days=3)
    guardian = _participant_with_pin(
        camp,
        arrival_date=initial_arrival,
        departure_date=initial_departure,
    )
    companion = _companion_with_pin(guardian)
    _authenticate(kiosk_client, guardian, family_member=companion)

    new_arrival = today.isoformat()
    new_departure = (today + timedelta(days=6)).isoformat()
    companion_response = kiosk_client.post(
        reverse(route_name),
        {
            "action": "update_attendance_dates",
            "arrival_date": new_arrival,
            "departure_date": new_departure,
        },
    )

    assert companion_response.status_code == 403
    guardian.refresh_from_db()
    assert guardian.arrival_date == initial_arrival
    assert guardian.departure_date == initial_departure
    assert guardian.booked_nights == 4

    primary_client = AuthorizedKioskClient()
    _authenticate(primary_client, guardian)
    guardian_response = primary_client.post(
        reverse(route_name),
        {
            "action": "update_attendance_dates",
            "arrival_date": new_arrival,
            "departure_date": new_departure,
        },
    )

    assert guardian_response.status_code == 302
    guardian.refresh_from_db()
    assert guardian.arrival_date == today
    assert guardian.departure_date == today + timedelta(days=6)
    assert guardian.booked_nights == 6


@pytest.mark.django_db
def test_companion_is_denied_settlement_pdfs_and_invoice_links_while_guardian_keeps_access(kiosk_client):
    camp = _active_camp(show_kiosk_invoices=True)
    guardian = _participant_with_pin(camp, first_name="Ada", last_name="Lovelace")
    companion = _companion_with_pin(guardian, first_name="Grace", last_name="Hopper")
    partner = _participant_with_pin(camp, first_name="Alan", last_name="Turing", pin="9753")
    ParticipantBookingLink.objects.create(
        inviter=guardian,
        invitee=partner,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    admin_user = SuperUserFactory(username="settlement.admin")
    older_run = SettlementRun.objects.create(camp=camp, version=1, calculated_by=admin_user)
    latest_run = SettlementRun.objects.create(camp=camp, version=2, calculated_by=admin_user)
    guardian_older_settlement = Settlement.objects.create(
        run=older_run,
        participant=guardian,
        total_due=Decimal("20.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("20.00"),
    )
    guardian_settlement = Settlement.objects.create(
        run=latest_run,
        participant=guardian,
        total_due=Decimal("50.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("50.00"),
    )
    partner_settlement = Settlement.objects.create(
        run=latest_run,
        participant=partner,
        total_due=Decimal("30.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("30.00"),
    )
    _authenticate(kiosk_client, guardian, family_member=companion)

    for url in (
        reverse("kiosk-settlement-pdf", args=[guardian_settlement.pk]),
        reverse("kiosk-settlement-pdf", args=[partner_settlement.pk]),
        reverse("kiosk-current-settlement-pdf"),
        reverse("kiosk-participant-current-settlement-pdf", args=[guardian.pk]),
        reverse("kiosk-participant-current-settlement-pdf", args=[partner.pk]),
    ):
        assert kiosk_client.get(url).status_code == 403

    central_client = AuthorizedKioskClient()
    _authenticate(central_client, guardian, family_member=companion)
    for url in (
        reverse("central-kiosk-settlement-pdf", args=[guardian_settlement.pk]),
        reverse("central-kiosk-settlement-pdf", args=[partner_settlement.pk]),
        reverse("central-kiosk-current-settlement-pdf"),
        reverse("central-kiosk-participant-current-settlement-pdf", args=[guardian.pk]),
        reverse("central-kiosk-participant-current-settlement-pdf", args=[partner.pk]),
    ):
        assert central_client.get(url).status_code == 403

    home_response = kiosk_client.get(reverse("kiosk-home"))
    assert home_response.status_code == 200
    assert home_response.context["historic_settlements"] == []
    assert home_response.context["latest_settlement"] is None
    assert home_response.context["archived_settlements"] == []
    home_html = home_response.content.decode("utf-8")
    assert reverse("kiosk-current-settlement-pdf") not in home_html
    assert reverse("kiosk-settlement-pdf", args=[guardian_settlement.pk]) not in home_html
    assert reverse("kiosk-settlement-pdf", args=[guardian_older_settlement.pk]) not in home_html
    assert "Meine Rechnungen" not in home_html

    partner_response = kiosk_client.get(reverse("kiosk-partner-activity"))
    assert partner_response.status_code == 200
    assert partner_response.context["partner_invoice_accounts"] == []
    partner_html = partner_response.content.decode("utf-8")
    assert reverse("kiosk-participant-current-settlement-pdf", args=[partner.pk]) not in partner_html
    assert reverse("kiosk-settlement-pdf", args=[partner_settlement.pk]) not in partner_html

    primary_client = AuthorizedKioskClient()
    _authenticate(primary_client, guardian)
    for url in (
        reverse("kiosk-settlement-pdf", args=[guardian_settlement.pk]),
        reverse("kiosk-settlement-pdf", args=[partner_settlement.pk]),
        reverse("kiosk-current-settlement-pdf"),
        reverse("kiosk-participant-current-settlement-pdf", args=[guardian.pk]),
        reverse("kiosk-participant-current-settlement-pdf", args=[partner.pk]),
    ):
        pdf_response = primary_client.get(url)
        assert pdf_response.status_code == 200
        assert pdf_response["Content-Type"] == "application/pdf"

    guardian_home_html = primary_client.get(reverse("kiosk-home")).content.decode("utf-8")
    assert reverse("kiosk-current-settlement-pdf") in guardian_home_html
    assert reverse("kiosk-settlement-pdf", args=[guardian_settlement.pk]) in guardian_home_html
    guardian_partner_html = primary_client.get(reverse("kiosk-partner-activity")).content.decode("utf-8")
    assert reverse("kiosk-participant-current-settlement-pdf", args=[partner.pk]) in guardian_partner_html
    assert reverse("kiosk-settlement-pdf", args=[partner_settlement.pk]) in guardian_partner_html


@pytest.mark.django_db
def test_companion_post_camp_kiosk_home_hides_invoice_pdf_links(kiosk_client):
    today = timezone.localdate()
    camp = CampFactory(
        is_active=True,
        show_kiosk_invoices=True,
        starts_on=today - timedelta(days=14),
        ends_on=today - timedelta(days=1),
    )
    guardian = _participant_with_pin(camp)
    companion = _companion_with_pin(guardian)
    admin_user = SuperUserFactory(username="postcamp.admin")
    older_run = SettlementRun.objects.create(camp=camp, version=1, calculated_by=admin_user)
    latest_run = SettlementRun.objects.create(camp=camp, version=2, calculated_by=admin_user)
    older_settlement = Settlement.objects.create(
        run=older_run,
        participant=guardian,
        total_due=Decimal("10.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("10.00"),
    )
    latest_settlement = Settlement.objects.create(
        run=latest_run,
        participant=guardian,
        total_due=Decimal("25.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("25.00"),
    )
    _authenticate(kiosk_client, guardian, family_member=companion)

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert response.context["historic_settlements"] == []
    assert response.context["latest_settlement"] is None
    assert response.context["archived_settlements"] == []
    content = response.content.decode("utf-8")
    assert reverse("kiosk-current-settlement-pdf") not in content
    assert reverse("kiosk-settlement-pdf", args=[latest_settlement.pk]) not in content
    assert reverse("kiosk-settlement-pdf", args=[older_settlement.pk]) not in content


@pytest.mark.django_db
def test_companion_cannot_download_or_see_guardian_expense_receipt_while_guardian_and_editor_can(
    kiosk_client,
    client,
    settings,
    tmp_path,
):
    settings.MEDIA_ROOT = tmp_path
    camp = _active_camp()
    guardian = _participant_with_pin(camp)
    companion = _companion_with_pin(guardian)
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
    expense = ExpenseFactory(
        camp=camp,
        participant=guardian,
        description="Brötchenbeleg",
        receipt=SimpleUploadedFile("broetchen.pdf", pdf_bytes, content_type="application/pdf"),
    )
    receipt_url = reverse("expense-receipt", args=[expense.pk])

    try:
        _authenticate(kiosk_client, guardian, family_member=companion)
        companion_download = kiosk_client.get(receipt_url)
        companion_home = kiosk_client.get(reverse("kiosk-home"))

        assert companion_download.status_code == 404
        assert companion_home.status_code == 200
        assert receipt_url not in companion_home.content.decode("utf-8")

        primary_client = AuthorizedKioskClient()
        _authenticate(primary_client, guardian)
        guardian_download = primary_client.get(receipt_url)
        guardian_home = primary_client.get(reverse("kiosk-home"))

        assert guardian_download.status_code == 200
        assert b"".join(guardian_download.streaming_content) == pdf_bytes
        assert guardian_home.status_code == 200
        assert receipt_url in guardian_home.content.decode("utf-8")

        editor = UserFactory(username="bearbeiter.user", email="bearbeiter@example.test", is_active=True)
        editor.groups.add(GroupFactory(name=EDITOR_GROUP))
        client.force_login(editor)
        editor_download = client.get(receipt_url)

        assert editor_download.status_code == 200
        assert b"".join(editor_download.streaming_content) == pdf_bytes
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
def test_companion_can_only_see_and_cancel_own_quick_charges(kiosk_client):
    camp = _active_camp()
    guardian = _participant_with_pin(camp, first_name="Ada", last_name="Lovelace")
    companion = _companion_with_pin(guardian, first_name="Grace", last_name="Hopper", pin="2468")
    other_companion = _companion_with_pin(guardian, first_name="Katherine", last_name="Johnson", pin="3579")
    child = ParticipantFamilyMember.objects.create(
        guardian=guardian,
        first_name="Charles",
        last_name="Lovelace",
        role=ParticipantFamilyMember.Role.CHILD,
        is_active=True,
    )
    partner = _participant_with_pin(camp, first_name="Alan", last_name="Turing", pin="9753")
    ParticipantBookingLink.objects.create(
        inviter=guardian,
        invitee=partner,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )

    guardian_charge = Charge.objects.create(
        participant=guardian,
        family_member=None,
        kiosk_booked_by=guardian,
        kind=Charge.Kind.DRINK,
        description="Wasser Hauptkonto (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    child_charge = Charge.objects.create(
        participant=guardian,
        family_member=child,
        kiosk_booked_by=guardian,
        kind=Charge.Kind.DRINK,
        description="Wasser Kind (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    other_companion_charge = Charge.objects.create(
        participant=guardian,
        family_member=other_companion,
        kiosk_booked_by=guardian,
        kind=Charge.Kind.DRINK,
        description="Wasser andere Begleitung (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    partner_charge = Charge.objects.create(
        participant=partner,
        family_member=None,
        kiosk_booked_by=partner,
        kind=Charge.Kind.DRINK,
        description="Wasser Partner (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    partner_booked_by_guardian_charge = Charge.objects.create(
        participant=partner,
        family_member=None,
        kiosk_booked_by=guardian,
        kind=Charge.Kind.DRINK,
        description="Wasser Partner über Hauptkonto (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    own_companion_charge = Charge.objects.create(
        participant=guardian,
        family_member=companion,
        kiosk_booked_by=guardian,
        kind=Charge.Kind.DRINK,
        description="Wasser eigene Begleitung (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )

    _authenticate(kiosk_client, guardian, family_member=companion)
    home_response = kiosk_client.get(reverse("kiosk-home"))
    assert home_response.status_code == 200
    recent = home_response.context["recent_quick_charges"]
    assert [charge.pk for charge in recent] == [own_companion_charge.pk]
    assert recent[0].is_kiosk_cancelable is True
    home_html = home_response.content.decode("utf-8")
    assert f'data-charge-id="{own_companion_charge.pk}"' in home_html

    forbidden_charges = (
        guardian_charge,
        child_charge,
        other_companion_charge,
        partner_charge,
        partner_booked_by_guardian_charge,
    )
    for forbidden_charge in forbidden_charges:
        assert f'data-charge-id="{forbidden_charge.pk}"' not in home_html
        assert _is_kiosk_quick_charge_cancelable(forbidden_charge, guardian, actor_family_member=companion) is False
        cancel_response = kiosk_client.post(
            reverse("kiosk-home"),
            {"action": "quick_cancel", "charge_id": forbidden_charge.pk},
        )
        assert cancel_response.status_code == 200
        forbidden_charge.refresh_from_db()
        assert forbidden_charge.deleted_at is None

    assert _is_kiosk_quick_charge_cancelable(own_companion_charge, guardian, actor_family_member=companion) is True
    own_cancel_response = kiosk_client.post(
        reverse("kiosk-home"),
        {"action": "quick_cancel", "charge_id": own_companion_charge.pk},
    )
    assert own_cancel_response.status_code == 302
    own_companion_charge.refresh_from_db()
    assert own_companion_charge.deleted_at is not None


@pytest.mark.django_db
def test_companion_cannot_cancel_own_quick_charge_after_cancel_window(kiosk_client):
    camp = _active_camp()
    guardian = _participant_with_pin(camp)
    companion = _companion_with_pin(guardian)
    expired_charge = Charge.objects.create(
        participant=guardian,
        family_member=companion,
        kiosk_booked_by=guardian,
        kind=Charge.Kind.DRINK,
        description="Abgelaufene Begleiterbuchung (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    Charge.objects.filter(pk=expired_charge.pk).update(created_at=timezone.now() - timedelta(minutes=16))
    expired_charge.refresh_from_db()

    _authenticate(kiosk_client, guardian, family_member=companion)
    home_response = kiosk_client.get(reverse("kiosk-home"))
    assert home_response.status_code == 200
    assert [charge.pk for charge in home_response.context["recent_quick_charges"]] == [expired_charge.pk]
    assert home_response.context["recent_quick_charges"][0].is_kiosk_cancelable is False

    cancel_response = kiosk_client.post(
        reverse("kiosk-home"),
        {"action": "quick_cancel", "charge_id": expired_charge.pk},
    )
    assert cancel_response.status_code == 200
    expired_charge.refresh_from_db()
    assert expired_charge.deleted_at is None


@pytest.mark.django_db
def test_disabled_partners_feature_revokes_partner_helpers_pdfs_invoice_accounts_and_cancelability(kiosk_client):
    camp = _active_camp(show_kiosk_invoices=True)
    actor = _participant_with_pin(camp, first_name="Ada", last_name="Lovelace")
    partner = _participant_with_pin(camp, first_name="Grace", last_name="Hopper", pin="2468")
    ParticipantBookingLink.objects.create(
        inviter=actor,
        invitee=partner,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    run = SettlementRun.objects.create(camp=camp, version=1, calculated_by=SuperUserFactory(username="gate.admin"))
    actor_settlement = Settlement.objects.create(
        run=run,
        participant=actor,
        total_due=Decimal("15.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("15.00"),
    )
    partner_settlement = Settlement.objects.create(
        run=run,
        participant=partner,
        total_due=Decimal("25.00"),
        total_paid=Decimal("0.00"),
        total_advanced=Decimal("0.00"),
        balance=Decimal("25.00"),
    )
    partner_charge = Charge.objects.create(
        participant=partner,
        kiosk_booked_by=partner,
        kind=Charge.Kind.DRINK,
        description="Partnergetränk (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
    )
    CampFeatureOverride.objects.create(camp=camp, feature_id="partners", enabled=False)

    assert list(_accepted_booking_links(actor)) == []
    assert _accepted_booking_link_between(actor, partner) is None
    assert _accepted_booking_link_between(partner, actor) is None
    assert _is_kiosk_quick_charge_cancelable(partner_charge, actor) is False

    _authenticate(kiosk_client, actor)
    assert kiosk_client.get(reverse("kiosk-settlement-pdf", args=[partner_settlement.pk])).status_code == 403
    assert kiosk_client.get(reverse("kiosk-participant-current-settlement-pdf", args=[partner.pk])).status_code == 403

    activity_response = kiosk_client.get(reverse("kiosk-partner-activity"))
    assert activity_response.status_code == 200
    assert activity_response.context["partner_invoice_accounts"] == []
    assert list(activity_response.context["accepted_links"]) == []
    activity_html = activity_response.content.decode("utf-8")
    assert reverse("kiosk-participant-current-settlement-pdf", args=[partner.pk]) not in activity_html
    assert reverse("kiosk-settlement-pdf", args=[partner_settlement.pk]) not in activity_html

    cancel_response = kiosk_client.post(
        reverse("kiosk-home"),
        {"action": "quick_cancel", "charge_id": partner_charge.pk},
    )
    assert cancel_response.status_code == 200
    partner_charge.refresh_from_db()
    assert partner_charge.deleted_at is None

    assert kiosk_client.get(reverse("kiosk-settlement-pdf", args=[actor_settlement.pk])).status_code == 200
    assert kiosk_client.get(reverse("kiosk-participant-current-settlement-pdf", args=[actor.pk])).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("identity_kind", ["participant", "companion"])
def test_kiosk_login_rotates_session_key_and_invalidates_pre_login_session(kiosk_client, settings, identity_kind):
    camp = _active_camp()
    guardian = _participant_with_pin(camp, first_name="Ada", last_name="Lovelace", pin="1357")
    companion = _companion_with_pin(guardian, first_name="Grace", last_name="Hopper", pin="2468")
    if identity_kind == "participant":
        token = f"participant-{guardian.pk}"
        pin = "1357"
    else:
        token = f"family-{companion.pk}"
        pin = "2468"

    pre_session = kiosk_client.session
    pre_session["pre_login_marker"] = "fixated-session"
    pre_session.save()
    old_session_key = pre_session.session_key
    assert old_session_key
    kiosk_client.cookies[settings.SESSION_COOKIE_NAME] = old_session_key

    login_response = kiosk_client.post(
        reverse("kiosk-login"),
        {"participant": token, "pin": pin},
    )

    assert login_response.status_code == 302
    assert login_response["Location"] == reverse("kiosk-home")
    new_session_key = kiosk_client.session.session_key
    assert new_session_key
    assert new_session_key != old_session_key
    assert kiosk_client.cookies[settings.SESSION_COOKIE_NAME].value == new_session_key
    assert kiosk_client.session[KIOSK_PARTICIPANT_SESSION_KEY] == guardian.pk
    if identity_kind == "companion":
        assert kiosk_client.session[KIOSK_FAMILY_MEMBER_SESSION_KEY] == companion.pk
    else:
        assert KIOSK_FAMILY_MEMBER_SESSION_KEY not in kiosk_client.session

    session_engine = import_module(settings.SESSION_ENGINE)
    old_store = session_engine.SessionStore(session_key=old_session_key)
    assert old_store.exists(old_session_key) is False
    old_data = old_store.load()
    assert KIOSK_PARTICIPANT_SESSION_KEY not in old_data
    assert KIOSK_FAMILY_MEMBER_SESSION_KEY not in old_data

    replay_client = AuthorizedKioskClient()
    replay_client.cookies[settings.SESSION_COOKIE_NAME] = old_session_key
    replay_response = replay_client.get(reverse("kiosk-home"))
    assert replay_response.status_code == 302
    assert replay_response["Location"] == reverse("kiosk-login")


@pytest.mark.django_db
def test_debug_ip_denies_non_superusers_and_allows_active_superuser(client, monkeypatch):
    monkeypatch.setenv("KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES", "10.0.0.1")
    monkeypatch.setenv("GUNICORN_CMD_ARGS", "--workers=2")
    url = reverse("debug-ip")

    plain_user = UserFactory(username="plain.user", email="plain@example.test", is_active=True)
    staff_user = UserFactory(username="staff.user", email="staff@example.test", is_active=True, is_staff=True)
    editor_user = UserFactory(username="editor.user", email="editor@example.test", is_active=True, is_staff=True)
    editor_user.groups.add(GroupFactory(name=EDITOR_GROUP))
    admin_group_user = UserFactory(
        username="admin.group.user",
        email="admin.group@example.test",
        is_active=True,
        is_staff=True,
    )
    admin_group_user.groups.add(GroupFactory(name=ADMIN_GROUP))
    inactive_superuser = UserFactory(
        username="inactive.super",
        email="inactive.super@example.test",
        is_active=False,
        is_staff=True,
        is_superuser=True,
    )

    for caller in (None, plain_user, staff_user, editor_user, admin_group_user, inactive_superuser):
        client.logout()
        if caller is not None:
            client.force_login(caller)
        response = client.get(url)
        assert response.status_code != 200
        assert response.status_code == 302
        assert reverse("login") in response["Location"]
        body = response.content.decode("utf-8")
        assert "ENV_PROXY" not in body
        assert "ENV_GUNICORN" not in body
        assert "10.0.0.1" not in body
        assert "--workers=2" not in body

    active_superuser = SuperUserFactory(username="active.super", email="super@example.test", is_active=True)
    client.force_login(active_superuser)
    allowed_response = client.get(url)
    assert allowed_response.status_code == 200
    payload = allowed_response.json()
    assert payload["ENV_PROXY"] == "10.0.0.1"
    assert payload["ENV_GUNICORN"] == "--workers=2"
    assert "REMOTE_ADDR" in payload
