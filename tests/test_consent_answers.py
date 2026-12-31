"""Online answers for versioned self-declarations."""

import pytest
from django.urls import reverse

from billing.models import CampConsentDefinitionVersion, CampFeatureOverride, ConsentSubmission
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db


def authenticate(client, participant):
    session = client.session
    authenticate_kiosk_session(session, participant)
    session.save()


def make_online_definition(participant, *, key="travel_details", version=1, schema=None, **overrides):
    values = {
        "camp": participant.camp,
        "kind": CampConsentDefinitionVersion.Kind.DECLARATION,
        "key": key,
        "version": version,
        "title": "Synthetische Reiseangaben",
        "text": "Nur Testinhalt.",
        "input_mode": CampConsentDefinitionVersion.InputMode.ONLINE,
        "form_schema": schema or [{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    }
    values.update(overrides)
    definition = CampConsentDefinitionVersion.objects.create(
        **values,
    )
    definition.publish()
    return definition


def answer_form(client, prefix, definition, answers, **extra):
    return client.post(
        reverse(f"{prefix}-consent"),
        {"version": str(definition.pk), "previous": "0", "accept": "yes", **answers, **extra},
    )


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_participant_can_submit_answers_for_the_current_online_self_declaration(kiosk_client, prefix):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="travel_details",
        version=1,
        title="Synthetische Reiseangaben",
        text="Nur Testinhalt.",
        input_mode=CampConsentDefinitionVersion.InputMode.ONLINE,
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    )
    definition.publish()
    rendered = kiosk_client.get(reverse(f"{prefix}-consent"))
    assert rendered.status_code == 200
    assert 'name="answer_contact_name"' in rendered.content.decode()
    settings = kiosk_client.get(reverse(f"{prefix}-consent-settings"))
    assert "data-consent-sign" not in settings.content.decode()

    response = kiosk_client.post(
        reverse(f"{prefix}-consent"),
        {"version": str(definition.pk), "previous": "0", "accept": "yes", "answer_contact_name": "Testkontakt"},
    )

    assert response.status_code == 302
    submission = ConsentSubmission.objects.get(profile__participant=participant, definition=definition)
    assert submission.answers == {"contact_name": "Testkontakt"}
    answer_form(
        kiosk_client,
        prefix,
        definition,
        {"answer_contact_name": "Changed after submit"},
    )
    assert ConsentSubmission.objects.filter(profile__participant=participant, definition=definition).count() == 1
    submission.refresh_from_db()
    assert submission.answers == {"contact_name": "Testkontakt"}


def test_answers_validate_supported_types_and_include_unchecked_boxes_as_false(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = make_online_definition(
        participant,
        schema=[
            {"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True},
            {"key": "notes", "type": "textarea", "label": "Hinweis", "required": False},
            {"key": "arrival", "type": "date", "label": "Anreisedatum", "required": True},
            {"key": "medical", "type": "checkbox", "label": "Keine Angaben", "required": False},
            {"key": "confirmed", "type": "checkbox", "label": "Bestätigt", "required": True},
        ],
    )

    response = answer_form(
        kiosk_client,
        "kiosk",
        definition,
        {
            "answer_contact_name": " Testkontakt ",
            "answer_notes": "",
            "answer_arrival": "2026-07-14",
            "answer_confirmed": "yes",
        },
    )

    assert response.status_code == 302
    assert ConsentSubmission.objects.get(definition=definition).answers == {
        "contact_name": "Testkontakt",
        "notes": "",
        "arrival": "2026-07-14",
        "medical": False,
        "confirmed": True,
    }


@pytest.mark.parametrize(
    "answers",
    [
        {},
        {"answer_contact_name": "  "},
        {"answer_contact_name": "A" * 501},
        {"answer_contact_name": "OK", "answer_notes": "N" * 4001},
        {"answer_contact_name": "OK", "answer_arrival": "2026-02-30"},
        {"answer_contact_name": "OK", "answer_arrival": "14.07.2026"},
        {"answer_contact_name": "OK", "answer_arrival": "2026-07-14", "answer_consent": "false"},
        {"answer_contact_name": "OK", "answer_arrival": "2026-07-14", "answer_unknown": "surprise"},
        {"unexpected_payload": "x" * (128 * 1024 + 1)},
    ],
)
def test_invalid_or_unrecognized_answers_are_rejected_without_a_submission(kiosk_client, answers):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = make_online_definition(
        participant,
        schema=[
            {"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True},
            {"key": "notes", "type": "textarea", "label": "Hinweis", "required": False},
            {"key": "arrival", "type": "date", "label": "Anreisedatum", "required": True},
            {"key": "consent", "type": "checkbox", "label": "Zustimmung", "required": True},
        ],
    )

    response = answer_form(kiosk_client, "kiosk", definition, answers)

    assert response.status_code == 400
    assert not ConsentSubmission.objects.exists()


def test_invalid_answers_rerender_field_errors_and_escaped_bound_values(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = make_online_definition(
        participant,
        schema=[
            {"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True},
            {"key": "arrival", "type": "date", "label": "Anreisedatum", "required": True},
        ],
    )
    make_online_definition(
        participant,
        key="other_required",
        schema=[{"key": "arrival", "type": "date", "label": "Anderes Datum", "required": True}],
    )

    response = answer_form(
        kiosk_client,
        "kiosk",
        definition,
        {"answer_contact_name": "<script>Beispiel</script>", "answer_arrival": "not-a-date"},
    )

    content = response.content.decode()
    assert response.status_code == 400
    assert "Bitte ein gültiges Datum angeben." in content
    assert content.count("Bitte ein gültiges Datum angeben.") == 1
    assert "&lt;script&gt;Beispiel&lt;/script&gt;" in content
    assert "<script>Beispiel</script>" not in content
    assert not ConsentSubmission.objects.exists()


def test_identity_camp_and_version_are_bound_to_the_kiosk_session(kiosk_client):
    participant = ParticipantFactory()
    other = ParticipantFactory(camp=participant.camp)
    foreign_camp_participant = ParticipantFactory(camp=CampFactory(name="Anderes Lager", is_active=False))
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    stale = make_online_definition(participant, version=1)
    current = make_online_definition(participant, version=2)

    stale_response = answer_form(kiosk_client, "kiosk", stale, {"answer_contact_name": "old"})
    other_person_response = answer_form(
        kiosk_client, "kiosk", current, {"answer_contact_name": "self"}, participant=str(other.pk)
    )
    foreign_camp_response = answer_form(
        kiosk_client, "kiosk", current, {"answer_contact_name": "self"}, camp=str(foreign_camp_participant.camp_id)
    )

    assert stale_response.status_code == 404
    assert other_person_response.status_code == 302
    assert foreign_camp_response.status_code == 302
    submission = ConsentSubmission.objects.get(definition=current)
    assert submission.profile.participant == participant
    assert submission.profile.participant not in (other, foreign_camp_participant)
    assert submission.answers == {"contact_name": "self"}


def test_upload_only_and_guardian_declarations_remain_blocked(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    upload_only = make_online_definition(participant, input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD)
    guardian = make_online_definition(
        participant,
        key="guardian_details",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
    )

    for definition in (upload_only, guardian):
        response = answer_form(kiosk_client, "kiosk", definition, {"answer_contact_name": "Testkontakt"})
        assert response.status_code == 400
    assert not ConsentSubmission.objects.exists()


def test_rejected_answers_create_a_new_revision_and_review_displays_escaped_history(kiosk_client, client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = make_online_definition(participant)
    first = answer_form(kiosk_client, "kiosk", definition, {"answer_contact_name": "<script>old</script>"})
    assert first.status_code == 302
    first_submission = ConsentSubmission.objects.get(definition=definition)

    client.force_login(SuperUserFactory())
    rejected = client.post(
        reverse("consent-review", args=[participant.camp_id, first_submission.pk]),
        {"decision": "rejected", "reason": "Bitte korrigieren."},
    )
    assert rejected.status_code == 302
    kiosk_client.post(
        reverse("kiosk-consent"),
        {
            "version": str(definition.pk),
            "previous": str(first_submission.pk),
            "accept": "yes",
            "answer_contact_name": "Korrigiert",
        },
    )
    second = ConsentSubmission.objects.get(definition=definition, revision=2)
    assert first_submission.answers == {"contact_name": "<script>old</script>"}
    assert second.answers == {"contact_name": "Korrigiert"}

    management_url = reverse("consent-submissions", args=[participant.camp_id])
    management = client.get(management_url)
    current_attempt = ConsentSubmission.objects.get(definition=definition, revision=2)
    assert f"history={current_attempt.pk}" in management.content.decode()
    management = client.get(management_url, {"history": str(current_attempt.pk)})
    content = management.content.decode()
    assert "Korrigiert" in content
    assert "&lt;script&gt;old&lt;/script&gt;" in content
    assert "<script>old</script>" not in content
    assert "Bitte korrigieren." in content


def test_schema_submission_cannot_be_replaced_through_signature_endpoint(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = make_online_definition(participant)

    response = kiosk_client.post(
        reverse("kiosk-consent-settings"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "signature": "[[[4,5],[200,100]]]",
        },
    )

    assert response.status_code == 400
    assert not ConsentSubmission.objects.exists()


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_kiosk_error_links_bind_only_the_failed_card_without_upload_replay(kiosk_client, prefix):
    from django.core.files.uploadedfile import SimpleUploadedFile

    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    first = make_online_definition(participant, key="first")
    second = make_online_definition(participant, key="second", input_mode="either")
    failed = answer_form(kiosk_client, prefix, second, {"answer_contact_name": ""})
    assert failed.status_code == 400
    html = failed.content.decode()
    assert f'href="#answer-{second.pk}-contact_name"' in html
    assert f'href="#answer-{first.pk}-contact_name"' not in html
    assert html.count('id="consent-errors-') == 1
    mixed = answer_form(
        kiosk_client,
        prefix,
        second,
        {"answer_contact_name": "Mira <Beispiel>"},
        attachment=SimpleUploadedFile("ungültig.txt", b"kein Scan", "text/plain"),
    )
    assert mixed.status_code == 400
    body = mixed.content.decode()
    assert body.count('value="Mira &lt;Beispiel&gt;"') == 1
    assert f'href="#consent-attachment-{second.pk}"' in body
    assert f'id="consent-attachment-error-{second.pk}"' in body and "erneut" in body
    assert "ungültig.txt" not in body
    assert not ConsentSubmission.objects.exists()
    assert answer_form(kiosk_client, prefix, second, {"answer_contact_name": "Mira"}).status_code == 302
    assert ConsentSubmission.objects.get().definition_id == second.pk


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_kiosk_rechecks_feature_even_when_answers_cannot_be_saved(kiosk_client, monkeypatch, prefix):
    from billing import consent_views

    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    flag = CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = make_online_definition(participant)
    validate = consent_views.validate_consent_payload

    def disable_then_reject(*args, **kwargs):
        CampFeatureOverride.objects.filter(pk=flag.pk).update(enabled=False)
        return validate(*args, **kwargs)

    monkeypatch.setattr(consent_views, "validate_consent_payload", disable_then_reject)
    response = answer_form(kiosk_client, prefix, definition, {"answer_contact_name": "", "answer_private": "Privat"})
    assert response.status_code == 403
    body = response.content.decode()
    assert f'href="{reverse(f"{prefix}-home")}"' in body
    assert "Privat" not in body and definition.title not in body
    assert not ConsentSubmission.objects.exists()
