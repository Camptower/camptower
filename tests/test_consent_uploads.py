"""Private revision-scoped uploads for consent declarations."""

import importlib
from datetime import date
from io import BytesIO
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, transaction
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from billing.consent_uploads import (
    ConsentCampAttachmentQuotaExceeded,
    enforce_camp_attachment_quota,
    lock_camp_attachment_quota,
)
from billing.models import (
    Camp,
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentSubmission,
)
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db


def authenticate(client, participant):
    session = client.session
    authenticate_kiosk_session(session, participant)
    session.save()


def valid_pdf() -> bytes:
    output = BytesIO()
    canvas = Canvas(output)
    canvas.drawString(40, 100, "Synthetische Unterlage")
    canvas.save()
    return output.getvalue()


def valid_image(image_format: str) -> bytes:
    output = BytesIO()
    Image.new("RGB", (40, 30), color="navy").save(output, format=image_format)
    return output.getvalue()


class CountingUpload(SimpleUploadedFile):
    def __init__(self, name: str, content: bytes, content_type: str) -> None:
        super().__init__(name, content, content_type)
        self.full_reads = 0

    def read(self, size: int = -1, /) -> bytes:
        if size >= 10 * 1024 * 1024:
            self.full_reads += 1
        return super().read(size)


def published_definition(participant, *, mode="upload", key="travel_document", schema=None):
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key=key,
        version=1,
        title="Synthetische Unterlage",
        text="Nur Testinhalt.",
        input_mode=mode,
        form_schema=schema or [],
    )
    definition.publish()
    return definition


def upload(
    client, prefix, definition, payload, *, filename="private-original.pdf", content_type="application/pdf", **extra
):
    return client.post(
        reverse(f"{prefix}-consent"),
        {
            "version": str(definition.pk),
            "previous": str(extra.pop("previous", 0)),
            "accept": "yes",
            **extra,
            "attachment": SimpleUploadedFile(filename, payload, content_type),
        },
    )


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_participant_uploads_valid_pdf_to_current_upload_declaration(kiosk_client, prefix):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="travel_document",
        version=1,
        title="Synthetische Unterlage",
        text="Nur Testinhalt.",
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    definition.publish()
    payload = valid_pdf()

    response = kiosk_client.post(
        reverse(f"{prefix}-consent"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "attachment": SimpleUploadedFile("private-original.pdf", payload, "application/pdf"),
        },
    )

    assert response.status_code == 302, response.content.decode()
    submission = ConsentSubmission.objects.get(profile__participant=participant, definition=definition)
    assert bytes(submission.attachment_data) == payload
    assert submission.attachment_content_type == "application/pdf"
    assert "private-original.pdf" not in str(submission.__dict__)


