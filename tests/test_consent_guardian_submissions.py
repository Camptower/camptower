"""RED contract for guardian-only declaration submissions from the portal grant."""

from datetime import timedelta
from io import BytesIO

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfWriter
from pytest_django.asserts import assertContains, assertNotContains

from billing.consent_guardian_access import issue_guardian_access
from billing.consent_requirements import get_consent_requirements
from billing.kiosk_access import KIOSK_MODE_SESSION_KEY
from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    ConsentSubmission,
    Participant,
)
from tests.factories import CampFactory, SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session


def _guardian_setup(*, input_mode="online", key="guardian_declaration", version=1, form_schema=None):
    camp = CampFactory(name=f"Synthetisches Lager {key}", year=2027)
    camp.starts_on = timezone.localdate() + timedelta(days=14)
    camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    participant = Participant.objects.create(camp=camp, first_name="Mira", last_name="Synthetic")
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Guardian Synthetic",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic administrator review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key=key,
        version=version,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic guardian declaration",
        text="Synthetic test text only.",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        input_mode=input_mode,
        form_schema=form_schema or [],
    )
    definition.publish()
    return camp, participant, profile, contact, definition


def _portal_client(contact, definition):
    from django.test import Client

    issued = issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))
    client = Client()
    response = client.get(f"/guardian/access/{issued.ticket_id}/link/{issued.link_token}/")
    assert response.status_code == 303
    assert response["Location"] == "/guardian/access/confirm/"
    redeemed = client.post("/guardian/access/confirm/")
    assert redeemed.status_code == 303
    assert redeemed["Location"] == "/guardian/portal/"
    assert client.get("/guardian/portal/").status_code == 200
    return client, issued


def _valid_pdf() -> bytes:
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(output)
    return output.getvalue()


@pytest.mark.django_db
@pytest.mark.parametrize("input_mode", ["online", "either"])
def test_guardian_portal_submission_is_pending_and_records_verified_contact_not_child_self(input_mode):
    _, participant, profile, contact, definition = _guardian_setup(
        input_mode=input_mode,
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    )
    client, _ = _portal_client(contact, definition)

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "answer_contact_name": "Synthetische Vertretung",
        },
    )

    assert response.status_code == 302
    submission = ConsentSubmission.objects.get(profile=profile, definition=definition)
    assert submission.profile.participant_id == participant.pk
    assert submission.guardian_contact_id == contact.pk
    assert submission.answers == {"contact_name": "Synthetische Vertretung"}
    assert submission.signature_strokes == []
    assert submission.status == ConsentSubmission.Status.SUBMITTED
    assert submission.reviewed_at is None
    assert submission.reviewed_by_id is None
    requirement = next(item for item in get_consent_requirements(participant) if item.definition == definition)
    assert requirement.status == ConsentSubmission.Status.SUBMITTED
    assert requirement.role == "guardian"
    assert requirement.submission == submission


@pytest.mark.django_db
def test_guardian_submission_provenance_is_profile_scoped_and_immutable():
    _, _, profile, contact, definition = _guardian_setup()
    other_contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Second Guardian Synthetic",
        email="second-guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Separate synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    submission = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        guardian_contact=contact,
        answers={},
        status=ConsentSubmission.Status.SUBMITTED,
    )

    submission.guardian_contact = other_contact
    with pytest.raises(ValidationError):
        submission.save(update_fields=["guardian_contact"])

    submission.refresh_from_db()
    assert submission.guardian_contact_id == contact.pk


@pytest.mark.django_db
@pytest.mark.parametrize("input_mode", ["upload", "either"])
def test_guardian_portal_upload_reuses_private_attachment_validation_and_revision(input_mode):
    _, _, profile, contact, definition = _guardian_setup(input_mode=input_mode)
    client, _ = _portal_client(contact, definition)
    payload = _valid_pdf()

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "attachment": SimpleUploadedFile("synthetic-guardian.pdf", payload, "application/pdf"),
        },
    )

    assert response.status_code == 302
    submission = ConsentSubmission.objects.get(profile=profile, definition=definition)
    assert submission.guardian_contact_id == contact.pk
    assert submission.answers == {}
    assert bytes(submission.attachment_data) == payload
    assert submission.attachment_content_type == "application/pdf"
    assert submission.revision == 1
    assert submission.status == ConsentSubmission.Status.SUBMITTED
    assert submission.reviewed_at is None


