from datetime import time
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from pypdf import PdfWriter

from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, set_kiosk_access_cookie
from billing.models import (
    BookingAuditLog,
    Camp,
    CampKioskAccess,
    Charge,
    DailyShiftTemplate,
    EmailBatch,
    EmailConfiguration,
    Expense,
    Participant,
    Payment,
    PriceRule,
)
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP, HUEBERS_GROUP
from tests.factories import (
    ActorFactory,
    CampFactory,
    ChargeFactory,
    ExpenseFactory,
    GroupFactory,
    ParticipantFactory,
    PriceRuleFactory,
    SuperUserActorFactory,
    UserFactory,
)
from tests.kiosk_helpers import authenticate_kiosk_session


@pytest.fixture
def editor_user():
    user = ActorFactory(username="editor")
    user.groups.add(GroupFactory(name=EDITOR_GROUP))
    return user


@pytest.fixture
def huebers_user():
    user = ActorFactory(username="huebers")
    user.groups.add(GroupFactory(name=HUEBERS_GROUP))
    return user


@pytest.fixture
def admin_user():
    return SuperUserActorFactory(username="admin")


@pytest.fixture
def admin_group_user():
    user = ActorFactory(username="admin-group")
    user.groups.add(GroupFactory(name=ADMIN_GROUP))
    return user


@pytest.fixture
def permission_dataset():
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    rule = PriceRuleFactory(camp=camp, kind=PriceRule.Kind.DRINK, name="Cola", unit_price=Decimal("2.00"))
    charge = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.OTHER,
        description="Editierbar",
        quantity=Decimal("1.00"),
        unit_price=Decimal("2.00"),
    )
    managed_user = UserFactory(username="managed", email="managed@example.test")
    return {
        "camp": camp,
        "participant": participant,
        "price_rule": rule,
        "charge": charge,
        "managed_user": managed_user,
    }


