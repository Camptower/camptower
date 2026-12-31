"""Kiosk consent workflow across the normal private and central endpoints."""

import pytest
from django.urls import reverse
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentSubmission,
    ParticipantFamilyMemberPin,
)
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory, SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db


def sign_in(client, actor, member=None):
    session = client.session
    authenticate_kiosk_session(session, actor, family_member=member)
    session.save()


def definition(camp, version=1, publish=True):
    item = CampConsentDefinitionVersion.objects.create(
        camp=camp, kind="rule", key="rules", version=version, title=f"Regeln {version}", text="Beispieltext"
    )
    if publish:
        item.publish()
    return item


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_current_version_confirmation_and_independent_preferences(kiosk_client, prefix):
    actor = ParticipantFactory()
    camp = actor.camp
    url = reverse(f"{prefix}-consent")
    prefs = reverse(f"{prefix}-consent-settings")
    sign_in(kiosk_client, actor)
    assert kiosk_client.get(url).status_code == 403
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    first = definition(camp)
    data = {"version": first.pk, "accept": "yes"}
    assert kiosk_client.get(url).context["open_count"] == 1
    assert kiosk_client.post(url, {"version": first.pk}).status_code == 400
    assert kiosk_client.post(url, data).status_code == 302
    assert kiosk_client.post(url, data).status_code == 302
    assert ConsentSubmission.objects.count() == 1
    assert kiosk_client.get(url).context["submitted_count"] == 1
    second = definition(camp, 2)
    draft = definition(camp, 3, publish=False)
    foreign = definition(CampFactory(name="Anderes Lager", is_active=False))
    for forbidden in (first, draft, foreign):
        assert kiosk_client.post(url, {**data, "version": forbidden.pk}).status_code == 404
    assert [r["definition"] for r in kiosk_client.get(url).context["rows"]] == [second]
    assert kiosk_client.post(prefs, {"large_text": "on", "compact": "on"}).status_code == 302
    assert kiosk_client.get(url).context["large_text"]
    member = ParticipantFamilyMemberFactory(guardian=actor, role="companion")
    pin, _ = ParticipantFamilyMemberPin.objects.get_or_create(family_member=member)
    pin.set_pin("2468")
    pin.save()
    member.refresh_from_db()
    sign_in(kiosk_client, actor, member)
    assert not kiosk_client.get(prefs).context["large_text"]
    assert kiosk_client.post(url, {**data, "version": second.pk, "participant": actor.pk}).status_code == 302
    assert ConsentSubmission.objects.get(definition=second).profile.family_member == member
    assert ConsentProfile.objects.get(participant=actor).compact


def test_signature_is_bound_to_an_explicit_version_and_cannot_replace_an_existing_submission(kiosk_client):
    actor = ParticipantFactory()
    sign_in(kiosk_client, actor)
    CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
    item = definition(actor.camp)
    data = {"version": item.pk, "signature": "[[[4,5],[200,100]]]", "accept": "yes"}
    url = reverse("kiosk-consent-settings")
    for invalid in ("[]", "not-json", "[[[1,2],[9999,3]]]", "[[[2,3],[2,3]]]"):
        assert kiosk_client.post(url, {**data, "signature": invalid}).status_code == 400
    assert kiosk_client.post(url, {**data, "accept": ""}).status_code == 400
    assert not ConsentSubmission.objects.exists()
    assert kiosk_client.post(url, data).status_code == 302
    assert kiosk_client.post(url, {**data, "signature": "[[[1,2],[3,4]]]"}).status_code == 302
    assert ConsentSubmission.objects.get().signature_strokes == [[[4, 5], [200, 100]]]


@pytest.mark.parametrize(
    "overrides",
    [
        {"declarant_role": "guardian"},
        {"input_mode": "upload"},
        {"form_schema": [{"key": "answer", "type": "text", "label": "Antwort", "required": True}]},
    ],
)
def test_guardian_upload_and_old_checkbox_cannot_submit_unfilled_structured_declarations(kiosk_client, overrides):
    actor = ParticipantFactory()
    sign_in(kiosk_client, actor)
    CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
    item = CampConsentDefinitionVersion.objects.create(
        camp=actor.camp,
        kind="declaration",
        key="permission",
        version=1,
        title="Erklärung",
        text="Beispieltext",
        **overrides,
    )
    item.publish()
    url = reverse("kiosk-consent")

    row = next(row for row in kiosk_client.get(url).context["rows"] if row["definition"] == item)
    assert row["can_submit"] is ("form_schema" in overrides or overrides == {"input_mode": "upload"})
    if overrides == {"input_mode": "upload"}:
        assert row["can_upload"]
        assert not row["can_sign"]
    response = kiosk_client.post(url, {"version": item.pk, "accept": "yes"})

    assert response.status_code == 400
    assert not ConsentSubmission.objects.exists()


