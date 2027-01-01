from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone

from billing.models import Participant
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP, HUEBERS_GROUP
from tests.factories import ActorFactory, CampFactory, ChargeFactory, ParticipantFactory, SuperUserActorFactory


@pytest.mark.django_db
@pytest.mark.parametrize("admin", [False, True])
def test_participant_views_keep_archive_and_pin_status_scoped(client, admin):
    camp = CampFactory()
    active = ParticipantFactory(camp=camp, first_name="Mara", last_name="Beispiel")
    archived = ParticipantFactory(camp=camp, first_name="Timo", last_name="Archiv", archived_at=timezone.now())
    ParticipantFactory(camp=camp, first_name="Ada", last_name="Anfrage", status=Participant.Status.PENDING_APPROVAL)
    user = SuperUserActorFactory() if admin else ActorFactory()
    if not admin:
        user.groups.add(Group.objects.get_or_create(name=EDITOR_GROUP)[0])
    client.force_login(user)
    url = reverse("camp-detail", args=[camp.pk])

    response = client.get(url, {"bereich": "teilnehmende"})
    assert response.status_code == 200
    assert response.context["pending_count"] == 1
    assert [row.participant.pk for row in response.context["rows"]] == [active.pk]
    assert (b">Kiosk-PIN</th>" in response.content) is admin
    assert archived.full_name not in response.content.decode()

    empty_cancelled_response = client.get(
        reverse("camp-detail", args=[camp.pk]), {"bereich": "teilnehmende", "status": "storniert"}
    )
    assert 'status=storniert" aria-current="page">Storniert (0)' in empty_cancelled_response.content.decode()
    assert empty_cancelled_response.context["rows"] == []

    archived_response = client.get(url, {"bereich": "teilnehmende", "status": "archiv"})
    assert archived.full_name in archived_response.content.decode()
    assert active.full_name not in archived_response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("admin", [False, True])
@pytest.mark.parametrize("status", [Participant.Status.PENDING_APPROVAL, Participant.Status.CANCELLED])
def test_open_balance_filter_matches_overview_for_pending_or_cancelled_participant(client, admin, status):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, status=status)
    ChargeFactory(participant=participant, unit_price=Decimal("10.00"))
    user = SuperUserActorFactory() if admin else ActorFactory()
    if not admin:
        user.groups.add(Group.objects.get_or_create(name=EDITOR_GROUP)[0])
    client.force_login(user)

    overview = client.get(reverse("camp-detail", args=[camp.pk]))
    response = client.get(reverse("camp-detail", args=[camp.pk]), {"bereich": "teilnehmende", "status": "offen"})

    assert overview.context["finances"]["open"] == Decimal("10.00")
    assert response.context["open_count"] == 1
    assert [row.participant.pk for row in response.context["rows"]] == [participant.pk]


@pytest.mark.django_db
def test_participant_status_tabs_match_dashboard_and_keep_cancelled_people_findable(client):
    camp = CampFactory()
    enrolled = ParticipantFactory(camp=camp, status=Participant.Status.ACTIVE)
    ParticipantFactory(camp=camp, status=Participant.Status.PENDING_APPROVAL)
    cancelled = ParticipantFactory(camp=camp, status=Participant.Status.CANCELLED)
    editor = ActorFactory()
    editor.groups.add(Group.objects.get_or_create(name=EDITOR_GROUP)[0])
    client.force_login(editor)
    url = reverse("camp-detail", args=[camp.pk])

    dashboard = client.get(url)
    response = client.get(url, {"bereich": "teilnehmende"})
    html = response.content.decode()

    assert dashboard.context["dashboard"]["participants"]["count"] == 1
    assert response.context["active_count"] == 1
    assert [row.participant.pk for row in response.context["rows"]] == [enrolled.pk]
    assert response.context["pending_count"] == 1
    assert response.context["cancelled_count"] == 1
    assert "Storniert (1)" in html
    cancelled_response = client.get(url, {"bereich": "teilnehmende", "status": "storniert"})
    assert [row.participant.pk for row in cancelled_response.context["rows"]] == [cancelled.pk]