@pytest.mark.django_db
def test_guardian_upload_decoder_runs_outside_transaction(monkeypatch):
    import billing.consent_payloads as consent_payloads

    _, _, profile, contact, definition = _guardian_setup(input_mode="upload")
    client, _ = _portal_client(contact, definition)
    original_validator = consent_payloads.validate_consent_upload
    atomic_depth = len(connection.atomic_blocks)

    def assert_unlocked(uploaded_file):
        assert len(connection.atomic_blocks) == atomic_depth
        return original_validator(uploaded_file)

    monkeypatch.setattr(consent_payloads, "validate_consent_upload", assert_unlocked)

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "attachment": SimpleUploadedFile("synthetic.pdf", _valid_pdf(), "application/pdf"),
        },
    )

    assert response.status_code == 302
    assert ConsentSubmission.objects.filter(profile=profile, definition=definition).count() == 1


@pytest.mark.django_db
def test_guardian_upload_rechecks_current_version_after_decode(monkeypatch):
    import billing.consent_payloads as consent_payloads

    _, _, profile, contact, definition = _guardian_setup(input_mode="upload")
    client, _ = _portal_client(contact, definition)
    original_validator = consent_payloads.validate_consent_upload

    def publish_new_version(uploaded_file):
        payload = original_validator(uploaded_file)
        newer = CampConsentDefinitionVersion.objects.create(
            camp=definition.camp,
            key=definition.key,
            version=2,
            kind=definition.kind,
            title="Updated synthetic guardian version",
            text=definition.text,
            declarant_role=definition.declarant_role,
            input_mode=definition.input_mode,
        )
        newer.publish()
        return payload

    monkeypatch.setattr(consent_payloads, "validate_consent_upload", publish_new_version)

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "attachment": SimpleUploadedFile("synthetic.pdf", _valid_pdf(), "application/pdf"),
        },
    )

    assert response.status_code == 302
    assert response["Location"] == "/guardian/access/code/"
    assert not ConsentSubmission.objects.filter(profile=profile, definition=definition).exists()


@pytest.mark.django_db
def test_guardian_portal_rejects_another_or_superseded_definition():
    _, _, _, contact, old_definition = _guardian_setup(
        key="same_guardian_rule",
        version=1,
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    )
    current_definition = CampConsentDefinitionVersion.objects.create(
        camp=old_definition.camp,
        key=old_definition.key,
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic newer version",
        text="Updated synthetic test text.",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        input_mode=CampConsentDefinitionVersion.InputMode.ONLINE,
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    )
    current_definition.publish()
    client, _ = _portal_client(contact, current_definition)

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(old_definition.pk),
            "previous": "0",
            "accept": "yes",
            "answer_contact_name": "Muss abgelehnt werden",
        },
    )

    assert response.wsgi_request.resolver_match.view_name == "consent-guardian-submit"
    assert response.status_code == 404
    assert not ConsentSubmission.objects.exists()


@pytest.mark.django_db
def test_portal_grant_for_old_version_is_discarded_after_new_version_is_published():
    _, _, profile, contact, old_definition = _guardian_setup(
        key="versioned_guardian_rule",
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    )
    client, _ = _portal_client(contact, old_definition)
    current_definition = CampConsentDefinitionVersion.objects.create(
        camp=old_definition.camp,
        key=old_definition.key,
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="New current declaration",
        text="New synthetic text.",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        input_mode=CampConsentDefinitionVersion.InputMode.ONLINE,
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}],
    )
    current_definition.publish()

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(old_definition.pk),
            "previous": "0",
            "accept": "yes",
            "answer_contact_name": "Muss abgelehnt werden",
        },
    )

    assert response.status_code == 302
    assert response["Location"] == "/guardian/access/code/"
    assert "consent_guardian_grant" not in client.session
    assert not ConsentSubmission.objects.filter(profile=profile, definition=old_definition).exists()


