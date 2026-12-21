import re

import pytest
from django.urls import reverse

from billing.models import CampFeatureOverride
from tests.factories import CampFactory, SuperUserFactory, UserFactory


@pytest.mark.django_db
def test_rules_show_operational_sidebar_only_when_enabled(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    settings = reverse("consent-rules-manage", args=[camp.pk])
    off = client.get(settings)
    assert b"Regeln aktivieren" in off.content
    assert b'href="/camps/' + str(camp.pk).encode() + b'/consent/submissions/"' not in off.content
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    for route, label in [
        ("consent-rules-manage", "Regeln einstellen"),
        ("consent-submissions", "Einreichungen kontrollieren"),
        ("consent-guardian-contacts", "Elternkontakte zuordnen"),
    ]:
        url = reverse(route, args=[camp.pk])
        response = client.get(url)
        assert response.status_code == 200
        # The active link can include an accessible review-count badge; in
        # this fixture its rendered text is followed by template whitespace.
        active_link = rf'href="{re.escape(url)}" aria-current="page">{re.escape(label)}\s*</a>'
        assert re.search(active_link.encode(), response.content)
    assert not client.get(settings).context.get("submissions")


@pytest.mark.django_db
def test_review_page_keeps_existing_permissions_and_legacy_review_filters(client):
    camp = CampFactory()
    url = reverse("consent-submissions", args=[camp.pk])
    client.force_login(UserFactory())
    assert client.get(url).status_code == 302
    client.force_login(SuperUserFactory())
    legacy = client.get(reverse("consent-rules-manage", args=[camp.pk]), {"status": "submitted", "page": "2"})
    assert legacy.url == url + "?status=submitted&page=2"
    assert client.get(url, {"status": "submitted"}).context["status_filter"] == "submitted"


@pytest.mark.django_db
def test_rule_draft_without_javascript_redisplays_added_required_fields(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    url = reverse("consent-rules-manage", args=[camp.pk])
    data = {
        "title": "Synthetic draft",
        "text": "Test data",
        "kind": "declaration",
        "key": "synthetic",
        "field_count": 2,
        "field_0_key": "existing",
        "field_0_label": "Existing label",
        "field_0_type": "text",
    }
    response = client.post(url, data)
    assert response.status_code == 200
    assert response.context["form"].has_error("field_1_label", "required")
    assert b'name="field_1_label"' in response.content
    assert b"Existing label" in response.content
    assert not camp.consent_definitions.exists()
    data.update(field_1_key="second", field_1_label="New label", field_1_type="text")
    assert client.post(url, data).status_code == 302
    assert [field["key"] for field in camp.consent_definitions.get().form_schema] == ["existing", "second"]
