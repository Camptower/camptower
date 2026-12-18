import pytest
from django.urls import reverse

from tests.factories import SuperUserFactory


@pytest.mark.django_db
def test_own_profile_exposes_contextual_form_and_standalone_actions(client):
    client.force_login(SuperUserFactory())

    response = client.get(reverse("own-profile"), headers={"Accept": "text/html"})

    assert response.status_code == 200
    assert b"data-contextual-form" in response.content
    assert b"csrfmiddlewaretoken" in response.content
    assert b'name="first_name"' in response.content
    assert b'name="last_name"' in response.content
    assert b'name="phone"' in response.content
    assert b'class="form-actions"' in response.content


@pytest.mark.django_db
def test_own_profile_contextual_post_returns_saved_and_preserves_html_fallback(client):
    user = SuperUserFactory()
    client.force_login(user)
    url = reverse("own-profile")
    data = {"first_name": "Ada", "last_name": "Lovelace", "phone": "+49 123"}

    contextual = client.post(
        url,
        data,
        headers={"Accept": "application/json", "X-CampTower-Dialog": "1"},
    )
    assert contextual.status_code == 200
    assert contextual.json() == {"saved": True}
    user.refresh_from_db()
    assert (user.first_name, user.last_name) == ("Ada", "Lovelace")

    standalone_ajax = client.post(
        url,
        {**data, "first_name": "Grace"},
        headers={"Accept": "application/json"},
    )
    assert standalone_ajax.status_code == 200
    assert standalone_ajax.json() == {"location": url}

    standalone = client.post(url, {**data, "first_name": "Grace"}, headers={"Accept": "text/html"})
    assert standalone.status_code == 302
    assert standalone["Location"] == url


@pytest.mark.django_db
def test_own_profile_contextual_validation_returns_only_bound_field_markup(client):
    client.force_login(SuperUserFactory())

    response = client.post(
        reverse("own-profile"),
        {"first_name": "Ada", "last_name": "Lovelace", "phone": "x" * 81},
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 422
    fields = response.json()["fields"]
    assert 'class="form-errors"' not in fields
    assert 'name="phone"' in fields
    assert 'aria-invalid="true"' in fields
    assert "80 Zeichen" in fields
    assert "<form" not in fields
    assert "Speichern" not in fields