@pytest.mark.django_db
def test_cancelled_tab_remains_available_when_every_participant_is_cancelled(client):
    camp = CampFactory()
    cancelled = ParticipantFactory(camp=camp, status=Participant.Status.CANCELLED)
    editor = ActorFactory()
    editor.groups.add(Group.objects.get_or_create(name=EDITOR_GROUP)[0])
    client.force_login(editor)

    response = client.get(reverse("camp-detail", args=[camp.pk]), {"bereich": "teilnehmende"})

    assert response.context["active_count"] == 0
    assert response.context["cancelled_count"] == 1
    assert "Storniert (1)" in response.content.decode()
    cancelled_response = client.get(
        reverse("camp-detail", args=[camp.pk]), {"bereich": "teilnehmende", "status": "storniert"}
    )
    assert [row.participant.pk for row in cancelled_response.context["rows"]] == [cancelled.pk]


@pytest.mark.django_db
def test_anonymous_application_login_keeps_the_unscoped_public_shell(client):
    ActorFactory()
    response = client.get(reverse("login"))

    assert response.status_code == 200
    assert b'<main id="main-content" class="page" tabindex="-1">' in response.content
    assert b"camp-task-nav" not in response.content
    assert b"admin-global-menu" not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("admin", [False, True])
def test_mobile_header_is_available_without_camp_context(client, admin):
    account = SuperUserActorFactory() if admin else ActorFactory()
    client.force_login(account)
    response = client.get(reverse("camp-list"))
    assert response.status_code == 200
    assert b"data-admin-mobile-trigger" in response.content
    if admin:
        response = client.get(reverse("legal-page", kwargs={"page_slug": "impressum"}))
        assert response.status_code == 200
        assert b"data-admin-mobile-trigger" not in response.content


@pytest.mark.django_db
def test_camp_task_navigation_groups_existing_actions_and_keeps_admin_links_gated(client):
    camp = CampFactory()
    editor = ActorFactory()
    editor.groups.add(Group.objects.get_or_create(name=EDITOR_GROUP)[0])
    client.force_login(editor)

    response = client.get(reverse("camp-detail", args=[camp.pk]))

    assert response.status_code == 200
    assert b'class="camp-task-nav"' in response.content
    assert b"Teilnehmende" in response.content
    assert b"Finanzen" in response.content
    assert b"Teilnehmer anlegen" not in response.content
    participant_list_url = f"{reverse('camp-detail', args=[camp.pk])}?bereich=teilnehmende"
    assert f'href="{participant_list_url}"'.encode() in response.content
    assert b"Teilnehmer anlegen" in client.get(participant_list_url).content
    assert b"Lagerdaten &amp; Einstellungen" not in response.content
    assert b"Anwesenheitsmappe" not in response.content
    assert "Essensübersicht".encode() in response.content
    assert b"Berichte und Downloads" in response.content
    assert b"Positionsauswertung" not in response.content
    assert b"Lager-PIN" not in response.content


@pytest.mark.django_db
def test_admin_role_sees_report_and_configuration_links_in_camp_task_navigation(client):
    camp = CampFactory()
    admin = ActorFactory()
    admin.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
    client.force_login(admin)

    response = client.get(reverse("camp-detail", args=[camp.pk]))

    assert response.status_code == 200
    assert b"Berichte und Downloads" in response.content
    assert b"Positionsauswertung" in response.content
    assert b"Lager-PIN" in response.content
    assert b"Anwesenheitsmappe" not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("role", ("admin", "superuser", "editor"))
def test_camp_task_navigation_links_kjfp_precheck_under_reports_for_admins(client, role):
    camp = CampFactory()
    user = SuperUserActorFactory() if role == "superuser" else ActorFactory()
    if role != "superuser":
        group_name = ADMIN_GROUP if role == "admin" else EDITOR_GROUP
        user.groups.add(Group.objects.get_or_create(name=group_name)[0])
    client.force_login(user)

    response = client.get(reverse("camp-detail", args=[camp.pk]))

    assert response.status_code == 200
    sidebar = response.content.decode().split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    url = reverse("camp-kjfp-export", args=[camp.pk])
    link = f'<a data-kjfp-navigation data-nav-icon="archive" href="{url}">KJFP-Export</a>'

    if role == "editor":
        assert url not in sidebar
    else:
        assert sidebar.count(url) == 1
        reports = sidebar.split('data-camp-nav-group="reports"', 1)[1].split("</details>", 1)[0]
        assert link in reports


