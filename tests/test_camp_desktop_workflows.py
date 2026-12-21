from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from billing.models import Expense, Participant, Shift, ShiftAssignment
from tests.factories import CampFactory, ExpenseFactory, GroupFactory, ParticipantFactory, SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db


def test_camp_summary_counts_and_separate_inbox(client):
    client.force_login(SuperUserFactory())
    camp = CampFactory()
    other = CampFactory(name="Zweites Lager", is_active=False)
    who = ParticipantFactory(camp=camp)
    pending = ParticipantFactory(camp=camp, status=Participant.Status.PENDING_APPROVAL)
    foreign = ParticipantFactory(camp=other, status=Participant.Status.PENDING_APPROVAL)
    for c in (camp, other):
        ExpenseFactory(participant=who if c == camp else foreign, status=Expense.Status.PENDING)
    day = timezone.localdate()
    shift = Shift.objects.create(camp=camp, name="Küche", date=day + timedelta(days=1), required_slots=3)
    ShiftAssignment.objects.create(shift=shift, participant=who)
    Shift.objects.create(camp=camp, name="Empfang", date=day, required_slots=1)
    Shift.objects.create(camp=other, name="Fremd", date=day, required_slots=7)
    response = client.get(reverse("camp-detail", args=[camp.pk]))
    assert response.context["dashboard"]["shifts"]["totals"]["open"] == 3
    assert response.context["dashboard"]["shifts"]["tomorrow"]["open"] == 2
    assert response.context["pending_registration_count"] == 1
    assert response.context["dashboard"]["expenses"]["pending_count"] == 1
    assert b"pending-registration-table" not in response.content
    assert b"approval-" not in response.content
    assert reverse("shift-report", args=[camp.pk]) in response.content.decode()
    inbox = reverse("camp-registrations", args=[camp.pk])
    assert inbox in response.content.decode()
    html = client.get(inbox).content.decode()
    assert f'id="review-{pending.pk}"' in html and f'id="review-{foreign.pk}"' not in html
    assert f'id="approval-{pending.pk}-confirmed"' in html


def test_camp_preorders_do_not_follow_the_active_camp(client):
    active = CampFactory(is_active=True)
    target = CampFactory(name="Auswahl", is_active=False)
    client.force_login(SuperUserFactory())
    url = reverse("camp-preorders", args=[target.pk])
    edit_content = client.get(reverse("camp-edit", args=[target.pk])).content.decode()
    aside = edit_content.split('class="camp-settings__side"', 1)[1].split("</aside>", 1)[0]
    assert url not in aside
    assert edit_content.count(url) == 1
    switch_url = reverse("camp-quick-feature", args=[target.pk, "allow_dinner_prebooking_before_camp"])
    assert switch_url in client.get(url).content.decode()
    response = client.post(switch_url, {"enabled": "1"}, HTTP_ACCEPT="application/json")
    assert response.json() == {"enabled": True, "changed": True}
    assert client.post(reverse("preorder-settings"), {"enabled": "0"}).status_code == 405
    active.refresh_from_db()
    target.refresh_from_db()
    assert target.allow_dinner_prebooking_before_camp and not active.allow_dinner_prebooking_before_camp
    editor = UserFactory()
    editor.groups.add(GroupFactory(name="Bearbeiter"))
    client.force_login(editor)
    for route in ["camp-features", "camp-preorders"]:
        protected_url = reverse(route, args=[target.pk])
        assert client.get(protected_url).url.startswith(reverse("login"))
        assert client.post(protected_url, {}).url.startswith(reverse("login"))
    assert client.post(switch_url, {"enabled": "0"}, HTTP_ACCEPT="application/json").status_code == 302


def test_kjfp_disables_overview_and_files_only_in_one_camp(client):
    camp = CampFactory()
    other = CampFactory(is_active=False, name="Zweites Lager")
    client.force_login(SuperUserFactory())
    links = [reverse(route, args=[camp.pk]) for route in ("camp-kjfp-export", "camp-kjfp-workbook", "camp-kjfp-bundle")]
    url = reverse("camp-quick-feature", args=[camp.pk, "kjfp"])
    assert links[0] in client.get(reverse("camp-detail", args=[camp.pk])).content.decode()
    assert client.post(url, {"enabled": "0"}, HTTP_ACCEPT="application/json").json()["changed"]
    assert links[0] not in client.get(reverse("camp-detail", args=[camp.pk])).content.decode()
    for path in links:
        assert client.get(path).status_code == 404
    assert client.get(reverse("camp-kjfp-export", args=[other.pk])).status_code == 200
    assert client.post(url, {"enabled": "1"}, HTTP_ACCEPT="application/json").json()["changed"]
    assert client.get(links[0]).status_code == 200


@pytest.mark.parametrize("route", ["pin-set", "payment-create", "charge-create"])
def test_person_dialog_reuses_form_and_reports_validation_errors(client, route):
    p = ParticipantFactory()
    client.force_login(SuperUserFactory())
    detail = client.get(reverse("participant-detail", args=[p.pk])).content.decode()
    url = reverse(route, args=[p.pk])
    assert f'href="{url}" data-edit-dialog' in detail
    assert "data-contextual-form" in client.get(url).content.decode()
    response = client.post(url, {"pin": "x", "amount": "no", "quantity": "no"}, HTTP_ACCEPT="application/json")
    assert response.status_code == 422 and "errorlist" in response.json()["fields"]
    assert client.post(url, {"pin": "x", "amount": "no", "quantity": "no"}).status_code == 200


def test_person_navigation_has_no_admin_actions_for_editors(client):
    p = ParticipantFactory()
    editor = UserFactory()
    editor.groups.add(GroupFactory(name="Bearbeiter"))
    client.force_login(editor)
    html = client.get(reverse("participant-detail", args=[p.pk])).content.decode()
    assert "data-person-navigation" in html and "?section=bookings" in html
    for route in ["pin-set", "pin-reset", "participant-archive"]:
        assert reverse(route, args=[p.pk]) not in html
    assert "data-person-navigation" not in client.get(reverse("camp-detail", args=[p.camp_id])).content.decode()


def test_disabled_kjfp_preserves_roles_and_rejects_changes_to_hidden_fields(client):
    person = ParticipantFactory(kjfp_role="M")
    client.force_login(SuperUserFactory())
    switch = reverse("camp-quick-feature", args=[person.camp_id, "kjfp"])
    assert client.post(switch, {"enabled": "0"}).status_code == 302
    detail = reverse("participant-detail", args=[person.pk]) + "?section=profile"
    edit = reverse("participant-edit", args=[person.pk])
    assert "KJFP-Rolle" not in client.get(detail).content.decode()
    form = client.get(edit).context["form"]
    assert "kjfp_role" not in form.fields
    payload = {name: value for name, value in form.initial.items() if value is not None}
    payload.update({"kjfp_role": "L", "first_name": "Tessa"})
    assert client.post(edit, payload).status_code == 302
    person.refresh_from_db()
    assert person.kjfp_role == "M"
    assert person.first_name == "Tessa"
    assert client.post(switch, {"enabled": "1"}).status_code == 302
    assert "Mitarbeiter/in" in client.get(detail).content.decode()