@pytest.mark.django_db
def test_revoked_guardian_portal_session_cannot_submit():
    _, _, profile, contact, definition = _guardian_setup(
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}]
    )
    client, _ = _portal_client(contact, definition)
    contact.status = ConsentGuardianContact.Status.REVOKED
    contact.save(update_fields=["status"])

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "answer_contact_name": "Muss abgelehnt werden",
        },
    )

    assert response.status_code == 302
    assert not ConsentSubmission.objects.filter(profile=profile, definition=definition).exists()
    assert "consent_guardian_grant" not in client.session


@pytest.mark.django_db
def test_guardian_resubmission_creates_new_pending_revision_without_approving_old_revision():
    _, _, profile, contact, definition = _guardian_setup(
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}]
    )
    first_reviewer = SuperUserFactory()
    old_submission = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=1,
        answers={"contact_name": "Vorherige Fassung"},
        status=ConsentSubmission.Status.REJECTED,
        reviewed_by=first_reviewer,
        reviewed_at=timezone.now(),
        rejection_reason="Bitte die aktuelle Angabe ergänzen.",
    )
    client, _ = _portal_client(contact, definition)

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": str(old_submission.pk),
            "accept": "yes",
            "answer_contact_name": "Neue synthetische Angabe",
        },
    )

    assert response.status_code == 302
    old_submission.refresh_from_db()
    new_submission = ConsentSubmission.objects.get(profile=profile, definition=definition, revision=2)
    assert old_submission.status == ConsentSubmission.Status.REJECTED
    assert old_submission.answers == {"contact_name": "Vorherige Fassung"}
    assert old_submission.reviewed_by_id == first_reviewer.pk
    assert old_submission.rejection_reason == "Bitte die aktuelle Angabe ergänzen."
    assert new_submission.guardian_contact_id == contact.pk
    assert new_submission.answers == {"contact_name": "Neue synthetische Angabe"}
    assert new_submission.status == ConsentSubmission.Status.SUBMITTED
    assert new_submission.reviewed_at is None
    assert new_submission.reviewed_by_id is None


@pytest.mark.django_db
def test_legacy_self_approval_does_not_hide_or_block_guardian_submission():
    _, participant, profile, contact, definition = _guardian_setup(
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}]
    )
    old_self_submission = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=1,
        answers={"contact_name": "Historischer eigener Datensatz"},
        status=ConsentSubmission.Status.APPROVED,
        reviewed_by=SuperUserFactory(),
        reviewed_at=timezone.now(),
    )
    requirement = next(item for item in get_consent_requirements(participant) if item.definition == definition)
    assert requirement.status == "pending"
    assert requirement.submission is None
    client, _ = _portal_client(contact, definition)
    parent_portal = client.get("/guardian/portal/")
    assert parent_portal.status_code == 200
    assert "Status: Freigegeben" not in parent_portal.content.decode()
    assertContains(parent_portal, '<button class="button" type="submit">Erklärung einreichen</button>', html=True)

    response = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": str(old_self_submission.pk),
            "accept": "yes",
            "answer_contact_name": "Explizite Vertretung",
        },
    )

    assert response.status_code == 302
    old_self_submission.refresh_from_db()
    guardian_submission = ConsentSubmission.objects.get(profile=profile, definition=definition, revision=2)
    assert old_self_submission.status == ConsentSubmission.Status.APPROVED
    assert old_self_submission.guardian_contact_id is None
    assert guardian_submission.guardian_contact_id == contact.pk
    assert guardian_submission.status == ConsentSubmission.Status.SUBMITTED


