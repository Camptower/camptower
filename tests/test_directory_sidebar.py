import pytest
from django.urls import reverse

from billing.models import Camp
from billing.roles import ROLE_EDITOR, set_user_role
from tests.factories import CampFactory, SuperUserFactory, UserFactory


def sidebar(response):
    assert response.status_code == 200
    return response.content.decode().split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]


@pytest.mark.django_db
def test_directories_use_global_sidebar_without_a_selected_camp(client):
    client.force_login(SuperUserFactory())
    for route in ("camp-list", "user-list"):
        content = sidebar(client.get(reverse(route)))
        assert f'href="{reverse(route)}" aria-current="page"' in content
        assert "Lager-PIN verwalten" not in content

    active = CampFactory(name="Aktives Beispielcamp")
    assert active.is_active
    for route in ("camp-list", "user-list"):
        content = sidebar(client.get(reverse(route)))
        assert reverse("camp-detail", args=[active.pk]) not in content
        assert "Lager-PIN verwalten" not in content


@pytest.mark.django_db
def test_directory_sidebar_honors_the_selected_second_camp(client):
    client.force_login(SuperUserFactory())
    first = CampFactory(name="Erstes Beispielcamp")
    second = CampFactory(name="Zweites Beispielcamp", is_active=False)
    assert list(Camp.objects.filter(is_active=True)) == [first]

    selected = {"lager": second.pk}
    for route in ("camp-list", "user-list"):
        url = reverse(route)
        content = sidebar(client.get(url, selected))
        assert f'href="{url}?lager={second.pk}" aria-current="page"' in content
        assert reverse("camp-detail", args=[second.pk]) in content
        assert reverse("camp-detail", args=[first.pk]) not in content

    content = sidebar(client.get(reverse("user-list"), {"lager": second.pk + 1}))
    assert "Lager-PIN verwalten" not in content


@pytest.mark.django_db
def test_editor_directory_sidebar_keeps_admin_links_out(client):
    user = UserFactory()
    set_user_role(user, ROLE_EDITOR)
    client.force_login(user)
    camp = CampFactory()

    for selected in ({}, {"lager": camp.pk}):
        content = sidebar(client.get(reverse("camp-list"), selected))
        assert "Alle Lager" in content
        for route in ("user-list", "camp-edit", "camp-kiosk-access-settings"):
            args = [] if route == "user-list" else [camp.pk]
            assert reverse(route, args=args) not in content

    assert client.get(reverse("user-list"), {"lager": camp.pk}).status_code == 302
