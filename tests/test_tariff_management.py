"""Admin tariff workflow through the camp finance page."""

from decimal import Decimal

import pytest
from django.urls import reverse

from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from billing.services import create_settlement_run
from tests.factories import CampFactory, GroupFactory, ParticipantFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(client):
    user = UserFactory()
    user.groups.add(GroupFactory(name=ADMIN_GROUP))
    client.force_login(user)
    return user


def test_manage_assign_and_preserve_tariff_in_run(client, admin):
    person = ParticipantFactory(is_youth_group=True)
    camp = person.camp
    manage = reverse("camp-tariff-groups", args=[camp.pk])
    finance = reverse("camp-finance-details", args=[camp.pk])
    assert "Eigene Tarifgruppen" in client.get(finance).content.decode()
    assert client.get(manage).status_code == 405
    response = client.post(manage, {"action": "create", "name": "Sommerkurs", "subsidy_rate": "75.25"})
    assert response.url == finance + "#tariff-groups"
    group = camp.custom_tariff_groups.get()
    assert group.subsidy_rate == Decimal("0.7525")
    assignment = {
        "action": "assign",
        "expected_mode": "personal",
        "participant_id": person.pk,
        "tariff_group_id": group.pk,
    }
    assert client.post(manage, assignment).status_code == 302
    person.refresh_from_db()
    assert person.tariff_group == group
    detail = reverse("participant-detail", args=[person.pk])
    assert "Sommerkurs" not in client.get(detail).content.decode()
    assert client.post(manage, {"action": "mode", "mode": "group", "expected_mode": "personal"}).status_code == 302
    assert "Sommerkurs" in client.get(detail).content.decode()
    run = create_settlement_run(camp, admin)
    assignment["expected_mode"] = "group"
    assert client.post(manage, {"action": "deactivate", "tariff_group_id": group.pk}).status_code == 302
    person.refresh_from_db()
    assert person.tariff_group == group
    assert (
        client.post(manage, {"action": "assign", "expected_mode": "personal", "participant_id": person.pk}).status_code
        == 400
    )
    person.refresh_from_db()
    assert person.tariff_group == group
    assert client.post(manage, {**assignment, "tariff_group_id": "personal"}).status_code == 302
    person.refresh_from_db()
    assert person.tariff_group is None
    assert client.post(manage, assignment).status_code == 200
    person.refresh_from_db()
    assert person.tariff_group is None
    assert "Sommerkurs" in client.get(reverse("settlement-run-detail", args=[run.pk])).content.decode()
    assert client.post(manage, {"action": "activate", "tariff_group_id": group.pk}).status_code == 302
    group.refresh_from_db()
    assert group.is_active


@pytest.mark.parametrize("rate", ["", "-1", "100.01", "0.001", "NaN"])
def test_invalid_group_factor(client, admin, rate):
    camp = CampFactory()
    response = client.post(
        reverse("camp-tariff-groups", args=[camp.pk]), {"action": "create", "name": "Ferien", "subsidy_rate": rate}
    )
    assert response.status_code == 200
    assert response.context["tariff_form"].errors["subsidy_rate"]
    assert not camp.custom_tariff_groups.exists()


def test_editor_cannot_manage_or_apply_tariffs(client, admin):
    person = ParticipantFactory(is_youth_group=True)
    url = reverse("camp-tariff-groups", args=[person.camp_id])
    client.post(url, {"action": "create", "name": "Kurs", "subsidy_rate": "0"})
    group = person.camp.custom_tariff_groups.get()
    editor = UserFactory()
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    page = client.get(reverse("camp-finance-details", args=[person.camp_id]))
    assert page.status_code == 200
    assert "Eigene Tarifgruppen" not in page.content.decode()
    for action in ("create", "assign", "deactivate"):
        response = client.post(
            url,
            {
                "action": action,
                "name": "Neu",
                "subsidy_rate": "30",
                "participant_id": person.pk,
                "tariff_group_id": group.pk,
            },
        )
        assert response.status_code == 302
    group.refresh_from_db()
    person.refresh_from_db()
    assert group.is_active and person.tariff_group_id is None
    assert person.camp.custom_tariff_groups.count() == 1


def test_assignment_requires_explicit_choice_and_confirmation(client, admin):
    person = ParticipantFactory(is_youth_group=True)
    manage = reverse("camp-tariff-groups", args=[person.camp_id])
    client.post(manage, {"action": "create", "name": "Kurs", "subsidy_rate": "60"})
    page = client.get(reverse("camp-finance-details", args=[person.camp_id])).content.decode()
    assert 'id="tariff-selection" name="tariff_group_id" required' in page
    assert 'data-confirm="Tarifzuordnung' in page
    assert (
        client.post(
            manage,
            {"action": "assign", "expected_mode": "personal", "participant_id": person.pk, "tariff_group_id": ""},
        ).status_code
        == 400
    )