@pytest.mark.django_db
def test_guardian_submission_rejects_missing_required_answers_and_invalid_pdf():
    _, _, profile, contact, online_definition = _guardian_setup(
        key="required_guardian_answers",
        form_schema=[
            {"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True},
            {"key": "note", "type": "textarea", "label": "Hinweis", "required": False},
        ],
    )
    client, _ = _portal_client(contact, online_definition)
    missing_answer = client.post(
        "/guardian/portal/submit/",
        {
            "version": str(online_definition.pk),
            "previous": "0",
            "accept": "yes",
            "answer_note": "Synthetischer Hinweis",
        },
    )
    assert missing_answer.status_code == 422
    assert b'href="#guardian-answer-contact_name"' in missing_answer.content
    assert b"Synthetischer Hinweis" in missing_answer.content
    assert not ConsentSubmission.objects.filter(profile=profile, definition=online_definition).exists()

    _, _, upload_profile, upload_contact, upload_definition = _guardian_setup(
        key="invalid_guardian_upload", input_mode="upload"
    )
    upload_client, _ = _portal_client(upload_contact, upload_definition)
    invalid_pdf = upload_client.post(
        "/guardian/portal/submit/",
        {
            "version": str(upload_definition.pk),
            "previous": "0",
            "accept": "yes",
            "attachment": SimpleUploadedFile("invalid.pdf", b"%PDF-1.7\nnot a real PDF", "application/pdf"),
        },
    )
    assert invalid_pdf.status_code == 422
    assert b'href="#guardian-attachment"' in invalid_pdf.content
    assert "Datei erneut" in invalid_pdf.content.decode()
    assert not ConsentSubmission.objects.filter(profile=upload_profile, definition=upload_definition).exists()


@pytest.mark.django_db
def test_camp_admin_review_shows_the_guardian_submitter_for_a_pending_revision():
    camp, _, profile, contact, definition = _guardian_setup()
    ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=1,
        guardian_contact=contact,
        status=ConsentSubmission.Status.SUBMITTED,
    )
    from django.test import Client

    client = Client()
    client.force_login(SuperUserFactory())

    response = client.get(reverse("consent-submissions", args=[camp.pk]))

    assert response.status_code == 200
    body = response.content.decode()
    assert "Einreichende Vertretung: Guardian Synthetic" in body
    assert "guardian@example.test" in body
    settings = client.get(reverse("consent-rules-manage", args=[camp.pk]))
    assert settings.status_code == 200
    assert b"guardian@example.test" not in settings.content


@pytest.mark.django_db
def test_guardian_portal_shows_status_but_not_another_contact_answers():
    _, _, profile, contact, definition = _guardian_setup(
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}]
    )
    other_contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Different Synthetic Guardian",
        email="different-guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Separate synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=1,
        guardian_contact=other_contact,
        answers={"contact_name": "Private answer from different contact"},
        status=ConsentSubmission.Status.SUBMITTED,
    )
    client, _ = _portal_client(contact, definition)

    response = client.get("/guardian/portal/")

    body = response.content.decode()
    assert response.status_code == 200
    assert "Status: In Prüfung" in body
    assert "Stand der Einreichung" in body and "deine Einreichung" not in body
    assert "Private answer from different contact" not in body
    assert "Different Synthetic Guardian" not in body
    assert "different-guardian@example.test" not in body
    assert "Gespeicherte Angaben" not in body
    assertNotContains(response, '<button class="button" type="submit">Erklärung einreichen</button>', html=True)