@pytest.mark.parametrize("input_mode", ["upload", "either"])
def test_minor_can_upload_offline_guardian_signed_current_template_for_own_identity(kiosk_client, input_mode):
    """A child may transmit a guardian's signed paper form without becoming its signer."""
    participant = ParticipantFactory(birth_date=date(2010, 1, 1))
    participant.camp.starts_on = date(2026, 8, 1)
    participant.camp.save(update_fields=["starts_on"])
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="guardian_permission",
        version=1,
        title="Synthetische Unterlage",
        text="Nur Testinhalt.",
        target_group="minors",
        declarant_role="guardian",
        input_mode=input_mode,
        form_schema=[{"key": "parent_note", "type": "text", "label": "Online-Elternantwort", "required": True}]
        if input_mode == "either"
        else [],
    )
    definition.publish()
    profile = ConsentProfile.objects.create(participant=participant)
    admin = SuperUserFactory()
    signer = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetische Vertretung",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetischer Offline-Nachweis",
        verified_by=admin,
        verified_at=timezone.now(),
    )

    ConsentGuardianContact.objects.filter(pk=signer.pk).update(verification_basis="   ")
    whitespace_basis = kiosk_client.post(
        reverse("kiosk-consent"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "guardian_signer_name": signer.name,
            "attachment": SimpleUploadedFile("signed-current-form.pdf", valid_pdf(), "application/pdf"),
        },
    )
    assert whitespace_basis.status_code == 400
    assert "bestätigten Zuordnung" in whitespace_basis.content.decode()
    assert not ConsentSubmission.objects.exists()
    ConsentGuardianContact.objects.filter(pk=signer.pk).update(verification_basis="Synthetischer Offline-Nachweis")

    form_response = kiosk_client.get(reverse("kiosk-consent"))
    guardian_row = next(row for row in form_response.context["rows"] if row["definition"] == definition)
    assert guardian_row["can_upload"]
    html = form_response.content.decode()
    assert "Online-Elternantwort" not in html
    assert "Unterlage einreichen" in html
    assert 'name="attachment" accept="application/pdf,image/jpeg,image/png" required' in html
    assert signer.name not in form_response.content.decode()
    assert not signer.email or signer.email not in form_response.content.decode()

    wrong_signer = kiosk_client.post(
        reverse("kiosk-consent"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "guardian_signer_name": "Nicht zugeordnet",
            "attachment": SimpleUploadedFile("falsch.pdf", valid_pdf(), "application/pdf"),
        },
    )
    assert wrong_signer.status_code == 400
    body = wrong_signer.content.decode()
    assert f'href="#guardian-signer-{definition.pk}"' in body and "erneut" in body
    assert signer.name not in body and "Online-Elternantwort" not in body
    assert not ConsentSubmission.objects.exists()

    signature_attempt = kiosk_client.post(
        reverse("kiosk-consent"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "guardian_signer_name": signer.name,
            "signature": "[[[1, 1], [2, 2]]]",
            "attachment": SimpleUploadedFile("signed-current-form.pdf", valid_pdf(), "application/pdf"),
        },
    )
    assert signature_attempt.status_code == 400
    assert not ConsentSubmission.objects.exists()

    response = kiosk_client.post(
        reverse("kiosk-consent"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "guardian_signer_name": signer.name,
            "attachment": SimpleUploadedFile("signed-current-form.pdf", valid_pdf(), "application/pdf"),
        },
    )

    assert response.status_code == 302, response.content.decode()
    submission = ConsentSubmission.objects.get(profile=profile, definition=definition)
    assert submission.status == ConsentSubmission.Status.SUBMITTED
    assert submission.guardian_contact is None
    assert submission.guardian_signer_contact == signer
    assert submission.guardian_signer_name == signer.name
    assert submission.intake_source == "kiosk_upload"
    assert submission.paper_declarant_role == "guardian"
    assert submission.signature_strokes == []
    assert submission.attachment_content_type == "application/pdf"
    assert submission.guardian_recipient_digest is None
    from billing.consent_requirements import get_consent_requirements

    requirement = next(item for item in get_consent_requirements(participant) if item.definition == definition)
    assert requirement.status == ConsentSubmission.Status.SUBMITTED
    assert requirement.submission == submission


@pytest.mark.parametrize("contact_change", ["revoke", "delete"])
def test_minor_guardian_upload_rejects_signer_contact_changed_during_decode(kiosk_client, monkeypatch, contact_change):
    import billing.consent_views as consent_views

    participant = ParticipantFactory(birth_date=date(2010, 1, 1))
    participant.camp.starts_on = date(2026, 8, 1)
    participant.camp.save(update_fields=["starts_on"])
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="guardian_permission",
        version=1,
        title="Synthetische Unterlage",
        text="Nur Testinhalt.",
        target_group="minors",
        declarant_role="guardian",
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    definition.publish()
    profile = ConsentProfile.objects.create(participant=participant)
    signer = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetische Vertretung",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetischer Offline-Nachweis",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    original_validator = consent_views.validate_consent_payload

    def validate_then_change_contact(*args, **kwargs):
        payload = original_validator(*args, **kwargs)
        if contact_change == "revoke":
            ConsentGuardianContact.objects.filter(pk=signer.pk).update(status=ConsentGuardianContact.Status.REVOKED)
        else:
            ConsentGuardianContact.objects.filter(pk=signer.pk).delete()
        return payload

    monkeypatch.setattr(consent_views, "validate_consent_payload", validate_then_change_contact)
    response = kiosk_client.post(
        reverse("kiosk-consent"),
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "guardian_signer_name": signer.name,
            "attachment": SimpleUploadedFile("signed-current-form.pdf", valid_pdf(), "application/pdf"),
        },
    )

    assert response.status_code == 409
    assert "Vertretungszuordnung hat sich geändert" in response.content.decode()
    assert f'href="{reverse("kiosk-consent")}"' in response.content.decode()
    assert not ConsentSubmission.objects.exists()


