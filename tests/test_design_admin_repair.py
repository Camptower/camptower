import pytest
from django.urls import reverse

from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory


@pytest.mark.django_db
@pytest.mark.parametrize("route_name", ["charge-create", "payment-create", "pin-set"])
def test_participant_forms_keep_person_and_camp_context(client, route_name):
    participant = ParticipantFactory(first_name="Ada", last_name="Beispiel")
    client.force_login(SuperUserFactory())

    response = client.get(reverse(route_name, args=[participant.pk]))

    assert response.status_code == 200
    assert response.context["participant"] == participant
    assert response.context["camp"] == participant.camp
    content = response.content.decode()
    assert f"Für {participant.full_name}" in content
    detail = reverse("participant-detail", args=[participant.pk])
    actions = content.split('class="form-actions"', 1)[1]
    assert f'href="{detail}">Abbrechen</a>' in actions
    assert 'type="submit">Speichern' in actions


@pytest.mark.django_db
def test_camp_settings_links_features_from_side_column(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    response = client.get(reverse("camp-edit", args=[camp.pk]))
    html = response.content.decode()

    assert response.status_code == 200
    assert 'class="camp-settings__side"' in html
    assert 'class="camp-settings__features"' not in html
    aside = html.split('class="camp-settings__side"', 1)[1].split("</aside>", 1)[0]
    url = reverse("camp-features", args=[camp.pk])
    assert url in aside
    assert 'class="camp-settings__features"' in client.get(url).content.decode()
