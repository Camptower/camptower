from unittest.mock import Mock

import pytest
from django.urls import reverse

from billing import views
from billing.models import BookingAuditLog, PaymentAuditLog
from billing.permissions import EDITOR_GROUP
from tests.factories import (
    ChargeFactory,
    GroupFactory,
    ParticipantFactory,
    PaymentFactory,
    SuperUserFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("admin", "section", "expected"),
    [
        (True, "bookings", "bookings"),
        (True, "profile", "profile"),
        (True, "attendance", "attendance"),
        (False, "family", "family"),
        (False, "profile", None),
        (False, "attendance", None),
        (False, "not-a-section", None),
        (False, "overview", None),
        (False, "", None),
        (False, None, None),
        (True, None, None),
    ],
)
def test_return_url_uses_only_server_defined_sections(rf, monkeypatch, admin, section, expected):
    class RequestedSection(str):
        """Mark a request value that compares equal to an allowed section."""

    request = rf.get("/")
    request.user = SuperUserFactory() if admin else UserFactory()
    if not admin:
        request.user.groups.add(GroupFactory(name=EDITOR_GROUP))
    if section is not None:
        request.GET = {"section": RequestedSection(section)}
    build_url = Mock(wraps=reverse)
    monkeypatch.setattr(views, "reverse", build_url)

    result = views._participant_return_url(request, 42)

    detail = reverse("participant-detail", args=[42])
    if expected is None:
        build_url.assert_called_once_with("participant-detail", kwargs={"participant_id": 42})
        assert result == detail
    else:
        build_url.assert_called_once_with(
            "participant-detail", kwargs={"participant_id": 42}, query={"section": expected}
        )
        assert type(build_url.call_args.kwargs["query"]["section"]) is str
        assert result == f"{detail}?section={expected}"


@pytest.mark.parametrize(
    ("route", "data", "section"),
    [
        ("charge-batch-delete", {"selected_charges": ["999999"]}, "bookings"),
        ("booking-audit-batch-restore", {"selected_audit_logs": []}, "payments"),
    ],
)
def test_unavailable_batch_selection_returns_to_original_section(client, route, data, section):
    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())
    response = client.post(reverse(route, args=[participant.pk]), data, query_params={"section": section})
    assert response.status_code == 302
    assert response["Location"] == f"{reverse('participant-detail', args=[participant.pk])}?section={section}"


@pytest.mark.parametrize(
    ("factory", "audit", "delete", "restore", "section"),
    [
        (ChargeFactory, BookingAuditLog, "charge-delete", "booking-audit-restore", "audit"),
        (PaymentFactory, PaymentAuditLog, "payment-delete", "payment-audit-restore", "payments"),
    ],
)
def test_delete_restore_and_repeated_restore_keep_person_and_section(client, factory, audit, delete, restore, section):
    item = factory()
    client.force_login(SuperUserFactory())
    target = f"{reverse('participant-detail', args=[item.participant_id])}?section={section}"
    response = client.post(reverse(delete, args=[item.pk]), query_params={"section": section})
    assert response.status_code == 302
    assert response["Location"] == target
    deletion = audit.objects.get(participant_id=item.participant_id, action=audit.Action.DELETED)
    for _ in range(2):
        response = client.post(reverse(restore, args=[deletion.pk]), query_params={"section": section})
        assert response.status_code == 302
        assert response["Location"] == target
        item.refresh_from_db()
        assert item.deleted_at is None
    assert audit.objects.filter(participant_id=item.participant_id, action=audit.Action.RESTORED).count() == 1