@pytest.mark.parametrize(
    "filename,content_type,payload",
    [
        ("proof.exe", "application/pdf", b"%PDF-1.7"),
        ("proof.pdf", "text/plain", b"%PDF-1.7"),
        ("proof.pdf", "application/pdf", b"%PDF-not-a-valid-document"),
        ("proof.pdf", "application/pdf", b"x" * (10 * 1024 * 1024 + 1)),
    ],
)
def test_invalid_or_oversized_upload_renders_error_without_creating_submission(
    kiosk_client, filename, content_type, payload
):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)

    response = upload(kiosk_client, "kiosk", definition, payload, filename=filename, content_type=content_type)

    assert response.status_code == 400
    assert 'role="alert"' in response.content.decode()
    assert "Unterlage" in response.content.decode()
    assert not ConsentSubmission.objects.exists()


def test_upload_mode_requires_a_file_and_online_mode_rejects_one(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    upload_definition = published_definition(participant)
    online_definition = published_definition(participant, mode="online", key="online_only")

    missing = kiosk_client.post(
        reverse("kiosk-consent"),
        {"version": upload_definition.pk, "previous": 0, "accept": "yes"},
    )
    forbidden = upload(kiosk_client, "kiosk", online_definition, valid_pdf())

    assert missing.status_code == 400 and b"Unterlage" in missing.content
    assert forbidden.status_code == 400
    assert not ConsentSubmission.objects.exists()


@pytest.mark.parametrize(
    "filename,content_type,image_format",
    [
        ("proof.jpg", "image/jpeg", "JPEG"),
        ("proof.png", "image/png", "PNG"),
    ],
)
def test_upload_mode_accepts_decoded_jpeg_and_png(kiosk_client, filename, content_type, image_format):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    payload = valid_image(image_format)

    response = upload(kiosk_client, "kiosk", definition, payload, filename=filename, content_type=content_type)

    assert response.status_code == 302
    submission = ConsentSubmission.objects.get(definition=definition)
    assert bytes(submission.attachment_data) == payload
    assert submission.attachment_content_type == content_type


def test_consent_upload_reads_full_payload_once():
    from billing.consent_uploads import validate_consent_upload

    upload_file = CountingUpload("private.pdf", valid_pdf(), "application/pdf")

    payload, content_type = validate_consent_upload(upload_file)

    assert payload == upload_file.file.getvalue()
    assert content_type == "application/pdf"
    assert upload_file.full_reads == 1


@pytest.mark.django_db
def test_kiosk_upload_decoder_runs_outside_transaction(kiosk_client, monkeypatch):
    import billing.consent_payloads as consent_payloads

    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    original_validator = consent_payloads.validate_consent_upload
    atomic_depth = len(connection.atomic_blocks)

    def assert_unlocked(uploaded_file):
        assert len(connection.atomic_blocks) == atomic_depth
        return original_validator(uploaded_file)

    monkeypatch.setattr(consent_payloads, "validate_consent_upload", assert_unlocked)

    response = upload(kiosk_client, "kiosk", definition, valid_pdf())

    assert response.status_code == 302
    assert ConsentSubmission.objects.filter(definition=definition).count() == 1


@pytest.mark.django_db
def test_kiosk_upload_rechecks_current_version_after_decode(kiosk_client, monkeypatch):
    import billing.consent_payloads as consent_payloads

    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    original_validator = consent_payloads.validate_consent_upload

    def publish_new_version(uploaded_file):
        payload = original_validator(uploaded_file)
        newer = CampConsentDefinitionVersion.objects.create(
            camp=participant.camp,
            key=definition.key,
            version=2,
            kind=definition.kind,
            title="Updated synthetic version",
            text=definition.text,
            declarant_role=definition.declarant_role,
            input_mode=definition.input_mode,
        )
        newer.publish()
        return payload

    monkeypatch.setattr(consent_payloads, "validate_consent_upload", publish_new_version)

    response = upload(kiosk_client, "kiosk", definition, valid_pdf())

    assert response.status_code == 409
    assert not ConsentSubmission.objects.exists()


def test_either_mode_accepts_upload_alternative_with_required_online_schema(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(
        participant,
        mode="either",
        schema=[{"key": "answer", "type": "text", "label": "Antwort", "required": True}],
    )

    payload = valid_pdf()
    response = upload(kiosk_client, "kiosk", definition, payload)

    assert response.status_code == 302
    submission = ConsentSubmission.objects.get(definition=definition)
    assert bytes(submission.attachment_data) == payload
    assert submission.answers == {}


def test_either_mode_still_accepts_explicit_online_confirmation_for_optional_fields(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(
        participant,
        mode="either",
        schema=[{"key": "notes", "type": "textarea", "label": "Hinweis", "required": False}],
    )

    response = kiosk_client.post(
        reverse("kiosk-consent"),
        {"version": definition.pk, "previous": 0, "accept": "yes", "answer_notes": ""},
    )

    assert response.status_code == 302
    assert ConsentSubmission.objects.get(definition=definition).answers == {"notes": ""}


def test_either_mode_rejects_mixing_answer_values_with_an_uploaded_file(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(
        participant,
        mode="either",
        schema=[{"key": "answer", "type": "text", "label": "Antwort", "required": True}],
    )

    response = upload(kiosk_client, "kiosk", definition, valid_pdf(), answer_answer="Teilantwort")

    assert response.status_code == 400
    assert not ConsentSubmission.objects.exists()


def test_guardian_upload_cannot_be_submitted_as_the_participant(kiosk_client):
    participant = ParticipantFactory(birth_date="2010-01-01")
    participant.camp.starts_on = "2026-08-01"
    participant.camp.save(update_fields=["starts_on"])
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="guardian_document",
        version=1,
        title="Elternunterlage",
        text="Nur Testinhalt.",
        target_group="minors",
        declarant_role="guardian",
        input_mode="upload",
    )
    definition.publish()

    response = upload(kiosk_client, "kiosk", definition, valid_pdf())

    assert response.status_code == 400
    assert not ConsentSubmission.objects.exists()


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_guardian_attachment_is_hidden_from_participant_kiosk_but_available_to_admin(kiosk_client, client, prefix):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="guardian_document",
        version=1,
        title="Elternunterlage",
        text="Nur Testinhalt.",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    definition.publish()
    reviewer = SuperUserFactory()
    contact = ConsentGuardianContact.objects.create(
        profile=ConsentProfile.objects.create(participant=participant),
        name="Synthetische Vertretung",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetische Testgrundlage",
        verified_by=reviewer,
        verified_at=timezone.now(),
    )
    submission = ConsentSubmission.objects.create(
        profile=contact.profile,
        definition=definition,
        guardian_contact=contact,
        attachment_data=valid_pdf(),
        attachment_content_type="application/pdf",
    )

    kiosk_url = reverse(f"{prefix}-consent-submission-attachment", args=[submission.pk])
    assert kiosk_client.get(kiosk_url).status_code == 404
    kiosk_page = kiosk_client.get(reverse(f"{prefix}-consent"))
    assert kiosk_page.status_code == 200
    assert kiosk_url not in kiosk_page.content.decode()

    client.force_login(reviewer)
    admin_url = reverse("consent-submission-attachment", args=[participant.camp_id, submission.pk])
    admin_response = client.get(admin_url)
    assert admin_response.status_code == 200
    assert admin_response.content == bytes(submission.attachment_data)


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_submission_attachment_is_private_camp_scoped_and_has_safe_headers(kiosk_client, client, prefix):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    assert upload(kiosk_client, prefix, definition, valid_pdf()).status_code == 302
    submission = ConsentSubmission.objects.get(definition=definition)
    private_url = reverse(f"{prefix}-consent-submission-attachment", args=[submission.pk])

    response = kiosk_client.get(private_url)
    assert response.status_code == 200
    assert response.content == bytes(submission.attachment_data)
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == 'attachment; filename="unterlage-v1-r1.pdf"'
    assert response["X-Content-Type-Options"] == "nosniff"
    assert "private" in response["Cache-Control"] and "no-store" in response["Cache-Control"]
    assert response["Content-Security-Policy"] == "sandbox; default-src 'none'"

    other = ParticipantFactory(camp=participant.camp)
    authenticate(kiosk_client, other)
    assert kiosk_client.get(private_url).status_code == 404

    admin = SuperUserFactory()
    client.force_login(admin)
    admin_url = reverse("consent-submission-attachment", args=[participant.camp_id, submission.pk])
    assert client.get(admin_url).content == bytes(submission.attachment_data)
    client.logout()
    assert client.get(admin_url).status_code == 404
    client.force_login(admin)
    foreign = ParticipantFactory(camp=CampFactory(name="Anderes Testlager", year=2026))
    assert (
        client.get(reverse("consent-submission-attachment", args=[foreign.camp_id, submission.pk])).status_code == 404
    )

    CampFeatureOverride.objects.filter(camp=participant.camp, feature_id="consent").update(enabled=False)
    authenticate(kiosk_client, participant)
    assert kiosk_client.get(private_url).status_code == 404


def test_rejected_upload_resubmission_keeps_each_revision_bytes_immutable(kiosk_client, client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    assert upload(kiosk_client, "kiosk", definition, valid_pdf()).status_code == 302
    first = ConsentSubmission.objects.get(definition=definition)
    old_bytes = bytes(first.attachment_data)

    admin = SuperUserFactory()
    client.force_login(admin)
    review_url = reverse("consent-review", args=[participant.camp_id, first.pk])
    assert client.post(review_url, {"decision": "rejected", "reason": "Bitte aktualisieren."}).status_code == 302

    second_pdf = valid_pdf()
    assert upload(kiosk_client, "kiosk", definition, second_pdf, previous=first.pk).status_code == 302
    first.refresh_from_db()
    second = ConsentSubmission.objects.get(definition=definition, revision=2)
    assert bytes(first.attachment_data) == old_bytes
    assert bytes(second.attachment_data) == second_pdf
    with pytest.raises(ValidationError):
        first.attachment_data = b"changed"
        first.save()
    first.refresh_from_db()
    first.attachment_size += 1
    with pytest.raises(ValidationError, match="Unterlage"):
        first.save()
    review_page = client.get(reverse("consent-submissions", args=[participant.camp_id]))
    assert (
        reverse("consent-submission-attachment", args=[participant.camp_id, second.pk]) in review_page.content.decode()
    )
    assert "Frühere Einreichungen laden" in review_page.content.decode()
    history_page = client.get(reverse("consent-submissions", args=[participant.camp_id]), {"history": str(second.pk)})
    assert (
        reverse("consent-submission-attachment", args=[participant.camp_id, first.pk]) in history_page.content.decode()
    )
    assert (
        client.get(reverse("consent-submission-attachment", args=[participant.camp_id, first.pk])).content == old_bytes
    )


def test_camp_attachment_quota_counts_revisions_and_isolated_by_camp(kiosk_client, client):
    payload = valid_pdf()
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    second_participant = ParticipantFactory(camp=participant.camp)
    client.force_login(SuperUserFactory())

    with override_settings(CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES=len(payload)):
        assert upload(kiosk_client, "kiosk", definition, payload).status_code == 302
        first = ConsentSubmission.objects.get(profile__participant=participant, definition=definition)
        original_bytes = bytes(first.attachment_data)
        assert first.attachment_size == len(payload)
        assert (
            client.post(
                reverse("consent-review", args=[participant.camp_id, first.pk]),
                {"decision": "rejected", "reason": "Bitte aktualisieren."},
            ).status_code
            == 302
        )

        with transaction.atomic():
            with CaptureQueriesContext(connection) as quota_queries:
                Camp.objects.select_for_update().get(pk=participant.camp_id)
                lock_camp_attachment_quota(participant.camp_id)
                with pytest.raises(ConsentCampAttachmentQuotaExceeded):
                    enforce_camp_attachment_quota(participant.camp_id, len(payload))
        quota_sql = [query["sql"].lower() for query in quota_queries]
        sum_indexes = [index for index, query in enumerate(quota_sql) if "sum(" in query and "attachment_size" in query]
        assert sum_indexes, quota_sql
        sum_index = sum_indexes[0]
        if connection.vendor == "sqlite":
            camp_lock_index = next(
                index
                for index, query in enumerate(quota_sql)
                if query.startswith('update "billing_camp"') and '"is_active"' in query
            )
            assert camp_lock_index < sum_index
        else:
            assert any('"billing_camp"' in query and "for update" in query for query in quota_sql)
        assert "attachment_data" not in quota_sql[sum_index]

        authenticate(kiosk_client, participant)
        resubmission = upload(kiosk_client, "kiosk", definition, payload, previous=first.pk)
        assert resubmission.status_code == 302
        assert "Speicherbudget für Unterlagen" in kiosk_client.get(resubmission.url).content.decode()
        assert ConsentSubmission.objects.filter(definition=definition, profile=first.profile).count() == 1
        first.refresh_from_db()
        assert bytes(first.attachment_data) == original_bytes

        authenticate(kiosk_client, second_participant)
        second_profile_upload = upload(kiosk_client, "kiosk", definition, payload)
        assert second_profile_upload.status_code == 302
        assert "Speicherbudget für Unterlagen" in kiosk_client.get(second_profile_upload.url).content.decode()
        assert ConsentSubmission.objects.filter(definition=definition).count() == 1

        other_camp = CampFactory(name="Quota other camp", year=2026)
        other_participant = ParticipantFactory(camp=other_camp)
        CampFeatureOverride.objects.create(camp=other_participant.camp, feature_id="consent", enabled=True)
        other_definition = published_definition(other_participant, key="other-camp-upload")
        authenticate(kiosk_client, other_participant)
        other_camp_upload = upload(kiosk_client, "kiosk", other_definition, payload)
        assert other_camp_upload.status_code == 302
        assert ConsentSubmission.objects.filter(definition=other_definition).count() == 1


def test_attachment_size_backfill_uses_database_binary_length():
    participant = ParticipantFactory()
    definition = published_definition(participant)
    payload = valid_pdf()
    submission = ConsentSubmission.objects.create(
        profile=ConsentProfile.objects.create(participant=participant),
        definition=definition,
        attachment_data=payload,
        attachment_content_type="application/pdf",
    )
    ConsentSubmission.objects.filter(pk=submission.pk).update(attachment_size=0)
    migration = importlib.import_module("billing.migrations.0096_consent_attachment_size")

    migration.backfill_attachment_sizes(apps, SimpleNamespace(connection=connection))

    submission.refresh_from_db()
    assert submission.attachment_size == len(payload)
    assert bytes(submission.attachment_data) == payload


def test_repeated_upload_post_does_not_create_or_replace_submission(kiosk_client):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    first_pdf = valid_pdf()
    assert upload(kiosk_client, "kiosk", definition, first_pdf).status_code == 302
    assert upload(kiosk_client, "kiosk", definition, valid_pdf()).status_code == 302
    submission = ConsentSubmission.objects.get(definition=definition)
    assert ConsentSubmission.objects.filter(definition=definition).count() == 1
    assert bytes(submission.attachment_data) == first_pdf


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_stale_kiosk_file_error_does_not_offer_correction_for_a_superseded_attempt(kiosk_client, prefix):
    participant = ParticipantFactory()
    authenticate(kiosk_client, participant)
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    definition = published_definition(participant)
    saved = valid_pdf()
    assert upload(kiosk_client, prefix, definition, saved).status_code == 302

    # Another tab submits an invalid file from the old form. No correction of a different revision.
    result = upload(kiosk_client, prefix, definition, b"invalid")
    assert result.status_code == 409
    body = result.content.decode()
    assert f'href="{reverse(f"{prefix}-consent")}"' in body
    assert 'name="attachment"' not in body
    assert "Bitte wähle die Datei erneut aus" not in body
    assert bytes(ConsentSubmission.objects.get(definition=definition).attachment_data) == saved