@pytest.mark.django_db
@pytest.mark.parametrize("role", ("admin", "superuser", "editor"))
def test_camp_task_navigation_links_global_legal_settings_for_admins(client, role):
    camp = CampFactory()
    user = SuperUserActorFactory() if role == "superuser" else ActorFactory()
    if role != "superuser":
        group_name = ADMIN_GROUP if role == "admin" else EDITOR_GROUP
        user.groups.add(Group.objects.get_or_create(name=group_name)[0])
    client.force_login(user)

    response = client.get(reverse("camp-detail", args=[camp.pk]))

    assert response.status_code == 200
    sidebar = response.content.decode().split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    url = f"{reverse('legal-page-settings')}?lager={camp.pk}"
    if role == "editor":
        assert url not in sidebar
    else:
        section = sidebar.split('data-camp-nav-group="settings"', 1)[1].split("</details>", 1)[0]
        assert f'<a data-nav-icon="rules" href="{url}">Rechtliches verwalten</a>' in section


@pytest.mark.django_db
@pytest.mark.parametrize("role", ("admin", "editor", "huebers", "anonymous"))
def test_camp_downloads_keeps_files_camp_and_role_scoped(client, role):
    camp = CampFactory()
    other_camp = CampFactory(name="Anderes Testlager")
    groups = {"admin": ADMIN_GROUP, "editor": EDITOR_GROUP, "huebers": HUEBERS_GROUP}
    if role in groups:
        user = ActorFactory()
        user.groups.add(Group.objects.get_or_create(name=groups[role])[0])
        client.force_login(user)

    url = reverse("camp-downloads", args=[camp.pk])
    response = client.get(url)
    route_names = ("export-settlements-csv", "export-drinks-csv", "export-workbook", "attendance-workbook")
    if role in {"anonymous", "huebers"}:
        assert response.status_code == 302
        if role == "huebers":
            meals = client.get(reverse("camp-meal-overview", args=[camp.pk]))
            assert meals.status_code == 200
            assert url.encode() not in meals.content
        return

    assert response.status_code == 200
    assert b"<h1>Downloads</h1>" in response.content
    content = response.content.decode()
    for route_name in route_names:
        file_url = reverse(route_name, args=[camp.pk])
        if route_name == "export-workbook":
            file_url += "?filename=camptower"
        other_url = reverse(route_name, args=[other_camp.pk])
        assert other_url not in content
        allowed = route_name != "attendance-workbook" or role == "admin"
        assert (f'href="{file_url}"' in content) == allowed

    overview = client.get(reverse("camp-detail", args=[camp.pk]))
    assert overview.status_code == 200
    assert f'href="{url}"'.encode() in overview.content
    for route_name in route_names:
        assert reverse(route_name, args=[camp.pk]).encode() not in overview.content

    assert client.get(reverse("camp-downloads", args=[other_camp.pk + camp.pk + 100])).status_code == 404


@pytest.mark.django_db
def test_participant_detail_has_one_current_context_and_section_navigation(client):
    participant = ParticipantFactory()
    participant.arrival_date = date(2026, 6, 1)
    participant.departure_date = date(2026, 6, 8)
    participant.save(update_fields=["arrival_date", "departure_date", "booked_nights"])
    client.force_login(SuperUserActorFactory())

    response = client.get(reverse("participant-detail", args=[participant.pk]))

    assert response.status_code == 200
    content = response.content.decode()

    def check_current_page(markup):
        # The breadcrumb and the sidebar are distinct navigation landmarks.
        breadcrumb = markup.split('class="camp-context-nav"', 1)[1].split("</nav>", 1)[0]
        sidebar = markup.split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
        assert breadcrumb.count('aria-current="location"') == 1
        assert markup.count('aria-current="page"') == 1
        assert sidebar.count('aria-current="page"') == 1

    check_current_page(content)
    base = reverse("participant-detail", args=[participant.pk])
    assert "Weitere Aktionen" in content
    assert 'id="participant-accounting"' in content
    for section in (
        "profile",
        "bookings",
        "payments",
        "payment-log",
        "automatic",
        "payouts",
        "family",
        "attendance",
        "snapshots",
        "audit",
    ):
        href = f"{base}?section={section}"
        target = "attendance-title" if section == "attendance" else f"participant-{section}"
        assert f'href="{href}"' in content
        assert f'id="{target}"' not in content
        subpage = client.get(href)
        assert subpage.status_code == 200
        html = subpage.content.decode()
        check_current_page(html)
        assert f'href="{href}" aria-current="page"' in html
        assert f'id="{target}"' in html
        if section == "profile":
            assert "Stammdaten" in html
            assert "01.06.2026" in html
            assert "08.06.2026" in html