def test_guardian_requirement_is_visible_open_and_has_no_self_submission_control(kiosk_client):
    actor = ParticipantFactory(birth_date="2010-01-01")
    actor.camp.starts_on = "2026-08-01"
    actor.camp.save(update_fields=["starts_on"])
    sign_in(kiosk_client, actor)
    CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
    item = CampConsentDefinitionVersion.objects.create(
        camp=actor.camp,
        kind="declaration",
        key="guardian",
        version=1,
        title="Elternhinweis",
        text="Beispiel",
        target_group="minors",
        declarant_role="guardian",
    )
    item.publish()

    response = kiosk_client.get(reverse("kiosk-consent"))

    assert response.context["open_count"] >= 1
    assert any(row["definition"] == item and row["status"] == "pending" for row in response.context["rows"])
    assert all(not row["can_submit"] for row in response.context["rows"] if row["definition"] == item)
    assert "Vertretungsnachweis ausstehend" in response.content.decode()
    assert "Vertretungsprüfung und gesonderte Einreichung sind noch nicht verfügbar." not in response.content.decode()


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
@pytest.mark.parametrize("status", ["submitted", "rejected"])
def test_guardian_submission_shows_status_only_without_private_values(kiosk_client, prefix, status):
    actor = ParticipantFactory(birth_date="2010-01-01")
    actor.camp.starts_on = "2026-08-01"
    actor.camp.save(update_fields=["starts_on"])
    sign_in(kiosk_client, actor)
    session = kiosk_client.session
    session["kiosk_mode"] = "central" if prefix == "central-kiosk" else "private"
    session.save()
    CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
    item = CampConsentDefinitionVersion.objects.create(
        camp=actor.camp,
        kind="declaration",
        key="guardian_private",
        version=1,
        title="Elternhinweis",
        text="Öffentlicher Erklärungstext.",
        target_group="minors",
        declarant_role="guardian",
        form_schema=[{"key": "health_note", "type": "text", "label": "Private Angabe", "required": True}],
        input_mode="either",
    )
    item.publish()
    admin = SuperUserFactory()
    profile = ConsentProfile.objects.create(participant=actor)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetische Vertretung",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetischer Test",
        verified_by=admin,
        verified_at=timezone.now(),
    )
    ConsentSubmission.objects.create(
        profile=profile,
        guardian_contact=contact,
        definition=item,
        answers={"health_note": "PRIVATE-ANSWER-683"},
        attachment_data=b"synthetic-private-upload",
        attachment_content_type="image/png",
        status=status,
        reviewed_at=timezone.now() if status == "rejected" else None,
        reviewed_by=admin if status == "rejected" else None,
        rejection_reason="PRIVATE-REASON-683" if status == "rejected" else "",
    )

    response = kiosk_client.get(reverse(f"{prefix}-consent"))

    assert response.status_code == 200
    row = next(row for row in response.context["rows"] if row["definition"] == item)
    assert row["status"] == status
    assert row["submitted_at"] is None
    assert not row["can_submit"]
    assert not row["can_sign"]
    assert not row["can_upload"]
    assert row["answer_fields"][0]["value"] == ""
    assert row["reason"] == ""
    assert not row["has_submission_attachment"]
    assert row["attachment_extension"] == ""
    assert row["submission_id"] is None
    body = response.content.decode()
    for private_value in ("PRIVATE-ANSWER-683", "PRIVATE-REASON-683", "PNG", "Meine eingereichte Unterlage"):
        assert private_value not in body
    assert ("In Prüfung" if status == "submitted" else "Korrektur erforderlich") in body
    assert "<time " not in body
    assert "kiosk-consent-accept-form" not in body


@pytest.mark.parametrize("missing", ["birth_date", "starts_on"])
def test_unknown_minor_age_is_visible_unresolved(kiosk_client, missing):
    actor = ParticipantFactory(birth_date="2010-01-01")
    actor.camp.starts_on = "2026-08-01"
    if missing == "birth_date":
        actor.birth_date = None
        actor.save(update_fields=["birth_date"])
    else:
        actor.camp.starts_on = None
        actor.camp.save(update_fields=["starts_on"])
    sign_in(kiosk_client, actor)
    CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
    item = CampConsentDefinitionVersion.objects.create(
        camp=actor.camp,
        kind="declaration",
        key="minor",
        version=1,
        title="Minderjährigenhinweis",
        text="Beispiel",
        target_group="minors",
    )
    item.publish()

    response = kiosk_client.get(reverse("kiosk-consent"))

    assert any(row["definition"] == item and row["status"] == "unresolved" for row in response.context["rows"])
    assert response.context["open_count"] >= 1


def test_optional_self_declaration_is_visible_and_submittable_but_not_counted_required(kiosk_client):
    actor = ParticipantFactory()
    sign_in(kiosk_client, actor)
    CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
    item = CampConsentDefinitionVersion.objects.create(
        camp=actor.camp,
        kind="declaration",
        key="optional",
        version=1,
        title="Freiwillig",
        text="Beispiel",
        required=False,
    )
    item.publish()
    url = reverse("kiosk-consent")

    response = kiosk_client.get(url)
    row = next(row for row in response.context["rows"] if row["definition"] == item)
    assert row["can_submit"]
    assert response.context["required_open_count"] == 0
    assert kiosk_client.post(url, {"version": item.pk, "accept": "yes"}).status_code == 302
    assert ConsentSubmission.objects.filter(definition=item).count() == 1
