from datetime import date

import pytest
from django.urls import reverse

from billing.models import AttendanceDay, ParticipantFamilyMember
from billing.permissions import EDITOR_GROUP
from tests.factories import (
    CampFactory,
    GroupFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    SuperUserFactory,
    UserFactory,
)


@pytest.mark.django_db
def test_admin_attendance_section_exposes_per_person_counts_and_preserves_calendar(client):
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 4))
    participant = ParticipantFactory(camp=camp, arrival_date=date(2026, 7, 1), departure_date=date(2026, 7, 4))
    child = ParticipantFamilyMemberFactory(
        guardian=participant,
        role=ParticipantFamilyMember.Role.CHILD,
        arrival_date=date(2026, 7, 2),
        departure_date=date(2026, 7, 4),
    )
    companion = ParticipantFamilyMemberFactory(
        guardian=participant,
        role=ParticipantFamilyMember.Role.COMPANION,
        arrival_date=date(2026, 7, 1),
        departure_date=date(2026, 7, 3),
    )
    AttendanceDay.objects.create(participant=participant, date=date(2026, 7, 1), is_present=True, comment="Ankunft")
    AttendanceDay.objects.create(participant=participant, date=date(2026, 7, 2), is_present=False)
    AttendanceDay.objects.create(participant=participant, family_member=child, date=date(2026, 7, 2), is_present=True)
    AttendanceDay.objects.create(participant=participant, family_member=child, date=date(2026, 7, 3), is_present=False)
    AttendanceDay.objects.create(
        participant=participant, family_member=companion, date=date(2026, 7, 1), is_present=True
    )
    participant.attendance_tracking_enabled = True
    participant.save(update_fields=["attendance_tracking_enabled"])
    child.attendance_tracking_enabled = True
    child.save(update_fields=["attendance_tracking_enabled"])
    companion.attendance_tracking_enabled = True
    companion.save(update_fields=["attendance_tracking_enabled"])

    client.force_login(SuperUserFactory())
    response = client.get(
        reverse("participant-detail", args=[participant.pk]),
        {"section": "attendance"},
    )

    assert response.status_code == 200
    people = {person["name"]: person for person in response.context["attendance_people"]}
    assert people[participant.full_name]["present_count"] == 1
    assert people[participant.full_name]["absent_count"] == 2
    assert people[child.full_name]["present_count"] == 1
    assert people[child.full_name]["absent_count"] == 1
    assert people[companion.full_name]["present_count"] == 1
    assert people[companion.full_name]["absent_count"] == 1
    assert people[participant.full_name]["calendar"][0]["disabled"] is True
    assert len(people[participant.full_name]["calendar"]) == 11
    assert people[participant.full_name]["calendar"][4]["comment"] == "Ankunft"
    assert people[child.full_name]["calendar"][4]["comment"] is None
    content = response.content.decode()
    assert content.count("Ankunft") == 1
    assert content.count("Keine Kommentare vorhanden.") == 2
    assert content.count('class="attendance-night"') == 33


@pytest.mark.django_db
def test_attendance_summary_is_empty_for_invalid_camp_window_and_editor_is_denied(client):
    camp = CampFactory(starts_on=date(2026, 7, 4), ends_on=date(2026, 7, 1))
    participant = ParticipantFactory(camp=camp)
    client.force_login(SuperUserFactory())

    response = client.get(
        reverse("participant-detail", args=[participant.pk]),
        {"section": "attendance"},
    )

    assert response.status_code == 200
    assert "Lagerzeitraum fehlt oder ist ungültig" in response.content.decode()
    assert response.context["attendance_people"] == [
        {
            "name": participant.full_name,
            "calendar": [],
            "comments": [],
            "present_count": 0,
            "absent_count": 0,
        }
    ]

    editor = UserFactory(username="attendance-summary-editor")
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    denied = client.get(reverse("participant-detail", args=[participant.pk]), {"section": "attendance"})
    assert denied.status_code == 404
