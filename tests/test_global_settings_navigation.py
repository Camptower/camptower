import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import CampFactory, SuperUserFactory, UserFactory


@pytest.mark.django_db
@pytest.mark.parametrize("role", [ADMIN_GROUP, "superuser"])
@pytest.mark.parametrize("route", ["user-create", "user-edit", "user-password-reset"])
def test_user_management_subpages_keep_settings_sidebar(client, role, route):
    account = SuperUserFactory() if role == "superuser" else UserFactory()
    if role == ADMIN_GROUP:
        account.groups.add(Group.objects.create(name=ADMIN_GROUP))
    client.force_login(account)
    kwargs = {} if route == "user-create" else {"user_id": UserFactory().pk}
    response = client.get(reverse(route, kwargs=kwargs))

    assert response.status_code == 200
    html = response.content.decode()
    assert html.count('aria-label="Verwaltung"') == 1
    sidebar = html.split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    assert f'href="{reverse("user-list")}" aria-current="location"' in sidebar
    assert sidebar.count("aria-current=") == 1
    assert 'aria-label="Lagerbereich"' not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "route", ["camp-list", "camp-create", "admin-guide", "deployment-update", "operator-settings", "limit-settings"]
)
def test_global_admin_pages_keep_settings_sidebar(client, route):
    client.force_login(SuperUserFactory())
    response = client.get(reverse(route))

    assert response.status_code == 200
    html = response.content.decode()
    operator = route in {"deployment-update", "operator-settings", "limit-settings"}
    assert html.count('aria-label="Verwaltung"') == int(not operator)
    assert html.count('aria-label="Betrieb"') == int(operator)
    assert 'aria-label="Lagerbereich"' not in html


@pytest.mark.django_db
def test_settings_sidebar_does_not_replace_camp_or_leak_into_kiosk_public_or_editor_views(client):
    camp = CampFactory(is_active=True)
    client.force_login(SuperUserFactory())
    response = client.get(reverse("camp-detail", kwargs={"camp_id": camp.pk}))

    assert response.status_code == 200
    assert b'aria-label="Lagerbereich"' in response.content
    assert b'aria-label="Verwaltung"' not in response.content
    html = response.content.decode()
    header = html.split('<nav aria-label="Kopfzeile">', 1)[1].split("</nav>", 1)[0]
    sidebar = html.split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    for destination in ("user-list", "email-settings"):
        href = f'href="{reverse(destination)}?lager={camp.pk}"'
        assert href not in header
        assert href in sidebar

    for route in ["legal-page", "central-kiosk-legal-page"]:
        response = client.get(reverse(route, kwargs={"page_slug": "impressum"}))
        assert response.status_code == 200
        assert b'aria-label="Verwaltung"' not in response.content

    editor = UserFactory()
    editor.groups.add(Group.objects.create(name=EDITOR_GROUP))
    client.force_login(editor)
    response = client.get(reverse("camp-list"))
    assert response.status_code == 200
    assert b'aria-label="Verwaltung"' in response.content
    nav = response.content.decode().split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    assert nav.count("<a ") == 1
    for destination in ("email-settings", "user-list", "legal-page-settings"):
        assert reverse(destination) not in nav
    denied = client.get(reverse("user-create"))
    assert denied.status_code == 302
    assert denied["Location"].startswith(reverse("login") + "?next=")


@pytest.mark.django_db
@pytest.mark.parametrize("camp_context", [False, True])
def test_legal_settings_are_in_sidebar_not_footer(client, camp_context):
    admin = UserFactory()
    admin.groups.add(Group.objects.create(name=ADMIN_GROUP))
    client.force_login(admin)
    camp = CampFactory() if camp_context else None
    path = reverse("camp-detail", kwargs={"camp_id": camp.pk}) if camp else reverse("camp-list")
    response = client.get(path)

    assert response.status_code == 200
    html = response.content.decode()
    footer = html.split('<footer class="site-footer">', 1)[1].split("</footer>", 1)[0]
    for slug in ("impressum", "datenschutz"):
        assert f'href="{reverse("legal-page", kwargs={"page_slug": slug})}"' in footer
    assert f'href="{reverse("legal-page-settings")}"' not in footer
    sidebar = html.split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    expected_legal_href = reverse("legal-page-settings")
    if camp_context:
        expected_legal_href += f"?lager={camp.pk}"
    assert f'href="{expected_legal_href}"' in sidebar


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route", "active_route", "active_kind"),
    [
        ("email-settings", "email-settings", "page"),
        ("legal-page-settings", "legal-page-settings", "page"),
        ("user-list", "user-list", "page"),
        ("user-create", "user-list", "location"),
        ("user-edit", "user-list", "location"),
        ("user-password-reset", "user-list", "location"),
    ],
)
def test_global_settings_preserve_explicit_camp_context_in_sidebar(client, route, active_route, active_kind):
    account = UserFactory()
    account.groups.add(Group.objects.create(name=ADMIN_GROUP))
    client.force_login(account)
    CampFactory(name="Archivlager")
    camp = CampFactory(is_active=True)
    kwargs = {"user_id": UserFactory().pk} if route in {"user-edit", "user-password-reset"} else {}
    response = client.get(f"{reverse(route, kwargs=kwargs)}?lager={camp.pk}")

    assert response.status_code == 200
    html = response.content.decode()
    assert html.count('aria-label="Lagerbereich"') == 1
    assert 'aria-label="Verwaltung"' not in html
    sidebar = html.split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    assert f'href="{reverse("camp-downloads", kwargs={"camp_id": camp.pk})}"' in sidebar
    active_href = f"{reverse(active_route)}?lager={camp.pk}"
    assert f'href="{active_href}" aria-current="{active_kind}"' in sidebar
