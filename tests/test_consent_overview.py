from datetime import date

import pytest

from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory
from tests.test_consent_requirements import make_definition


@pytest.mark.django_db
def test_overview_shows_minor_without_profile_and_missing_guardian_requirement(client):
    camp = CampFactory(starts_on=date(2026, 8, 1))
    child = ParticipantFactory(camp=camp, birth_date=date(2010, 1, 1))
    make_definition(camp, key="guardian", title="Elternerklärung", target_group="minors", declarant_role="guardian")
    client.force_login(SuperUserFactory())

    response = client.get(f"/camps/{camp.pk}/consent/overview/")

    assert response.status_code == 200
    assert child.first_name in response.content.decode()
    assert "Elternerklärung" in response.content.decode()
    assert "Erziehungsberechtigte" in response.content.decode()
    assert "Fehlt" in response.content.decode()


@pytest.mark.django_db
def test_scope_family_roles_current_versions_and_filter(client):
    from django.utils import timezone

    from billing.models import CampConsentDefinitionVersion, ConsentProfile, ConsentSubmission
    from tests.factories import ParticipantFamilyMemberFactory, UserFactory

    camp = CampFactory(starts_on=date(2026, 8, 1))
    other = CampFactory(name="Anderes Lager", starts_on=date(2026, 8, 1))
    adult = ParticipantFactory(camp=camp, first_name="Erwachsen", birth_date=date(1980, 1, 1))
    child = ParticipantFamilyMemberFactory(guardian=adult, first_name="Familienkind", birth_date=date(2012, 1, 1))
    ParticipantFactory(camp=other, first_name="Fremd")
    ParticipantFactory(camp=camp, first_name="Unbekannt", birth_date=None)
    old = make_definition(camp, key="self", title="Eigene alt")
    make_definition(camp, key="self", version=2, title="Eigene neu")
    CampConsentDefinitionVersion.objects.create(
        camp=camp, key="self", version=3, kind="declaration", title="Entwurf Zukunft", text="Beispiel"
    )
    make_definition(camp, key="parent", title="Eltern", target_group="minors", declarant_role="guardian")
    profile = ConsentProfile.objects.create(family_member=child)
    ConsentSubmission.objects.create(profile=profile, definition=old, status="approved", reviewed_at=timezone.now())
    client.force_login(SuperUserFactory())
    url = f"/camps/{camp.pk}/consent/overview/"
    response = client.get(url)
    text = response.content.decode()
    assert response.status_code == 200
    assert "Familienkind" in text and "Erwachsen" in text and "Fremd" not in text
    assert "Eigene neu" in text and "Eigene alt" not in text and "Entwurf Zukunft" not in text
    assert "Nicht erforderlich" in text and "Ungeklärt" in text
    assert "Eigene Erklärung" in text and "Erziehungsberechtigte" in text
    filtered = client.get(url, {"status": "unresolved"}).content.decode()
    assert "Unbekannt" in filtered and "Familienkind" not in filtered
    assert client.get(url, {"status": "invalid"}).status_code == 400
    client.force_login(UserFactory())
    assert client.get(url).status_code == 302


@pytest.mark.django_db
def test_filter_precedes_pagination_and_queries_are_batched(client):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    camp = CampFactory(starts_on=date(2026, 8, 1))
    for number in range(60):
        ParticipantFactory(camp=camp, first_name=f"Person{number:03}", birth_date=date(2000, 1, 1))
    ParticipantFactory(camp=camp, first_name="Zielkind", birth_date=None)
    make_definition(camp, target_group="minors")
    client.force_login(SuperUserFactory())
    with CaptureQueriesContext(connection) as queries:
        response = client.get(f"/camps/{camp.pk}/consent/overview/", {"status": "unresolved"})
    assert "Zielkind" in response.content.decode()
    assert len(queries) < 15
    assert all("attachment_data" not in query["sql"].lower() for query in queries)


@pytest.mark.django_db
def test_submission_status_filters_and_stable_pages(client):
    from django.utils import timezone

    from billing.models import ConsentProfile, ConsentSubmission

    camp = CampFactory(starts_on=date(2026, 8, 1))
    definition = make_definition(camp)
    for number, status in enumerate(("submitted", "rejected", "approved")):
        participant = ParticipantFactory(camp=camp, first_name=f"Status{number}", birth_date=date(2000, 1, 1))
        profile = ConsentProfile.objects.create(participant=participant)
        values = {"profile": profile, "definition": definition, "status": status}
        if status != "submitted":
            values["reviewed_at"] = timezone.now()
        if status == "rejected":
            values["rejection_reason"] = "Korrektur"
        ConsentSubmission.objects.create(**values)
    for number in range(30):
        ParticipantFactory(camp=camp, first_name=f"Fehlend{number:02}", birth_date=date(2000, 1, 1))
    client.force_login(SuperUserFactory())
    url = f"/camps/{camp.pk}/consent/overview/"
    for number, status in enumerate(("submitted", "rejected", "approved")):
        text = client.get(url, {"status": status}).content.decode()
        assert f"Status{number}" in text
        assert all(f"Status{other}" not in text for other in range(3) if other != number)
    first = client.get(url, {"status": "missing", "page": 1})
    second = client.get(url, {"status": "missing", "page": 2})
    assert len(first.context["page_obj"]) == 25
    assert len(second.context["page_obj"]) == 5
    assert set(row["subject"].pk for row in first.context["page_obj"]).isdisjoint(
        row["subject"].pk for row in second.context["page_obj"]
    )


@pytest.mark.django_db
def test_overview_distinguishes_voluntary_from_missing_and_unclear_requirements(client):
    camp = CampFactory(starts_on=date(2026, 8, 1))
    ParticipantFactory(camp=camp, birth_date=None)
    make_definition(camp, key="optional", title="Fotoerlaubnis", required=False)
    make_definition(camp, key="required", title="Anreise")
    make_definition(camp, key="unknown", title="Abholung", target_group="minors")
    client.force_login(SuperUserFactory())
    url = f"/camps/{camp.pk}/consent/overview/"
    page = client.get(url).content.decode()
    assert page.count('class="consent-obligation"') == 3
    assert all(label in page for label in ("Freiwillig", "Pflicht", "Nicht erforderlich", "Ungeklärt", "Fehlt"))
    for status, title in (("missing", "Anreise"), ("unresolved", "Abholung")):
        filtered = client.get(url, {"status": status}).content.decode()
        assert filtered.count('class="consent-obligation"') == 1
        assert title in filtered and "Fotoerlaubnis" not in filtered