@pytest.mark.django_db
def test_contact_revoke_permanently_invalidates_old_portal_grant_after_reverification():
    from django.test import Client

    camp, _participant, _profile, contact, definition = _guardian_setup(
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}]
    )
    portal, old_invite = _portal_client(contact, definition)
    old_grant = dict(portal.session["consent_guardian_grant"])
    unused_invite = issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))

    admin = Client()
    admin.force_login(SuperUserFactory())
    from tests.test_consent_guardians import _confirm_revocation

    revoke = _confirm_revocation(
        admin,
        f"/camps/{camp.pk}/consent/guardians/",
        {"action": "revoke", "contact_id": str(contact.pk)},
    )
    assert revoke.status_code == 302

    # An old form may still hold a verified instance in memory.
    assert contact.status == ConsentGuardianContact.Status.VERIFIED
    with pytest.raises(ValidationError, match="nicht reaktiviert"):
        contact.save(update_fields=["status"])
    contact.refresh_from_db()
    assert contact.status == ConsentGuardianContact.Status.REVOKED

    # A later verification must not revive credentials created before revocation.
    ConsentGuardianContact.objects.filter(pk=contact.pk).update(
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Neue synthetische Prüfung",
        verified_by_id=admin.session["_auth_user_id"],
        verified_at=timezone.now(),
    )
    get_response = portal.get("/guardian/portal/")
    portal.session["consent_guardian_grant"] = old_grant
    portal.session.save()
    post_response = portal.post(
        "/guardian/portal/submit/",
        {
            "version": str(definition.pk),
            "previous": "0",
            "accept": "yes",
            "answer_contact_name": "Synthetische Altberechtigung",
        },
    )
    assert get_response.status_code == 302
    assert get_response["Location"] == "/guardian/access/code/"
    assert post_response.status_code == 302
    assert post_response["Location"] == "/guardian/access/code/"
    assert not ConsentSubmission.objects.filter(guardian_contact=contact).exists()
    invalidated_old_invite = ConsentGuardianInvite.objects.get(pk=old_invite.ticket_id)
    assert invalidated_old_invite.consumed_at is not None
    assert invalidated_old_invite.invalidated_at is not None
    invalidated_unused_invite = ConsentGuardianInvite.objects.get(pk=unused_invite.ticket_id)
    assert invalidated_unused_invite.consumed_at is None
    assert invalidated_unused_invite.revoked_at is not None
    assert invalidated_unused_invite.invalidated_at is not None

    fresh_portal, fresh_invite = _portal_client(contact, definition)
    assert fresh_invite.ticket_id != old_invite.ticket_id
    assert fresh_portal.get("/guardian/portal/").status_code == 200


@pytest.mark.django_db
def test_admin_ticket_revoke_invalidates_a_consumed_portal_grant():
    from django.test import Client

    camp, _participant, _profile, _contact, _definition = _guardian_setup()
    portal, invite = _portal_client(_contact, _definition)
    admin = Client()
    admin.force_login(SuperUserFactory())
    admin_page = admin.get(f"/camps/{camp.pk}/consent/guardians/")
    assert admin_page.status_code == 200
    assert "Zugang widerrufen" in admin_page.content.decode()

    from tests.test_consent_guardians import _confirm_revocation

    response = _confirm_revocation(
        admin,
        f"/camps/{camp.pk}/consent/guardians/",
        {"action": "revoke_invitation", "ticket_id": str(invite.ticket_id)},
    )

    assert response.status_code == 302
    invalidated_invite = ConsentGuardianInvite.objects.get(pk=invite.ticket_id)
    assert invalidated_invite.consumed_at is not None
    assert invalidated_invite.invalidated_at is not None
    portal_response = portal.get("/guardian/portal/")
    assert portal_response.status_code == 302
    assert portal_response["Location"] == "/guardian/access/code/"


@pytest.mark.django_db
def test_camp_quota_is_shared_between_kiosk_and_guardian_uploads(kiosk_client):
    camp, participant, profile, contact, guardian_definition = _guardian_setup(input_mode="upload")
    payload = _valid_pdf()
    own_definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="participant-upload",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic self declaration",
        text="Synthetic test text only.",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.SELF,
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    own_definition.publish()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    with override_settings(CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES=len(payload)):
        self_response = kiosk_client.post(
            reverse("kiosk-consent"),
            {
                "version": str(own_definition.pk),
                "previous": "0",
                "accept": "yes",
                "attachment": SimpleUploadedFile("self.pdf", payload, "application/pdf"),
            },
        )
        assert self_response.status_code == 302
        self_submission = ConsentSubmission.objects.get(profile=profile, definition=own_definition)
        assert self_submission.attachment_size == len(payload)

        portal, _invite = _portal_client(contact, guardian_definition)
        guardian_response = portal.post(
            "/guardian/portal/submit/",
            {
                "version": str(guardian_definition.pk),
                "previous": "0",
                "accept": "yes",
                "attachment": SimpleUploadedFile("guardian.pdf", payload, "application/pdf"),
            },
        )

    assert guardian_response.status_code == 302
    assert "Speicherbudget für Unterlagen" in portal.get(guardian_response.url).content.decode()
    self_submission.refresh_from_db()
    assert bytes(self_submission.attachment_data) == payload
    assert not ConsentSubmission.objects.filter(guardian_contact=contact, definition=guardian_definition).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("channel", ["remote", "paper", "kiosk", "central-kiosk"])