def test_stale_profile_save_preserves_concurrent_group_assignment(client, admin):
    from billing.forms import ParticipantProfileForm

    person = ParticipantFactory(is_youth_group=True)
    profile = ParticipantProfileForm({"postal_code": "12345"}, instance=person)
    assert profile.is_valid(), profile.errors
    manage = reverse("camp-tariff-groups", args=[person.camp_id])
    client.post(manage, {"action": "create", "name": "Kurs", "subsidy_rate": "60"})
    group = person.camp.custom_tariff_groups.get()
    client.post(
        manage,
        {"action": "assign", "expected_mode": "personal", "participant_id": person.pk, "tariff_group_id": group.pk},
    )
    profile.save()
    person.refresh_from_db()
    assert person.postal_code == "12345"
    assert person.tariff_group == group
    assert person.tariff_group_changed_by == admin


def test_leadership_selects_mode_for_one_camp(client, admin):
    from tests.factories import ChargeFactory

    assert not admin.is_superuser and not admin.is_staff
    person = ParticipantFactory(is_youth_group=True, hilfssatz=Decimal(".5"), berufssatz=Decimal(".8"))
    ChargeFactory(participant=person, unit_price=Decimal("100"), foerdersatz=Decimal(".4"))
    camp = person.camp
    other = CampFactory(year=2028)
    manage = reverse("camp-tariff-groups", args=[camp.pk])
    finance = reverse("camp-finance-details", args=[camp.pk])
    client.post(manage, {"action": "create", "name": "Ferienkurs", "subsidy_rate": "75"})
    group = camp.custom_tariff_groups.get()
    client.post(
        manage,
        {"action": "assign", "expected_mode": "personal", "participant_id": person.pk, "tariff_group_id": group.pk},
    )
    page = client.get(finance)
    assert "Förderberechnung im Lager" in page.content.decode()
    assert "Zuordnung entfernen" in page.content.decode()
    assert page.context["totals"]["subsidy"] == Decimal("16")
    run = create_settlement_run(camp, admin)
    post = {"action": "mode", "mode": "group", "expected_mode": "personal", "camp_id": other.pk}
    assert client.post(manage, {**post, "mode": "multiply"}).status_code == 400
    assert client.post(manage, post).url == finance + "#tariff-groups"
    other.refresh_from_db()
    assert other.tariff_mode == "personal"
    assert client.get(finance).context["totals"]["subsidy"] == Decimal("30")
    assert run.settlements.get().total_subsidy == Decimal("16")
    assert client.post(manage, {**post, "mode": "personal"}).status_code == 409
    assert client.get(finance).context["totals"]["subsidy"] == Decimal("30")
    assert client.post(manage, {"action": "mode", "mode": "personal", "expected_mode": "group"}).status_code == 302
    assert client.get(finance).context["totals"]["subsidy"] == Decimal("16")
    person.refresh_from_db()
    assert person.tariff_group == group


@pytest.mark.parametrize("role", [EDITOR_GROUP, "Huebers", "staff", "anonymous"])
def test_mode_is_restricted_to_application_admins(client, role):
    camp = CampFactory()
    if role != "anonymous":
        user = UserFactory(is_staff=role == "staff")
        if role != "staff":
            user.groups.add(GroupFactory(name=role))
        client.force_login(user)
    response = client.post(
        reverse("camp-tariff-groups", args=[camp.pk]), {"action": "mode", "mode": "group", "expected_mode": "personal"}
    )
    assert response.status_code == 302
    camp.refresh_from_db()
    assert camp.tariff_mode == "personal"


def test_stale_assignment_cannot_change_current_billing(client, admin):
    person = ParticipantFactory(is_youth_group=True)
    manage = reverse("camp-tariff-groups", args=[person.camp_id])
    client.post(manage, {"action": "create", "name": "Kurs", "subsidy_rate": "75"})
    group = person.camp.custom_tariff_groups.get()
    payload = {"action": "assign", "participant_id": person.pk, "tariff_group_id": group.pk}
    client.post(manage, {"action": "mode", "expected_mode": "personal", "mode": "group"})
    assert client.post(manage, {**payload, "expected_mode": "personal"}).status_code == 409
    assert client.post(manage, payload).status_code == 400
    person.refresh_from_db()
    assert person.tariff_group_id is None