def _login_redirect(response):
    assert response.status_code == 302
    assert reverse("login") in response["Location"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter"),
    [
        ("user-list", lambda data: []),
        ("user-create", lambda data: []),
        ("user-edit", lambda data: [data["managed_user"].pk]),
        ("user-password-reset", lambda data: [data["managed_user"].pk]),
        ("camp-create", lambda data: []),
        ("camp-edit", lambda data: [data["camp"].pk]),
        ("pin-set", lambda data: [data["participant"].pk]),
        ("charge-edit", lambda data: [data["charge"].pk]),
        ("price-rule-create", lambda data: [data["camp"].pk]),
        ("price-rule-edit", lambda data: [data["price_rule"].pk]),
    ],
)
def test_admin_only_get_views_reject_anonymous_and_editor(
    client,
    editor_user,
    permission_dataset,
    route_name,
    arg_getter,
):
    url = reverse(route_name, args=arg_getter(permission_dataset))

    _login_redirect(client.get(url))

    client.force_login(editor_user)
    _login_redirect(client.get(url))


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter"),
    [
        ("user-list", lambda data: []),
        ("user-create", lambda data: []),
        ("user-edit", lambda data: [data["managed_user"].pk]),
        ("user-password-reset", lambda data: [data["managed_user"].pk]),
        ("camp-create", lambda data: []),
        ("camp-edit", lambda data: [data["camp"].pk]),
        ("pin-set", lambda data: [data["participant"].pk]),
        ("charge-edit", lambda data: [data["charge"].pk]),
        ("price-rule-create", lambda data: [data["camp"].pk]),
        ("price-rules-manage", lambda data: [data["camp"].pk]),
        ("price-rule-edit", lambda data: [data["price_rule"].pk]),
    ],
)
def test_management_get_views_allow_admin(client, admin_user, permission_dataset, route_name, arg_getter):
    client.force_login(admin_user)

    response = client.get(reverse(route_name, args=arg_getter(permission_dataset)))

    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("filename", "content_type", "expected_disposition"),
    [
        ("rechnung.pdf", "application/pdf", "inline"),
        ("rechnung.png", "image/png", "inline"),
        ("rechnung.jpg", "image/jpeg", "inline"),
        ("rechnung.heic", "image/heic", "inline"),
        ("rechnung.legacy", "application/octet-stream", "attachment"),
    ],
)
def test_expense_receipt_download_sets_safe_preview_headers(
    client,
    editor_user,
    permission_dataset,
    filename,
    content_type,
    expected_disposition,
):
    receipt_content = b"editor receipt"
    expense = Expense.objects.create(
        camp=permission_dataset["camp"],
        participant=permission_dataset["participant"],
        category="Einkauf",
        description="Belegtest",
        amount=Decimal("7.50"),
        receipt=SimpleUploadedFile(filename, receipt_content, content_type=content_type),
    )
    client.force_login(editor_user)

    try:
        response = client.get(reverse("expense-receipt", args=[expense.pk]))

        assert response.status_code == 200
        stored_basename = Path(expense.receipt.name).name
        assert response["Content-Disposition"] == f'{expected_disposition}; filename="{stored_basename}"'
        assert "rechnung" not in response["Content-Disposition"]
        assert response["Content-Type"] == content_type
        assert response["Cache-Control"] == "private, no-store"
        if content_type == "application/pdf":
            assert response["X-Frame-Options"] == "SAMEORIGIN"
            assert response["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'self'"
        assert b"".join(response.streaming_content) == receipt_content
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
def test_expense_receipt_download_rejects_anonymous_without_kiosk_session(client, permission_dataset):
    expense = Expense.objects.create(
        camp=permission_dataset["camp"],
        participant=permission_dataset["participant"],
        category="Einkauf",
        description="Privater Beleg",
        amount=Decimal("7.50"),
        receipt=SimpleUploadedFile("privat.pdf", b"private receipt", content_type="application/pdf"),
    )

    try:
        response = client.get(reverse("expense-receipt", args=[expense.pk]))

        assert response.status_code == 403
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
@pytest.mark.parametrize("caller", ["anonymous", "non_editor", "unauthorized_kiosk"])
def test_unauthorized_receipt_requests_do_not_reveal_receipt_existence(client, caller):
    camp = CampFactory(is_active=True, name=f"Oracle-Testlager-{caller}")
    owner = ParticipantFactory(camp=camp, first_name="Owner")
    stranger = ParticipantFactory(camp=camp, first_name="Stranger")
    with_receipt = Expense.objects.create(
        camp=camp,
        participant=owner,
        category="Einkauf",
        description="Mit Beleg",
        amount=Decimal("7.50"),
        receipt=SimpleUploadedFile("oracle.pdf", b"private receipt", content_type="application/pdf"),
    )
    without_receipt = Expense.objects.create(
        camp=camp,
        participant=owner,
        category="Einkauf",
        description="Ohne Beleg",
        amount=Decimal("7.50"),
    )
    if caller == "non_editor":
        client.force_login(ActorFactory(username="non-editor"))
    elif caller == "unauthorized_kiosk":
        access = CampKioskAccess.objects.create(camp=camp)
        access.set_pin("246810")
        access.save()
        cookie_response = HttpResponse()
        set_kiosk_access_cookie(cookie_response, access)
        client.cookies[KIOSK_ACCESS_COOKIE_NAME] = cookie_response.cookies[KIOSK_ACCESS_COOKIE_NAME].value
        session = client.session
        authenticate_kiosk_session(session, stranger)
        session.save()

    try:
        responses = [
            client.get(reverse("expense-receipt", args=[expense.pk])) for expense in (with_receipt, without_receipt)
        ]

        expected_status = 404 if caller == "unauthorized_kiosk" else 403
        assert responses[0].status_code == expected_status
        assert responses[1].status_code == expected_status
        assert responses[0].content == responses[1].content
        for response in responses:
            assert response["X-Frame-Options"] == "DENY"
            assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
    finally:
        with_receipt.receipt.delete(save=False)


@pytest.mark.django_db
def test_unauthorized_kiosk_receipt_requests_do_not_reveal_expense_row_existence(client):
    camp = CampFactory(is_active=True, name="Expense-ID-Oracle-Testlager")
    owner = ParticipantFactory(camp=camp, first_name="Owner")
    stranger = ParticipantFactory(camp=camp, first_name="Stranger")
    expense = Expense.objects.create(
        camp=camp,
        participant=owner,
        category="Einkauf",
        description="Privater Beleg",
        amount=Decimal("7.50"),
        receipt=SimpleUploadedFile("existing.pdf", b"private receipt", content_type="application/pdf"),
    )
    access = CampKioskAccess.objects.create(camp=camp)
    access.set_pin("246810")
    access.save()
    cookie_response = HttpResponse()
    set_kiosk_access_cookie(cookie_response, access)
    client.cookies[KIOSK_ACCESS_COOKIE_NAME] = cookie_response.cookies[KIOSK_ACCESS_COOKIE_NAME].value
    session = client.session
    authenticate_kiosk_session(session, stranger)
    session.save()

    try:
        existing_response = client.get(reverse("expense-receipt", args=[expense.pk]))
        unknown_response = client.get(reverse("expense-receipt", args=[expense.pk + 1]))

        assert existing_response.status_code == 404
        assert unknown_response.status_code == 404
        assert existing_response.content == unknown_response.content
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
def test_expense_receipt_download_returns_not_found_when_receipt_is_missing(client, editor_user, permission_dataset):
    expense = Expense.objects.create(
        camp=permission_dataset["camp"],
        participant=permission_dataset["participant"],
        category="Einkauf",
        description="Ohne Beleg",
        amount=Decimal("7.50"),
    )
    client.force_login(editor_user)

    response = client.get(reverse("expense-receipt", args=[expense.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_expense_receipt_download_returns_not_found_when_file_is_missing(client, editor_user, permission_dataset):
    expense = Expense.objects.create(
        camp=permission_dataset["camp"],
        participant=permission_dataset["participant"],
        category="Einkauf",
        description="Verwaister Beleg",
        amount=Decimal("7.50"),
        receipt=SimpleUploadedFile("verwaist.pdf", b"missing receipt", content_type="application/pdf"),
    )
    receipt_name = expense.receipt.name
    expense.receipt.delete(save=False)
    Expense.objects.filter(pk=expense.pk).update(receipt=receipt_name)
    client.force_login(editor_user)

    response = client.get(reverse("expense-receipt", args=[expense.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("full_page", [True, False])
def test_registration_error_keeps_only_the_requested_form_bound_without_contact_details(
    client, editor_user, full_page, django_capture_on_commit_callbacks
):
    client.force_login(editor_user)
    first = ParticipantFactory(status=Participant.Status.PENDING_APPROVAL)
    pending = ParticipantFactory(
        camp=first.camp,
        status=Participant.Status.PENDING_APPROVAL,
        email="privat@example.test",
        phone="+49 555 0100",
    )
    pending.pin.set_pin("2468")
    pending.pin.save()
    before = list(Participant.objects.order_by("pk").values())
    url = reverse(
        "participant-approve-registration",
        args=[pending.camp_id, pending.pk],
        query={"review": pending.pk} if full_page else None,
    )
    payload = {
        "is_child": "on",
        "is_youth_group": "on",
        "hilfssatz": "1.2000",
        "berufssatz": "0.3750",
        "price_attributes_confirmed": "on",
    }
    with django_capture_on_commit_callbacks() as callbacks:
        response = client.post(url, payload)

    assert list(Participant.objects.order_by("pk").values()) == before
    assert not callbacks
    assert response.status_code == 422
    other, selected = response.context["pending_registration_rows"]
    assert not other["approval_form"].is_bound
    form = selected["approval_form"]
    assert form.is_bound and form.instance.pk == pending.pk
    assert set(form.errors) == {"hilfssatz"}
    assert form["berufssatz"].value() == "0.3750"
    assert form["price_attributes_confirmed"].value()
    html = response.content.decode()
    assert pending.email not in html and pending.phone not in html
    assert str(form.errors["hilfssatz"][0]) in html
    assert f'aria-describedby="approval-{pending.pk}-hilfssatz_error"' in html
    assert "autofocus" in str(form["hilfssatz"])
    assert "autofocus" not in str(form["berufssatz"])
    assert f'action="{url}"' in html
    assert (f'<section id="review-{pending.pk}"' in html) == full_page

    response = client.post(url, {**payload, "hilfssatz": "0.50"})
    assert response.status_code == 302
    assert response.url == reverse("camp-registrations", args=[pending.camp_id])
    assert Participant.objects.values().get(pk=first.pk) == before[0]
    pending.refresh_from_db()
    assert pending.status == Participant.Status.REGISTERED
    assert pending.is_child and pending.is_youth_group and not pending.is_companion
    assert (pending.hilfssatz, pending.berufssatz) == (Decimal("0.5"), Decimal("0.375"))


@pytest.mark.django_db
def test_validation_paths_still_deny_unprivileged_direct_posts(client, huebers_user):
    client.force_login(huebers_user)
    pending = ParticipantFactory(status=Participant.Status.PENDING_APPROVAL)
    camp = pending.camp
    expense = ExpenseFactory(participant=pending, status=Expense.Status.PENDING)
    template = DailyShiftTemplate.objects.create(camp=camp, name="Unverändert")
    models = (Camp, Participant, Expense, DailyShiftTemplate, Charge)
    before = [list(model.objects.values()) for model in models]
    for route, args in (
        ("camp-create", []),
        ("camp-edit", [camp.pk]),
        ("shift-template-create", [camp.pk]),
        ("shift-template-edit", [template.pk]),
        ("shared-expense-reject", [expense.pk]),
        ("participant-approve-registration", [camp.pk, pending.pk]),
        ("charge-create", [pending.pk]),
    ):
        response = client.post(reverse(route, args=args), {"name": "   ", "rejection_reason": "Grund", "quantity": "0"})
        assert response.status_code == 302
        assert "next=" in response.url
    assert [list(model.objects.values()) for model in models] == before


@pytest.mark.django_db
def test_shared_expense_approval_persists_selected_cost_center(client, editor_user, permission_dataset):
    expense = Expense.objects.create(
        camp=permission_dataset["camp"],
        participant=permission_dataset["participant"],
        category="Einkauf",
        description="Frühstück für alle",
        amount=Decimal("42.00"),
        status=Expense.Status.PENDING,
    )
    client.force_login(editor_user)

    approval_form = client.get(reverse("shared-expense-approve", args=[expense.pk]))

    assert approval_form.status_code == 200
    assert b'<fieldset class="checkbox-form-field">' in approval_form.content
    assert b"<legend>Umlage auf</legend>" in approval_form.content
    assert b'for="id_participant_ids"' not in approval_form.content

    response = client.post(
        reverse("shared-expense-approve", args=[expense.pk]),
        {
            "allocation_method": Expense.AllocationMethod.COST_CENTER,
            "cost_center": Expense.CostCenter.FOOD_BREAKFAST,
        },
    )

    assert response.status_code == 302
    assert response["Location"] == reverse("camp-expenses", args=[expense.camp_id])
    expense.refresh_from_db()
    assert expense.status == Expense.Status.APPROVED
    assert expense.allocation_method == Expense.AllocationMethod.COST_CENTER
    assert expense.cost_center == Expense.CostCenter.FOOD_BREAKFAST

    detail_response = client.get(reverse("camp-expenses", args=[expense.camp_id]))

    assert detail_response.status_code == 200
    assert "Frühstück für alle".encode() in detail_response.content


@pytest.mark.django_db
def test_camp_expenses_lists_approved_expenses_with_receipt_and_safe_placeholders(
    client, editor_user, permission_dataset
):
    camp = permission_dataset["camp"]
    participant = permission_dataset["participant"]
    editor_user.first_name = "Grace"
    editor_user.last_name = "Hopper"
    editor_user.save(update_fields=["first_name", "last_name"])
    username_approver = ActorFactory(username="reviewer")
    approved_at = timezone.datetime(2025, 7, 3, 12, 0, tzinfo=timezone.get_current_timezone())
    newer_expense = Expense.objects.create(
        camp=camp,
        participant=participant,
        category="Material",
        description="Neu genehmigt",
        amount=Decimal("42.50"),
        receipt=SimpleUploadedFile("neu.pdf", b"receipt", content_type="application/pdf"),
        paid_on=timezone.datetime(2025, 7, 2, tzinfo=timezone.get_current_timezone()).date(),
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.SELECTED,
        approved_at=approved_at,
        approved_by=editor_user,
    )
    Expense.objects.create(
        camp=camp,
        category="Sonstiges",
        description="Ohne optionale Daten",
        amount=Decimal("5.00"),
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.NONE,
        approved_at=approved_at - timezone.timedelta(days=1),
        approved_by=username_approver,
    )
    Expense.objects.create(
        camp=camp,
        category="Sonstiges",
        description="Ohne Genehmiger",
        amount=Decimal("4.00"),
        status=Expense.Status.APPROVED,
        allocation_method=Expense.AllocationMethod.NONE,
        approved_at=approved_at - timezone.timedelta(days=2),
    )
    Expense.objects.create(
        camp=camp,
        participant=participant,
        description="Noch ausstehend",
        category="Material",
        amount=Decimal("6.00"),
        status=Expense.Status.PENDING,
    )
    Expense.objects.create(
        camp=camp,
        participant=participant,
        description="Abgelehnt",
        category="Material",
        amount=Decimal("7.00"),
        status=Expense.Status.REJECTED,
    )
    other_camp = CampFactory(name="Anderes Lager")
    Expense.objects.create(
        camp=other_camp,
        description="Andere Camp-Ausgabe",
        category="Material",
        amount=Decimal("8.00"),
        status=Expense.Status.APPROVED,
    )
    client.force_login(editor_user)

    response = client.get(reverse("camp-expenses", args=[camp.pk]))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Genehmigte Gemeinschaftsausgaben" in content
    approved_section_start = content.index("Genehmigte Gemeinschaftsausgaben")
    approved_section = content[approved_section_start : content.index("</table>", approved_section_start)]
    assert "Neu genehmigt" in approved_section
    assert "Material" in approved_section
    assert "42,50" in approved_section
    assert "Ausgewählte Teilnehmer" in approved_section
    assert "02.07.2025" in approved_section
    assert "Grace Hopper" in approved_section
    assert editor_user.email not in approved_section
    assert "reviewer" in approved_section
    assert username_approver.email not in approved_section
    assert f'href="{reverse("expense-receipt", args=[newer_expense.pk])}"' in approved_section
    assert newer_expense.receipt.url not in approved_section
    assert "Ohne optionale Daten" in approved_section
    assert "Ohne Genehmiger" in approved_section
    assert "Keine Person angegeben" in approved_section
    assert "Kein Genehmiger angegeben" in approved_section
    assert "Kein Beleg vorhanden" in approved_section
    assert "Noch ausstehend" not in approved_section
    assert "Abgelehnt" not in approved_section
    assert "Andere Camp-Ausgabe" not in approved_section
    assert approved_section.index("Neu genehmigt") < approved_section.index("Ohne optionale Daten")

    newer_expense.receipt.delete(save=False)


@pytest.mark.django_db
def test_camp_expenses_hides_link_for_missing_approved_receipt_storage(client, editor_user, permission_dataset):
    expense = Expense.objects.create(
        camp=permission_dataset["camp"],
        category="Material",
        description="Fehlender genehmigter Beleg",
        amount=Decimal("12.00"),
        receipt=SimpleUploadedFile("missing-approved.pdf", b"receipt", content_type="application/pdf"),
        status=Expense.Status.APPROVED,
        approved_at=timezone.now(),
        approved_by=editor_user,
    )
    receipt_name = expense.receipt.name
    expense.receipt.delete(save=False)
    Expense.objects.filter(pk=expense.pk).update(receipt=receipt_name)
    client.force_login(editor_user)

    response = client.get(reverse("camp-expenses", args=[expense.camp_id]))

    assert response.status_code == 200
    content = response.content.decode()
    approved_section_start = content.index("Genehmigte Gemeinschaftsausgaben")
    approved_section = content[approved_section_start : content.index("</table>", approved_section_start)]
    assert "Fehlender genehmigter Beleg" in approved_section
    assert f'href="{reverse("expense-receipt", args=[expense.pk])}"' not in approved_section
    assert "Beleg nicht verfügbar" in approved_section


@pytest.mark.django_db
def test_camp_expenses_approved_expenses_do_not_add_per_row_queries(client, editor_user, permission_dataset):
    single_expense_camp = permission_dataset["camp"]
    many_expenses_camp = CampFactory(name="Mehrere Auslagen")
    many_participants = [ParticipantFactory(camp=many_expenses_camp) for _ in range(4)]
    single_approver = ActorFactory(username="single-approver")
    Expense.objects.create(
        camp=single_expense_camp,
        participant=permission_dataset["participant"],
        category="Material",
        description="Eine genehmigte Ausgabe",
        amount=Decimal("10.00"),
        status=Expense.Status.APPROVED,
        approved_at=timezone.now(),
        approved_by=single_approver,
    )
    for index, (participant, approver) in enumerate(
        zip(many_participants, [ActorFactory(username=f"approver-{index}") for index in range(4)], strict=True)
    ):
        Expense.objects.create(
            camp=many_expenses_camp,
            participant=participant,
            category="Material",
            description=f"Genehmigte Ausgabe {index}",
            amount=Decimal("10.00"),
            status=Expense.Status.APPROVED,
            approved_at=timezone.now() - timezone.timedelta(days=index),
            approved_by=approver,
        )
    client.force_login(editor_user)

    with CaptureQueriesContext(connection) as single_queries:
        single_response = client.get(reverse("camp-expenses", args=[single_expense_camp.pk]))
    with CaptureQueriesContext(connection) as many_queries:
        many_response = client.get(reverse("camp-expenses", args=[many_expenses_camp.pk]))

    assert single_response.status_code == 200
    assert many_response.status_code == 200
    assert len(many_queries) == len(single_queries)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter"),
    [
        ("camp-list", lambda data: []),
        ("camp-detail", lambda data: [data["camp"].pk]),
        ("camp-finance-details", lambda data: [data["camp"].pk]),
        ("camp-meal-overview", lambda data: [data["camp"].pk]),
        ("meal-cutoff-edit", lambda data: [data["camp"].pk]),
        ("participant-create", lambda data: [data["camp"].pk]),
        ("participant-detail", lambda data: [data["participant"].pk]),
        ("charge-create", lambda data: [data["participant"].pk]),
        ("payment-create", lambda data: [data["participant"].pk]),
        ("expense-create", lambda data: [data["camp"].pk]),
        ("participant-import", lambda data: [data["camp"].pk]),
        ("export-settlements-csv", lambda data: [data["camp"].pk]),
        ("export-drinks-csv", lambda data: [data["camp"].pk]),
        ("export-workbook", lambda data: [data["camp"].pk]),
        ("export-participant-pdf", lambda data: [data["participant"].pk]),
    ],
)
def test_editor_views_reject_anonymous(client, permission_dataset, route_name, arg_getter):
    response = client.get(reverse(route_name, args=arg_getter(permission_dataset)))

    _login_redirect(response)


@pytest.mark.django_db
@pytest.mark.parametrize("user_fixture_name", ["editor_user", "admin_user"])
@pytest.mark.parametrize(
    ("route_name", "arg_getter"),
    [
        ("camp-list", lambda data: []),
        ("camp-detail", lambda data: [data["camp"].pk]),
        ("camp-finance-details", lambda data: [data["camp"].pk]),
        ("camp-meal-overview", lambda data: [data["camp"].pk]),
        ("meal-cutoff-edit", lambda data: [data["camp"].pk]),
        ("participant-create", lambda data: [data["camp"].pk]),
        ("participant-detail", lambda data: [data["participant"].pk]),
        ("charge-create", lambda data: [data["participant"].pk]),
        ("payment-create", lambda data: [data["participant"].pk]),
        ("expense-create", lambda data: [data["camp"].pk]),
        ("participant-import", lambda data: [data["camp"].pk]),
        ("export-settlements-csv", lambda data: [data["camp"].pk]),
        ("export-drinks-csv", lambda data: [data["camp"].pk]),
        ("export-workbook", lambda data: [data["camp"].pk]),
        ("export-participant-pdf", lambda data: [data["participant"].pk]),
    ],
)
def test_editor_views_allow_editor_and_admin(
    client,
    request,
    permission_dataset,
    user_fixture_name,
    route_name,
    arg_getter,
):
    client.force_login(request.getfixturevalue(user_fixture_name))

    response = client.get(reverse(route_name, args=arg_getter(permission_dataset)))

    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter"),
    [
        ("camp-list", lambda data: []),
        ("camp-meal-overview", lambda data: [data["camp"].pk]),
        ("meal-cutoff-edit", lambda data: [data["camp"].pk]),
        ("information-email-compose", lambda data: [data["camp"].pk]),
    ],
)
def test_huebers_can_access_meal_management_views(client, huebers_user, permission_dataset, route_name, arg_getter):
    client.force_login(huebers_user)

    response = client.get(reverse(route_name, args=arg_getter(permission_dataset)))

    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter"),
    [
        ("camp-detail", lambda data: [data["camp"].pk]),
        ("camp-finance-details", lambda data: [data["camp"].pk]),
        ("participant-create", lambda data: [data["camp"].pk]),
        ("participant-detail", lambda data: [data["participant"].pk]),
        ("price-rules-manage", lambda data: [data["camp"].pk]),
        ("expense-create", lambda data: [data["camp"].pk]),
        ("export-workbook", lambda data: [data["camp"].pk]),
    ],
)
def test_huebers_cannot_access_billing_management_views(
    client, huebers_user, permission_dataset, route_name, arg_getter
):
    client.force_login(huebers_user)

    response = client.get(reverse(route_name, args=arg_getter(permission_dataset)))

    _login_redirect(response)


@pytest.mark.django_db
def test_huebers_can_update_meal_settings(client, huebers_user, permission_dataset):
    camp = permission_dataset["camp"]
    client.force_login(huebers_user)

    response = client.post(
        reverse("meal-cutoff-edit", args=[camp.pk]),
        {
            "meal_booking_cutoff_time": "18:00",
            "meal_order_reminders_enabled": "on",
        },
    )

    camp.refresh_from_db()
    assert response.status_code == 302
    assert response["Location"] == reverse("camp-meal-overview", args=[camp.pk])
    assert camp.meal_booking_cutoff_time == time(18, 0)
    assert camp.meal_participant_reminders_enabled is False
    assert camp.meal_order_reminders_enabled is True


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter", "payload", "count_model"),
    [
        (
            "participant-create",
            lambda data: [data["camp"].pk],
            {
                "first_name": "Grace",
                "last_name": "Hopper",
                "status": Participant.Status.REGISTERED,
                "hilfssatz": "1.0000",
                "berufssatz": "1.0000",
                "booked_nights": "0",
                "actual_nights": "0",
            },
            Participant,
        ),
        (
            "charge-create",
            lambda data: [data["participant"].pk],
            {
                "kind": Charge.Kind.OTHER,
                "description": "Sonstiges",
                "quantity": "1.00",
                "unit_price": "5.00",
                "foerdersatz": "50",
            },
            Charge,
        ),
        (
            "payment-create",
            lambda data: [data["participant"].pk],
            {"amount": "5.00", "paid_on": "2026-07-01"},
            Payment,
        ),
        (
            "expense-create",
            lambda data: [data["camp"].pk],
            {
                "participant": lambda data: str(data["participant"].pk),
                "category": "Einkauf",
                "description": "Brötchen",
                "amount": "8.00",
                "reimbursable": "on",
            },
            Expense,
        ),
    ],
)
@pytest.mark.parametrize("user_fixture_name", ["editor_user", "admin_user"])
def test_editor_post_views_allow_editor_and_admin(
    client,
    request,
    permission_dataset,
    route_name,
    arg_getter,
    payload,
    count_model,
    user_fixture_name,
):
    resolved_payload = {key: value(permission_dataset) if callable(value) else value for key, value in payload.items()}
    before_count = count_model.objects.count()
    client.force_login(request.getfixturevalue(user_fixture_name))
    url = reverse(route_name, args=arg_getter(permission_dataset))
    if route_name in {"charge-create", "payment-create"}:
        resolved_payload["entry_token"] = client.get(url).context["form"]["entry_token"].value()
    response = client.post(url, resolved_payload)

    assert response.status_code == 302
    assert count_model.objects.count() == before_count + 1


@pytest.mark.django_db
def test_expense_create_storage_failure_is_a_form_error(client, editor_user, permission_dataset, monkeypatch):
    client.force_login(editor_user)

    def fail_storage_save(*args, **kwargs):
        raise OSError("media storage unavailable")

    monkeypatch.setattr("django.core.files.storage.FileSystemStorage.save", fail_storage_save)
    pdf_buffer = BytesIO()
    PdfWriter().write(pdf_buffer)
    response = client.post(
        reverse("expense-create", args=[permission_dataset["camp"].pk]),
        {
            "participant": permission_dataset["participant"].pk,
            "category": "Verbrauchsmaterial",
            "description": "Nicht gespeicherter Beleg",
            "amount": "12.50",
            "receipt": SimpleUploadedFile(
                "rechnung.pdf",
                pdf_buffer.getvalue(),
                content_type="application/pdf",
            ),
            "reimbursable": "on",
        },
    )

    assert response.status_code == 200
    assert "Rechnungsbeleg konnte nicht gespeichert werden" in response.content.decode()
    assert not Expense.objects.filter(description="Nicht gespeicherter Beleg").exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "arg_getter", "payload", "count_model"),
    [
        (
            "camp-create",
            lambda data: [],
            {"name": "Adminlager", "year": "2027", "shift_ratio_per_night": "0.0"},
            Camp,
        ),
        (
            "price-rule-create",
            lambda data: [data["camp"].pk],
            {
                "kind": PriceRule.Kind.DRINK,
                "name": "Fanta",
                "unit_price": "2.50",
                "foerdersatz": "100",
                "applies_to_children": "on",
                "applies_to_adults": "on",
                "applies_to_companions": "on",
            },
            PriceRule,
        ),
    ],
)
def test_admin_post_views_reject_editor_and_allow_admin(
    client,
    editor_user,
    admin_user,
    permission_dataset,
    route_name,
    arg_getter,
    payload,
    count_model,
):
    url = reverse(route_name, args=arg_getter(permission_dataset))
    before_count = count_model.objects.count()
    client.force_login(editor_user)

    _login_redirect(client.post(url, payload))
    assert count_model.objects.count() == before_count

    client.force_login(admin_user)
    response = client.post(url, payload)

    assert response.status_code == 302
    assert count_model.objects.count() == before_count + 1


@pytest.mark.django_db
def test_admin_pin_post_views_reject_editor_and_allow_admin(client, editor_user, admin_user, permission_dataset):
    participant = permission_dataset["participant"]

    client.force_login(editor_user)
    _login_redirect(client.post(reverse("pin-set", args=[participant.pk]), {"pin": "246813"}))
    _login_redirect(client.post(reverse("pin-reset", args=[participant.pk])))
    participant.pin.refresh_from_db()
    assert participant.pin.check_pin("246813") is False
    assert participant.pin.must_set_pin is True

    client.force_login(admin_user)
    set_response = client.post(reverse("pin-set", args=[participant.pk]), {"pin": "246813"})
    reset_response = client.post(reverse("pin-reset", args=[participant.pk]))
    participant.pin.refresh_from_db()

    assert set_response.status_code == 302
    assert reset_response.status_code == 302
    assert participant.pin.must_set_pin is True


@pytest.mark.django_db
def test_admin_charge_delete_rejects_editor_and_allows_admin(client, editor_user, admin_user, permission_dataset):
    charge = permission_dataset["charge"]
    url = reverse("charge-delete", args=[charge.pk])

    client.force_login(editor_user)
    _login_redirect(client.post(url))
    assert Charge.objects.filter(pk=charge.pk).exists() is True

    client.force_login(admin_user)
    response = client.post(url)
    charge.refresh_from_db()

    assert response.status_code == 302
    assert Charge.objects.filter(pk=charge.pk).exists() is True
    assert charge.deleted_at is not None


@pytest.mark.django_db
def test_admin_booking_restore_rejects_editor_and_allows_admin(client, editor_user, admin_user, permission_dataset):
    participant = permission_dataset["participant"]
    charge = permission_dataset["charge"]
    charge.deleted_at = timezone.now()
    charge.save(update_fields=["deleted_at"])
    deleted_log = BookingAuditLog.objects.create(
        participant=participant,
        charge=charge,
        action=BookingAuditLog.Action.DELETED,
        before={
            "kind": Charge.Kind.OTHER,
            "description": "Wiederherstellbar",
            "quantity": "1.00",
            "unit_price": "2.00",
            "foerdersatz": "0.5000",
            "occurred_on": None,
        },
        after={},
    )
    url = reverse("booking-audit-restore", args=[deleted_log.pk])

    client.force_login(editor_user)
    _login_redirect(client.post(url))
    charge.refresh_from_db()
    deleted_log.refresh_from_db()
    assert deleted_log.charge == charge
    assert charge.deleted_at is not None

    client.force_login(admin_user)
    response = client.post(url)
    charge.refresh_from_db()
    deleted_log.refresh_from_db()

    assert response.status_code == 302
    assert deleted_log.charge == charge
    assert charge.deleted_at is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("user_fixture_name", "expects_pii"),
    [
        ("admin_user", True),
        ("admin_group_user", True),
        ("editor_user", False),
    ],
)
@pytest.mark.parametrize("query", ["", "?filename=camptower"])
def test_export_workbook_isolates_contact_pii_by_role(client, request, user_fixture_name, expects_pii, query):
    camp = CampFactory(year=2026)
    participant = ParticipantFactory(
        camp=camp,
        first_name="Ada",
        last_name="Lovelace",
        email="ada-private@example.test",
        phone="+49 170 5550199",
        actual_nights=4,
    )
    client.force_login(request.getfixturevalue(user_fixture_name))

    response = client.get(reverse("export-workbook", args=[camp.pk]) + query)

    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), data_only=True)
    participants_sheet = workbook["Teilnehmer"]
    headers = [cell.value for cell in participants_sheet[1]]

    if expects_pii:
        assert headers == ["Nachname", "Vorname", "E-Mail", "Telefon", "Status", "Hilfssatz", "Berufssatz", "Nächte"]
        assert participants_sheet["C2"].value == participant.email
        assert participants_sheet["D2"].value == f"'{participant.phone}"
    else:
        assert headers == ["Nachname", "Vorname", "Status", "Hilfssatz", "Berufssatz", "Nächte"]
        assert "E-Mail" not in headers
        assert "Telefon" not in headers
        all_cells = "\n".join(
            str(value)
            for sheet in workbook.worksheets
            for row in sheet.iter_rows(values_only=True)
            for value in row
            if value is not None
        )
        assert participant.email not in all_cells
        assert participant.phone not in all_cells
        assert "170 5550199" not in all_cells


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("user_fixture_name", "expects_pii"),
    [
        ("admin_user", True),
        ("admin_group_user", True),
        ("editor_user", False),
    ],
)
def test_camp_detail_pending_registrations_isolate_contact_pii_by_role(client, request, user_fixture_name, expects_pii):
    camp = CampFactory(year=2026)
    pending = ParticipantFactory(
        camp=camp,
        first_name="Klara",
        last_name="Antrag",
        email="pending-applicant@example.test",
        phone="+49 171 5550123",
        status=Participant.Status.PENDING_APPROVAL,
    )
    client.force_login(request.getfixturevalue(user_fixture_name))

    response = client.get(reverse("camp-registrations", args=[camp.pk]))

    assert response.status_code == 200
    content = response.content.decode()
    pending_start = content.index('id="pending-registrations"')
    pending_section = content[pending_start : content.index("</section>", pending_start)]
    assert pending.full_name in pending_section

    if expects_pii:
        assert "E-Mail" in pending_section
        assert "Telefon" in pending_section
        assert pending.email in pending_section
        assert pending.phone in pending_section
    else:
        assert "E-Mail" not in pending_section
        assert "Telefon" not in pending_section
        assert pending.email not in content
        assert pending.phone not in content


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("user_fixture_name", "expects_pii"),
    [
        ("admin_user", True),
        ("admin_group_user", True),
        ("editor_user", False),
        ("huebers_user", False),
    ],
)
def test_information_email_compose_preserves_access_and_isolates_raw_emails(
    client, request, user_fixture_name, expects_pii
):
    camp = CampFactory(year=2026)
    with_email = ParticipantFactory(
        camp=camp,
        first_name="Ada",
        last_name="Lovelace",
        email="ada-secret@example.test",
    )
    without_email = ParticipantFactory(
        camp=camp,
        first_name="Ohne",
        last_name="Adresse",
        email="",
    )
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    url = reverse("information-email-compose", args=[camp.pk])
    client.force_login(request.getfixturevalue(user_fixture_name))

    get_response = client.get(url)

    assert get_response.status_code == 200
    get_content = get_response.content.decode()
    choice_labels = dict(get_response.context["form"].fields["participants"].choices)
    assert choice_labels[str(without_email.pk)] == f"{without_email.full_name} (Keine E-Mail)"

    if expects_pii:
        assert choice_labels[str(with_email.pk)] == f"{with_email.full_name} · {with_email.email}"
        assert with_email.email in get_content
    else:
        assert choice_labels[str(with_email.pk)] == f"{with_email.full_name} (E-Mail hinterlegt)"
        assert with_email.email not in get_content

    preview_response = client.post(
        url,
        {
            "action": "preview",
            "subject": "Treffpunkt",
            "body": "Wir treffen uns um 18 Uhr.",
            "channels": "email",
            "participants": [str(with_email.pk)],
        },
    )

    assert preview_response.status_code == 200
    preview_content = preview_response.content.decode()
    assert "Versandvorschau" in preview_content
    assert with_email.full_name in preview_content
    assert EmailBatch.objects.count() == 0

    if expects_pii:
        assert "<th>Adresse</th>" in preview_content
        assert with_email.email in preview_content
    else:
        assert "<th>Adresse</th>" not in preview_content
        assert "<th>Empfängerstatus</th>" in preview_content
        assert "E-Mail-Adresse geschützt" in preview_content
        assert with_email.email not in preview_content