def test_revoking_approved_guardian_allows_verified_replacement_same_version(kiosk_client, client, channel):
    camp, participant, profile, contact, definition = _guardian_setup(input_mode="either")
    reviewer = SuperUserFactory()
    original_portal, old_ticket = _portal_client(contact, definition)
    original = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        guardian_contact=contact,
        status=ConsentSubmission.Status.APPROVED,
        reviewed_by=reviewer,
        reviewed_at=timezone.now(),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "central" if channel == "central-kiosk" else "private"
    session.save()
    prefix = "central-kiosk" if channel == "central-kiosk" else "kiosk"
    home_url = reverse(f"{prefix}-home")
    consent_url = reverse(f"{prefix}-consent")
    assert kiosk_client.get(home_url).status_code == 200
    client.force_login(reviewer)
    from tests.test_consent_guardians import _confirm_revocation

    revoke = _confirm_revocation(
        client,
        reverse("consent-guardian-contacts", args=[camp.pk]),
        {
            "action": "revoke",
            "contact_id": str(contact.pk),
        },
    )
    assert revoke.status_code == 302
    assert ConsentGuardianInvite.objects.get(pk=old_ticket.ticket_id).invalidated_at is not None
    assert original_portal.get(reverse("consent-guardian-portal")).status_code == 302
    assert get_consent_requirements(participant)[0].status == "pending"
    assert kiosk_client.get(home_url).url == consent_url
    assert kiosk_client.get(consent_url).status_code == 200

    reverification = client.post(
        reverse("consent-guardian-contacts", args=[camp.pk]),
        {
            "action": "verify",
            "contact_id": str(contact.pk),
            "verification_basis": "Neue synthetische Prüfung",
        },
    )
    assert reverification.status_code == 400
    assert get_consent_requirements(participant)[0].status == "pending"

    replacement = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Andere synthetische Vertretung",
        email="replacement@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Neue synthetische Zuordnung",
        verified_by=reviewer,
        verified_at=timezone.now(),
    )
    if channel == "remote":
        replacement_portal, _ = _portal_client(replacement, definition)
        portal_page = replacement_portal.get(reverse("consent-guardian-portal"))
        assert portal_page.context["can_submit"] is True
        assert portal_page.context["submission"] is None
        assert portal_page.context["previous_submission"] == original.pk
        submitted = replacement_portal.post(
            reverse("consent-guardian-submit"),
            {"version": str(definition.pk), "previous": str(original.pk), "accept": "yes"},
        )
    elif channel == "paper":
        submitted = client.post(
            reverse("consent-paper-intake", args=[camp.pk]),
            {
                "subject": f"participant:{participant.pk}",
                "definition": definition.pk,
                "declarant_role": "guardian",
                "guardian_contact": replacement.pk,
                "attachment": SimpleUploadedFile("signed.pdf", _valid_pdf(), "application/pdf"),
            },
        )
    else:
        submitted = kiosk_client.post(
            consent_url,
            {
                "version": str(definition.pk),
                "previous": str(original.pk),
                "accept": "yes",
                "guardian_signer_name": replacement.name,
                "attachment": SimpleUploadedFile("signed.pdf", _valid_pdf(), "application/pdf"),
            },
        )
    assert submitted.status_code == 302
    new = ConsentSubmission.objects.get(profile=profile, definition=definition, revision=2)
    if channel in {"kiosk", "central-kiosk"}:
        assert new.guardian_signer_contact_id == replacement.pk
        assert new.guardian_contact_id is None
    else:
        assert new.guardian_contact_id == replacement.pk
    assert get_consent_requirements(participant)[0].status == "submitted"
    assert kiosk_client.get(home_url).url == consent_url

    approve = client.post(reverse("consent-review", args=[camp.pk, new.pk]), {"decision": "approved"})
    assert approve.status_code == 302
    assert kiosk_client.get(home_url).status_code == 200
    original.refresh_from_db()
    assert original.status == ConsentSubmission.Status.APPROVED
    assert original.guardian_contact_id == contact.pk


