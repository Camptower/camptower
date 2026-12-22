import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone

from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import ChargeFactory, ParticipantFactory, UserFactory


@pytest.mark.django_db
def test_editor_can_edit_participant(client):
    editor = UserFactory()
    editor.groups.add(Group.objects.create(name=EDITOR_GROUP))
    participant = ParticipantFactory(first_name="Alt")
    client.force_login(editor)

    response = client.post(
        reverse("participant-edit", args=[participant.pk]),
        {
            "first_name": "Neu",
            "last_name": participant.last_name,
            "status": participant.status,
            "hilfssatz": participant.hilfssatz,
            "berufssatz": participant.berufssatz,
            "booked_nights": participant.booked_nights,
            "actual_nights": participant.actual_nights,
        },
    )

    participant.refresh_from_db()
    assert response.status_code == 302
    assert participant.first_name == "Neu"


@pytest.mark.django_db
def test_admin_archives_and_restores_participant_without_deleting_financial_data(client):
    admin = UserFactory()
    admin.groups.add(Group.objects.create(name=ADMIN_GROUP))
    participant = ParticipantFactory()
    charge = ChargeFactory(participant=participant)
    client.force_login(admin)

    archive_response = client.post(reverse("participant-archive", args=[participant.pk]))

    participant.refresh_from_db()
    assert archive_response.status_code == 302
    expected_archive_url = f"{reverse('camp-detail', args=[participant.camp_id])}?bereich=teilnehmende&status=archiv"
    assert archive_response.url == expected_archive_url
    assert participant.archived_at is not None
    assert participant.archived_by == admin
    assert participant.charges.get() == charge

    restore_response = client.post(reverse("participant-restore", args=[participant.pk]))

    participant.refresh_from_db()
    assert restore_response.status_code == 302
    assert participant.archived_at is None
    assert participant.archived_by is None

    client.post(reverse("participant-archive", args=[participant.pk]))


@pytest.mark.django_db
def test_editor_cannot_archive_participant(client):
    editor = UserFactory()
    editor.groups.add(Group.objects.create(name=EDITOR_GROUP))
    participant = ParticipantFactory()
    client.force_login(editor)

    response = client.post(reverse("participant-archive", args=[participant.pk]))

    participant.refresh_from_db()
    assert response.status_code == 302
    assert participant.archived_at is None


@pytest.mark.django_db
def test_archived_participant_is_removed_from_live_camp_settlement(client):
    admin = UserFactory()
    admin.groups.add(Group.objects.create(name=ADMIN_GROUP))
    participant = ParticipantFactory(archived_at=timezone.now())
    client.force_login(admin)

    archive_url = f"{reverse('camp-detail', args=[participant.camp_id])}?bereich=teilnehmende&status=archiv"
    response = client.get(archive_url)

    assert response.status_code == 200
    assert response.request["PATH_INFO"] == reverse("camp-detail", args=[participant.camp_id])
    assert response.context["current_filter"] == "archiv"
    assert f"{reverse('participant-detail', args=[participant.pk])}" in response.content.decode()
    assert list(response.context["archived_participants"]) == [participant]
    settlements = client.get(reverse("camp-participant-settlements", args=[participant.camp_id]))
    assert settlements.status_code == 200
    assert list(settlements.context["settlements"]) == []


@pytest.mark.django_db
def test_camp_detail_groups_participant_settlements_and_avoids_duplicate_shift_action(client):
    admin = UserFactory()
    admin.groups.add(Group.objects.create(name=ADMIN_GROUP))
    participant = ParticipantFactory()
    client.force_login(admin)

    response = client.get(reverse("camp-detail", args=[participant.camp_id]))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    heading_actions = content.split('<dl class="metrics"', maxsplit=1)[0]
    assert "Dienste verwalten" not in heading_actions
    assert reverse("camp-finance-details", args=[participant.camp_id]) in content
    assert reverse("shift-report", args=[participant.camp_id]) in content
    assert 'data-camp-nav-group="shifts"' in content
    settlements = client.get(reverse("camp-participant-settlements", args=[participant.camp_id]))
    assert settlements.status_code == 200
    assert 'id="participant-settlements"' not in content
    assert (
        '<section id="participant-settlements" class="panel stack participant-settlements finance-table-section">'
        in settlements.content.decode()
    )
    assert "Teilnehmerabrechnungen" in content
