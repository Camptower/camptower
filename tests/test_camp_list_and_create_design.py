from __future__ import annotations

from datetime import date, time
from html.parser import HTMLParser

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from billing.feature_controls import CAMP_CONSENT_HELP, FEATURE_LABELS
from billing.models import Camp, CampFeatureOverride
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP, HUEBERS_GROUP
from tests.factories import CampFactory, UserFactory

CAMP_CREATE_LOGICAL_GROUPS = (
    "Stammdaten",
    "Zeitraum",
    "Betrieb & Finanzen",
    "Nutzerfunktionen",
)

CAMP_FEATURE_GROUP_TITLES = (
    "Zugriff und Profile",
    "Angebote und Lageralltag",
    "Finanzen",
    "Verwaltung",
)


class _Element:
    def __init__(self, tag: str, attrs: dict[str, str | None]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.text_parts: list[str] = []
        self.children: list[_Element] = []

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def text(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text())
        return "".join(parts)

    def normalized_text(self) -> str:
        return " ".join(self.text().split())

    def iter_all(self) -> list[_Element]:
        items: list[_Element] = []
        for child in self.children:
            items.append(child)
            items.extend(child.iter_all())
        return items


class _DocumentParser(HTMLParser):
    VOID_TAGS = frozenset(
        {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Element("document", {})
        self.stack: list[_Element] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = _Element(tag, dict(attrs))
        self.stack[-1].children.append(element)
        if tag not in self.VOID_TAGS:
            self.stack.append(element)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = _Element(tag, dict(attrs))
        self.stack[-1].children.append(element)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data: str) -> None:
        self.stack[-1].text_parts.append(data)


def _parse_html(content: bytes | str) -> list[_Element]:
    parser = _DocumentParser()
    html = content.decode("utf-8") if isinstance(content, bytes) else content
    parser.feed(html)
    return parser.root.iter_all()


def _user_in_group(group_name: str):
    user = UserFactory()
    group, _ = Group.objects.get_or_create(name=group_name)
    user.groups.add(group)
    return user


def _find_by_id(elements: list[_Element], element_id: str) -> _Element | None:
    return next((el for el in elements if el.attrs.get("id") == element_id), None)


def _find_by_attr(elements: list[_Element], attr: str, value: str | None = None) -> list[_Element]:
    return [el for el in elements if attr in el.attrs and (value is None or el.attrs.get(attr) == value)]


def _valid_camp_payload(**overrides: str) -> dict[str, str]:
    payload = {
        "name": "Testlager Synthetisch",
        "year": "2026",
        "starts_on": "2026-07-01",
        "ends_on": "2026-07-12",
        "is_active": "on",
        "meal_booking_cutoff_time": "12:00",
        "shift_ratio_per_night": "0.0000",
        "iban": "",
        "paypal_link": "",
        "notes": "",
        "show_kiosk_invoices": "",
        **{f"feature_present_{key}": "1" for key in FEATURE_LABELS},
        **{f"feature_{key}": "on" for key in FEATURE_LABELS if key != "consent"},
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_camp_list_empty_state_for_admin(client):
    admin = _user_in_group(ADMIN_GROUP)
    client.force_login(admin)

    response = client.get(reverse("camp-list"))

    assert response.status_code == 200
    elements = _parse_html(response.content)
    panels = [el for el in elements if "camp-list-panel" in el.classes]
    assert len(panels) == 1
    assert "camp-list-panel--empty" in panels[0].classes

    empty_rows = [el for el in elements if "camp-list-empty-row" in el.classes]
    assert len(empty_rows) == 1
    empty_blocks = _find_by_attr(elements, "data-camp-list-empty")
    assert len(empty_blocks) == 1
    assert "Noch keine Lager vorhanden" in empty_blocks[0].normalized_text()

    create_links = [el for el in elements if el.tag == "a" and el.normalized_text() == "Lager anlegen"]
    assert len(create_links) == 1
    assert create_links[0].attrs.get("href") == reverse("camp-create")

    assert " - " not in response.content.decode("utf-8")

    filter_empty = _find_by_attr(elements, "data-table-empty-filter")
    assert len(filter_empty) == 1
    assert "hidden" in filter_empty[0].attrs


@pytest.mark.django_db
@pytest.mark.parametrize("group_name", [EDITOR_GROUP, HUEBERS_GROUP])
def test_camp_list_empty_state_without_create_permission(client, group_name):
    admin = _user_in_group(ADMIN_GROUP)
    client.force_login(admin)
    admin_response = client.get(reverse("camp-list"))
    admin_empty = _find_by_attr(_parse_html(admin_response.content), "data-camp-list-empty")
    admin_hint = admin_empty[0].normalized_text() if admin_empty else ""

    user = _user_in_group(group_name)
    client.force_login(user)

    response = client.get(reverse("camp-list"))

    assert response.status_code == 200
    elements = _parse_html(response.content)
    empty_blocks = _find_by_attr(elements, "data-camp-list-empty")
    assert len(empty_blocks) == 1
    user_hint = empty_blocks[0].normalized_text()
    assert "Noch keine Lager vorhanden" in user_hint
    assert user_hint != admin_hint
    assert any(el.tag == "p" and el.normalized_text() for el in empty_blocks[0].iter_all())

    create_links = [
        el
        for el in elements
        if el.tag == "a" and (el.normalized_text() == "Lager anlegen" or el.attrs.get("href") == reverse("camp-create"))
    ]
    assert create_links == []


@pytest.mark.django_db
def test_camp_list_filled_formats_dates_and_preserves_role_links(client):
    complete = CampFactory(name="Lager Komplett", year=2026, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 12))
    start_only = CampFactory(name="Lager Nur Start", year=2026, starts_on=date(2026, 8, 1), ends_on=None)
    end_only = CampFactory(name="Lager Nur Ende", year=2026, starts_on=None, ends_on=date(2026, 9, 20))
    no_dates = CampFactory(name="Lager Ohne Datum", year=2026, starts_on=None, ends_on=None)

    for group_name, url_name in (
        (ADMIN_GROUP, "camp-detail"),
        (EDITOR_GROUP, "camp-detail"),
        (HUEBERS_GROUP, "camp-meal-overview"),
    ):
        client.force_login(_user_in_group(group_name))
        response = client.get(reverse("camp-list"))
        assert response.status_code == 200
        elements = _parse_html(response.content)
        html = response.content.decode("utf-8")

        assert " - " not in html

        rows = [el for el in elements if el.tag == "tr" and el.attrs.get("role") == "row"]
        rows_by_name = {link.normalized_text(): row for row in rows for link in row.iter_all() if link.tag == "a"}

        for camp in (complete, start_only, end_only, no_dates):
            assert camp.name in rows_by_name
            link = next(el for el in rows_by_name[camp.name].iter_all() if el.tag == "a")
            assert link.attrs.get("href") == reverse(url_name, args=[camp.pk])

        def _period_cell(camp: Camp, rows_map: dict[str, _Element] = rows_by_name) -> _Element:
            return next(
                el
                for el in rows_map[camp.name].iter_all()
                if el.tag == "td" and el.attrs.get("data-label") == "Zeitraum"
            )

        complete_cell = _period_cell(complete)
        assert "01.07.2026 – 12.07.2026" in complete_cell.normalized_text()
        assert complete_cell.attrs.get("data-sort-value") == "20260701"
        assert "Ab 01.08.2026" in _period_cell(start_only).normalized_text()
        assert "Bis 20.09.2026" in _period_cell(end_only).normalized_text()
        assert "Nicht angegeben" in _period_cell(no_dates).normalized_text()


@pytest.mark.django_db
def test_camp_create_get_uses_camp_settings_layout(client):
    client.force_login(_user_in_group(ADMIN_GROUP))

    response = client.get(reverse("camp-create"))

    assert response.status_code == 200
    html = response.content.decode("utf-8")
    elements = _parse_html(response.content)

    assert "camp-settings.css" in html
    assert any("camp-settings" in el.classes for el in elements)
    assert any("camp-create" in el.classes for el in elements)

    assert html.count('aria-label="Verwaltung"') == 1

    headings = [el.normalized_text() for el in elements if el.tag in {"h2", "h3"}]
    for group_title in CAMP_CREATE_LOGICAL_GROUPS:
        assert group_title in headings
    for feature_group_title in CAMP_FEATURE_GROUP_TITLES:
        assert feature_group_title in headings

    feature_group_sections = [
        el for el in elements if el.tag == "section" and "camp-create__feature-group" in el.classes
    ]
    assert len(feature_group_sections) == len(CAMP_FEATURE_GROUP_TITLES)
    for section, expected_title in zip(feature_group_sections, CAMP_FEATURE_GROUP_TITLES, strict=True):
        assert "aria-label" not in section.attrs
        labelled_by = section.attrs.get("aria-labelledby")
        assert labelled_by
        heading = _find_by_id(section.iter_all(), labelled_by)
        assert heading is not None
        assert heading.tag == "h3"
        assert heading.normalized_text() == expected_title

    toggle_rows = [el for el in elements if "camp-toggle-row" in el.classes]
    for feature_id, label_text in FEATURE_LABELS.items():
        field_input = next(
            (el for el in elements if el.tag == "input" and el.attrs.get("name") == f"feature_{feature_id}"),
            None,
        )
        assert field_input is not None
        assert field_input.attrs.get("type") == "checkbox"
        assert field_input.attrs.get("role") == "switch"
        assert "camp-toggle-input" in field_input.classes
        assert "camp-feature-input" not in field_input.classes

        if feature_id == "consent":
            assert "checked" not in field_input.attrs
        else:
            assert "checked" in field_input.attrs

        matching_rows = [row for row in toggle_rows if field_input in row.iter_all()]
        assert len(matching_rows) == 1
        matching_labels = [
            el
            for el in matching_rows[0].iter_all()
            if el.tag == "label"
            and el.attrs.get("for") == f"id_feature_{feature_id}"
            and "camp-toggle-label" in el.classes
        ]
        assert len(matching_labels) == 1
        assert matching_labels[0].normalized_text() == label_text

        present_input = next(
            (el for el in elements if el.tag == "input" and el.attrs.get("name") == f"feature_present_{feature_id}"),
            None,
        )
        assert present_input is not None
        assert present_input.attrs.get("type") == "hidden"

    noscript_helptexts = [
        el
        for ns in elements
        if ns.tag == "noscript"
        for el in ns.iter_all()
        if el.attrs.get("id") == "id_feature_consent_helptext"
    ]
    assert len(noscript_helptexts) == 1
    assert CAMP_CONSENT_HELP in noscript_helptexts[0].normalized_text()

    for switch_id in ("id_is_active", "id_show_kiosk_invoices"):
        switch_input = _find_by_id(elements, switch_id)
        assert switch_input is not None
        assert switch_input.tag == "input"
        assert switch_input.attrs.get("type") == "checkbox"
        assert switch_input.attrs.get("role") == "switch"

    for date_name in ("starts_on", "ends_on"):
        date_input = next((el for el in elements if el.tag == "input" and el.attrs.get("name") == date_name), None)
        assert date_input is not None
        assert date_input.attrs.get("type") == "date"
        assert date_input.attrs.get("lang") == "de-DE"

    cutoff_input = next(
        (el for el in elements if el.tag == "input" and el.attrs.get("name") == "meal_booking_cutoff_time"),
        None,
    )
    assert cutoff_input is not None
    assert cutoff_input.attrs.get("type") == "time"
    assert cutoff_input.attrs.get("value") == "12:00"
    assert cutoff_input.attrs.get("lang") == "de-DE"
    assert cutoff_input.attrs.get("step") == "60"

    dialog = _find_by_id(elements, "new-camp-impact")
    assert dialog is not None
    assert dialog.tag == "dialog"

    cancel_links = [el for el in elements if el.tag == "a" and el.attrs.get("href") == reverse("camp-list")]
    assert any("Abbrechen" in el.normalized_text() for el in cancel_links)

    camp_create_root = next(el for el in elements if "camp-create" in el.classes)
    save_buttons = [
        el
        for el in camp_create_root.iter_all()
        if el.tag == "button" and el.attrs.get("type") == "submit" and el.normalized_text() == "Speichern"
    ]
    assert len(save_buttons) == 1


@pytest.mark.django_db
def test_camp_create_post_invalid_year_preserves_state_and_shows_errors(client):
    client.force_login(_user_in_group(ADMIN_GROUP))

    response = client.post(
        reverse("camp-create"),
        _valid_camp_payload(
            name="Fehlerlager Alpha",
            year="kein Jahr",
            feature_consent="on",
            feature_meals="",
            feature_drinks="",
        ),
    )

    assert response.status_code == 200
    assert not Camp.objects.filter(name="Fehlerlager Alpha").exists()

    elements = _parse_html(response.content)
    error_boxes = [el for el in elements if "camp-settings__errors" in el.classes]
    assert len(error_boxes) == 1
    assert error_boxes[0].attrs.get("role") == "alert"

    invalid_fields = _find_by_attr(elements, "data-invalid", "true")
    assert len(invalid_fields) >= 1

    name_input = _find_by_id(elements, "id_name")
    assert name_input is not None
    assert name_input.attrs.get("value") == "Fehlerlager Alpha"

    for switch_id, should_be_checked in (
        ("id_feature_consent", True),
        ("id_feature_meals", False),
        ("id_feature_drinks", False),
    ):
        switch_input = _find_by_id(elements, switch_id)
        assert switch_input is not None
        assert switch_input.attrs.get("role") == "switch"
        assert "camp-toggle-input" in switch_input.classes
        assert "camp-feature-input" not in switch_input.classes
        assert ("checked" in switch_input.attrs) is should_be_checked


@pytest.mark.django_db
@pytest.mark.parametrize("editing", [False, True])
def test_camp_period_error_links_to_the_field_without_changing_activation_or_features(
    client, editing, django_capture_on_commit_callbacks
):
    client.force_login(_user_in_group(ADMIN_GROUP))
    active = CampFactory(is_active=True)
    if editing:
        target = CampFactory(name="Juni", is_active=False, starts_on=date(2026, 6, 1), ends_on=date(2026, 6, 30))
        CampFeatureOverride.objects.create(camp=target, feature_id="meals", enabled=True)
    url = reverse("camp-edit", args=[target.pk]) if editing else reverse("camp-create")
    before = list(Camp.objects.order_by("pk").values())
    features = list(CampFeatureOverride.objects.order_by("pk").values())
    payload = _valid_camp_payload(starts_on="2026-07-12", ends_on="2026-07-01", feature_meals="")

    with django_capture_on_commit_callbacks() as callbacks:
        response = client.post(url, payload)
    assert list(Camp.objects.order_by("pk").values()) == before
    assert list(CampFeatureOverride.objects.order_by("pk").values()) == features
    assert not callbacks
    assert response.status_code == 200
    html = response.content.decode()
    summary = next(element for element in _parse_html(html) if "camp-settings__errors" in element.classes)
    message = "Das Enddatum darf nicht vor dem Startdatum liegen."
    assert message in summary.normalized_text()
    assert any(element.attrs.get("href") == "#id_ends_on" for element in summary.iter_all())
    assert html.count(message) == 2
    assert 'aria-describedby="id_ends_on_error"' in html
    assert 'value="2026-07-12"' in html and 'value="2026-07-01"' in html

    response = client.post(url, {**payload, "ends_on": "2026-07-12"})
    assert response.status_code == 302
    saved = Camp.objects.get(name=payload["name"])
    assert response.url == reverse("camp-detail", args=[saved.pk])
    assert saved.starts_on == saved.ends_on == date(2026, 7, 12)
    assert saved.is_active == (not editing)
    assert Camp.objects.get(pk=active.pk).is_active == editing
    assert CampFeatureOverride.objects.get(camp=saved, feature_id="meals").enabled == editing
    assert Camp.objects.count() == 2


@pytest.mark.django_db
def test_camp_create_post_success_creates_camp_and_feature_overrides(client):
    client.force_login(_user_in_group(ADMIN_GROUP))

    response = client.post(
        reverse("camp-create"),
        _valid_camp_payload(
            name="Erfolgslager 2026",
            feature_meals="",
            feature_consent="on",
        ),
    )

    camp = Camp.objects.get(name="Erfolgslager 2026")
    assert response.status_code == 302
    assert response["Location"] == reverse("camp-detail", args=[camp.pk])
    assert camp.meal_booking_cutoff_time == time(12, 0)

    overrides = dict(CampFeatureOverride.objects.filter(camp=camp).values_list("feature_id", "enabled"))
    assert overrides["meals"] is False
    assert overrides["consent"] is True
    assert set(overrides.keys()) == set(FEATURE_LABELS.keys())


@pytest.mark.django_db
def test_camp_create_post_persists_unchecked_feature_switches(client):
    client.force_login(_user_in_group(ADMIN_GROUP))

    response = client.post(
        reverse("camp-create"),
        _valid_camp_payload(
            name="Unmarkierte Schalter Lager",
            feature_meals="",
            feature_drinks="",
            feature_consent="",
        ),
    )

    camp = Camp.objects.get(name="Unmarkierte Schalter Lager")
    assert response.status_code == 302
    assert response["Location"] == reverse("camp-detail", args=[camp.pk])

    overrides = dict(CampFeatureOverride.objects.filter(camp=camp).values_list("feature_id", "enabled"))
    assert set(overrides.keys()) == set(FEATURE_LABELS.keys())
    for feature_id in FEATURE_LABELS:
        expected = feature_id not in {"meals", "drinks", "consent"}
        assert overrides[feature_id] is expected


@pytest.mark.django_db
def test_camp_create_permissions_unchanged(client):
    url = reverse("camp-create")

    anon_response = client.get(url)
    assert anon_response.status_code == 302
    assert reverse("login") in anon_response["Location"]

    # Matches existing @admin_required (user_passes_test) contract in tests/test_view_permissions.py.
    for group_name in (EDITOR_GROUP, HUEBERS_GROUP):
        client.force_login(_user_in_group(group_name))
        response = client.get(url)
        assert response.status_code == 302
        assert reverse("login") in response["Location"]


@pytest.mark.django_db
def test_camp_edit_shares_localized_date_time_widgets_and_keeps_instant_switches(client):
    client.force_login(_user_in_group(ADMIN_GROUP))
    camp = CampFactory(
        name="Bearbeitungslager",
        year=2026,
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 7),
        meal_booking_cutoff_time=time(12, 0),
    )

    response = client.get(reverse("camp-edit", args=[camp.pk]))

    assert response.status_code == 200
    elements = _parse_html(response.content)

    for date_name in ("starts_on", "ends_on"):
        date_input = next((el for el in elements if el.tag == "input" and el.attrs.get("name") == date_name), None)
        assert date_input is not None
        assert date_input.attrs.get("lang") == "de-DE"

    cutoff_input = next(
        (el for el in elements if el.tag == "input" and el.attrs.get("name") == "meal_booking_cutoff_time"),
        None,
    )
    assert cutoff_input is not None
    assert cutoff_input.attrs.get("lang") == "de-DE"
    assert cutoff_input.attrs.get("value") == "12:00"
    assert cutoff_input.attrs.get("step") == "60"

    assert len(_find_by_attr(elements, "data-camp-switch-toggle")) == 2

    features_response = client.get(reverse("camp-features", args=[camp.pk]))
    assert features_response.status_code == 200
    features_elements = _parse_html(features_response.content)
    assert len(_find_by_attr(features_elements, "data-camp-switch-toggle")) == len(FEATURE_LABELS)