@pytest.mark.django_db
def test_guardian_reads_downloads_and_submits_a_published_pdf_only_declaration():
    camp, _, profile, contact, original = _guardian_setup(input_mode="upload")
    document = _valid_pdf()
    version = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key=original.key,
        version=2,
        kind=original.kind,
        declarant_role=original.declarant_role,
        title="Synthetische PDF-Erklärung",
        text="",
        input_mode="upload",
        pdf_data=document,
    )
    version.publish()
    client, _ = _portal_client(contact, version)
    preview = f"/guardian/portal/pdf/{version.pk}/"
    download = f"/guardian/portal/pdf/{version.pk}/download/"
    html = client.get("/guardian/portal/").content
    assert preview.encode() in html and b'data-pdf-preview="true"' in html
    assert download.encode() in html
    for url, mode in [(preview, "inline"), (download, "attachment")]:
        result = client.get(url)
        assert result.status_code == 200
        assert result.content == document
        assert result["Content-Type"] == "application/pdf"
        assert result["Content-Disposition"] == f'{mode}; filename="erklaerung-v2.pdf"'
        assert "no-store" in result["Cache-Control"]
        assert result["Referrer-Policy"] == "no-referrer"
        assert result["X-Content-Type-Options"] == "nosniff"
    inline = client.get(preview)
    assert inline["X-Frame-Options"] == "SAMEORIGIN"
    assert inline["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'self'"
    assert type(client)().get(preview).status_code == 404
    another = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="another_guardian_declaration",
        version=1,
        kind=version.kind,
        declarant_role=version.declarant_role,
        title="Andere synthetische Erklärung",
        text="",
        input_mode="upload",
        pdf_data=document,
    )
    another.publish()
    assert client.get(f"/guardian/portal/pdf/{another.pk}/").status_code == 404
    assert client.get(f"/guardian/portal/pdf/{another.pk}/download/").status_code == 404
    assert (
        client.post(
            "/guardian/portal/submit/",
            {
                "version": str(version.pk),
                "previous": "0",
                "accept": "yes",
                "attachment": SimpleUploadedFile("erklaerung.pdf", document, content_type="application/pdf"),
            },
        ).status_code
        == 302
    )
    assert (
        ConsentSubmission.objects.get(profile=profile, definition=version).status == ConsentSubmission.Status.SUBMITTED
    )

    override = CampFeatureOverride.objects.get(camp=camp, feature_id="consent")
    override.enabled = False
    override.save(update_fields=["enabled"])
    assert client.get(preview).status_code == 404
    override.enabled = True
    override.save(update_fields=["enabled"])
    replacement = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key=version.key,
        version=3,
        kind=version.kind,
        declarant_role=version.declarant_role,
        title=version.title,
        text="",
        input_mode="upload",
        pdf_data=document,
    )
    replacement.publish()
    assert client.get(preview).status_code == 404
    client, issued = _portal_client(contact, replacement)
    ConsentGuardianInvite.objects.filter(pk=issued.ticket_id).update(invalidated_at=timezone.now())
    assert client.get(f"/guardian/portal/pdf/{replacement.pk}/download/").status_code == 404


