"""Admin-only cost-center controls on the finance details page."""

import pytest
from django.urls import reverse

from billing.models import CustomCostCenter
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import CampFactory, GroupFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def camp():
    return CampFactory()


def _login_as(client, group_name):
    user = UserFactory()
    user.groups.add(GroupFactory(name=group_name))
    client.force_login(user)
    return user


def test_admin_sees_labeled_create_and_status_controls(client, camp):
    admin = _login_as(client, ADMIN_GROUP)
    center = CustomCostCenter.objects.create(
        camp=camp,
        name="Werkstatt",
        created_by=admin,
        changed_by=admin,
        is_active=False,
    )
    active_center = CustomCostCenter.objects.create(
        camp=camp,
        name="Material",
        created_by=admin,
        changed_by=admin,
        is_active=True,
    )

    manage_url = reverse("camp-cost-centers", args=[camp.pk])
    response = client.get(reverse("camp-finance-details", args=[camp.pk]))
    html = response.content.decode()

    assert response.context["can_manage_cost_centers"] is True
    assert response.context["cost_center_form"].fields["name"].max_length == 80
    assert 'id="custom-cost-centers"' in html
    assert f'action="{manage_url}#custom-cost-centers"' in html
    assert 'name="action" value="create"' in html
    assert 'for="id_name"' in html
    assert 'placeholder="z. B. Bootswartung"' in html
    assert "Werkstatt" in html
    assert f'name="cost_center_id" value="{center.pk}"' in html
    assert 'name="action" value="activate"' in html
    assert 'aria-label="Werkstatt aktivieren"' in html
    assert f'name="cost_center_id" value="{active_center.pk}"' in html
    assert 'name="action" value="deactivate"' in html
    assert 'aria-label="Material deaktivieren"' in html
    assert "csrfmiddlewaretoken" in html


def test_admin_validation_error_is_associated_with_name_field(client, camp):
    _login_as(client, ADMIN_GROUP)

    response = client.post(reverse("camp-cost-centers", args=[camp.pk]), {"action": "create", "name": " "})
    html = response.content.decode()

    assert response.status_code == 200
    assert 'aria-invalid="true"' in html
    assert 'aria-describedby="id_name_error"' in html
    assert 'id="id_name_error"' in html
    error = response.context["cost_center_form"].errors["name"][0]
    assert str(error) in html


@pytest.mark.parametrize("group_name", [EDITOR_GROUP, None])
def test_non_admin_does_not_see_cost_center_management_controls(client, camp, group_name):
    if group_name is None:
        client.force_login(UserFactory())
    else:
        _login_as(client, group_name)

    response = client.get(reverse("camp-finance-details", args=[camp.pk]))
    if group_name is None:
        assert response.status_code == 302
        assert "next=" in response.url
        return

    html = response.content.decode()

    assert response.context["can_manage_cost_centers"] is False
    assert "custom-cost-centers" not in html
    assert "camp-cost-centers" not in html
    assert 'name="action" value="create"' not in html