@pytest.mark.django_db
def test_technical_admin_uses_native_theme_and_mobile_controls(client):
    client.force_login(SuperUserActorFactory())

    dashboard = client.get(reverse("admin:index"))
    changelist = client.get(reverse("admin:billing_participant_changelist"))
    change_form = client.get(reverse("admin:billing_participant_add"))

    assert dashboard.status_code == changelist.status_code == change_form.status_code == 200
    assert b"admin-page-intro" in dashboard.content
    assert "| CampTower · Administration</title>" in dashboard.content.decode()
    assert "CampTower · Administration</a>" in dashboard.content.decode()
    assert b'class="theme-toggle"' in dashboard.content
    for response in (dashboard, changelist, change_form):
        assert b"admin-redesign.css" in response.content
        assert b"admin-redesign-root" in response.content
        assert b"billing/theme.js" not in response.content
    assert b"admin-mobile-menu-toggle" in changelist.content


@pytest.mark.django_db
def test_technical_admin_uses_german_filter_and_deletion_prompts_without_changing_the_selection(client):
    client.force_login(SuperUserActorFactory())
    group = Group.objects.create(name="Prüfung & Abnahme")
    users = client.get(reverse("admin:auth_user_changelist"))
    assert users.status_code == 200
    for label in ("Nach Gruppen", "Benutzer durchsuchen", "Seitennavigation für Benutzer", ">Ausführen</button>"):
        assert label in users.content.decode()

    preview = client.get(reverse("admin:auth_group_delete", args=[group.pk]))
    assert preview.status_code == 200
    html = preview.content.decode()
    assert "Gruppe „Prüfung &amp; Abnahme“ wirklich löschen?" in html
    assert "Die unten aufgeführten Objekte werden ebenfalls gelöscht" in html
    assert "Gruppen: 1" in html
    assert 'name="csrfmiddlewaretoken"' in html and "Nein, bitte abbrechen" in html

    other = Group.objects.create(name="Zweite Auswahl")
    multiple = client.post(
        reverse("admin:auth_group_changelist"),
        {"action": "delete_selected", "index": 0, "_selected_action": [group.pk, other.pk]},
    )
    assert multiple.status_code == 200
    assert "ausgewählten Gruppen" in multiple.content.decode()
    assert "Gruppen: 2" in multiple.content.decode()
    assert Group.objects.filter(pk=other.pk, name=other.name).exists()
    assert Group.objects.filter(pk=group.pk, name=group.name).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("role", ("admin", "superuser", "editor"))
def test_camp_sidebar_rules_link_preserves_access_and_marks_current_page(client, role):
    camp = CampFactory()
    user = SuperUserActorFactory() if role == "superuser" else ActorFactory()
    if role != "superuser":
        group_name = ADMIN_GROUP if role == "admin" else EDITOR_GROUP
        user.groups.add(Group.objects.get_or_create(name=group_name)[0])
    client.force_login(user)
    path = reverse("consent-rules-manage", args=[camp.pk])
    overview = client.get(reverse("camp-detail", args=[camp.pk])).content.decode()
    sidebar = overview.split('id="admin-sidebar-items"', 1)[1].split("</nav>", 1)[0]
    assert (f'href="{path}"' in sidebar) == (role != "editor")
    response = client.get(path)
    if role != "editor":
        assert response.status_code == 200
        assert f'href="{path}" aria-current="page"' in response.content.decode()
    else:
        assert response.status_code == 302