@pytest.mark.django_db
def test_portal_recovers_mixed_payload_without_resubmitting_or_echoing_secrets():
    _, _, profile, contact, definition = _guardian_setup(
        input_mode="either",
        form_schema=[{"key": "note", "type": "text", "label": "Anmerkung", "required": True}],
    )
    portal, invite = _portal_client(contact, definition)
    url = "/guardian/portal/submit/"
    data = {
        "version": definition.pk,
        "previous": "0",
        "accept": "yes",
        "answer_note": "Abholung <Test>",
    }
    result = portal.post(
        url,
        {
            **data,
            "attachment": SimpleUploadedFile("privat.pdf", _valid_pdf(), "application/pdf"),
            "answer_unknown": "Fremdes Feld",
        },
    )
    assert result.status_code == 400
    text = result.content.decode()
    assert "no-store" in result["Cache-Control"] and result["Referrer-Policy"] == "strict-origin"
    assert 'href="#guardian-attachment"' in text and "erneut" in text
    assert 'value="Abholung &lt;Test&gt;"' in text and "Fremdes Feld" not in text
    assert "privat.pdf" not in text
    assert not ConsentSubmission.objects.filter(profile=profile).exists()
    assert portal.post(url, data).status_code == 302
    conflict = portal.post(url, data)
    assert conflict.status_code == 409
    body = conflict.content.decode()
    assert 'href="/guardian/portal/"' in body
    assert not any(secret in body for secret in (invite.email_code, str(invite.ticket_id), "Abholung &lt;Test&gt;"))
    assert "no-store" in conflict["Cache-Control"]
    assert ConsentSubmission.objects.get(profile=profile).answers == {"note": "Abholung <Test>"}


@pytest.mark.django_db
def test_portal_does_not_redisplay_bound_answers_if_grant_is_revoked_during_validation(monkeypatch):
    from billing import consent_guardian_portal

    _, _, _, contact, definition = _guardian_setup(
        input_mode="either",
        form_schema=[
            {"key": "note", "type": "text", "label": "Hinweis", "required": True},
        ],
    )
    portal, invite = _portal_client(contact, definition)
    validate = consent_guardian_portal.validate_consent_payload

    def revoke_then_reject(*args, **kwargs):
        ConsentGuardianInvite.objects.filter(pk=invite.ticket_id).update(invalidated_at=timezone.now())
        return validate(*args, **kwargs)

    monkeypatch.setattr(consent_guardian_portal, "validate_consent_payload", revoke_then_reject)
    result = portal.post(
        "/guardian/portal/submit/",
        {
            "version": definition.pk,
            "previous": "0",
            "accept": "yes",
            "answer_note": "Vertraulich",
            "attachment": SimpleUploadedFile("scan.pdf", _valid_pdf(), "application/pdf"),
        },
    )
    assert result.status_code == 302 and result.url == "/guardian/access/code/"
    assert "Vertraulich" not in result.content.decode()
    assert "consent_guardian_grant" not in portal.session
    assert not ConsentSubmission.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("field_key", ["attachment", "items"])
def test_portal_keeps_online_field_errors_separate_from_file_and_general_errors(field_key):
    _, _, _, contact, definition = _guardian_setup(
        input_mode="either",
        form_schema=[
            {"key": field_key, "type": "text", "label": "Anmerkung", "required": True},
        ],
    )
    portal, _ = _portal_client(contact, definition)
    url = "/guardian/portal/submit/"
    data = {"version": definition.pk, "previous": "0", "accept": "yes", f"answer_{field_key}": ""}
    response = portal.post(url, data)
    assert response.status_code == 422
    text = response.content.decode()
    assert f'href="#guardian-answer-{field_key}"' in text
    assert 'href="#guardian-attachment"' not in text
    assert 'id="guardian-attachment-error"' not in text
    response = portal.post(url, {**data, "attachment": SimpleUploadedFile("leer.txt", b"test", "text/plain")})
    assert response.status_code == 422
    text = response.content.decode()
    assert 'href="#guardian-attachment"' in text
    assert f'href="#guardian-answer-{field_key}"' not in text
    assert not ConsentSubmission.objects.exists()
