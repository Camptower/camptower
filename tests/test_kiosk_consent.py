"""Kiosk consent workflow across the normal private and central endpoints."""

import pytest
from django.urls import reverse

from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentProfile,
    ConsentSubmission,
    ParticipantFamilyMemberPin,
)
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory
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
    for invalid in ("[]", "not-json", "[[[1,2],[9999,3]]]"):
        assert kiosk_client.post(url, {**data, "signature": invalid}).status_code == 400
    assert kiosk_client.post(url, {**data, "accept": ""}).status_code == 400
    assert not ConsentSubmission.objects.exists()
    assert kiosk_client.post(url, data).status_code == 302
    assert kiosk_client.post(url, {**data, "signature": "[[[1,2],[3,4]]]"}).status_code == 302
    assert ConsentSubmission.objects.get().signature_strokes == [[[4, 5], [200, 100]]]
