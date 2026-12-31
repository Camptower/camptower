"""Leadership review and resubmission lifecycle for camp consent records."""

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentProfile,
    ConsentSubmission,
)
from tests.factories import CampFactory, ParticipantFactory, SuperUserActorFactory
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db


def make_published_definition(camp, *, version=1):
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="camp-rules",
        version=version,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title=f"Lagerregeln v{version}",
        text=f"Regeltext Version {version}",
    )
    definition.publish()
    return definition


def make_submission(participant, definition, *, revision=1, signature_strokes=None):
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    return ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=revision,
        signature_strokes=signature_strokes or [],
    )


def review_url(camp, submission):
    return f"/camps/{camp.pk}/consent/review/{submission.pk}/"


def kiosk_sign_in(client, participant):
    session = client.session
    authenticate_kiosk_session(session, participant)
    session.save()


def test_admin_can_approve_latest_pending_submission(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    definition = make_published_definition(camp)
    submission = make_submission(participant, definition)
    client.force_login(SuperUserActorFactory())

    response = client.post(review_url(camp, submission), {"decision": "approved"})

    assert response.status_code in {200, 302}
    submission.refresh_from_db()
    assert submission.status == ConsentSubmission.Status.APPROVED
    assert submission.reviewed_at is not None
    assert submission.reviewed_by_id == int(client.session.get("_auth_user_id"))
    assert submission.rejection_reason == ""
    assert not mail.outbox


def test_review_resume_preserves_filtered_position_across_ten_decisions(client):
    camp = CampFactory()
    definition = make_published_definition(camp)
    for _ in range(12):
        make_submission(ParticipantFactory(camp=camp), definition)
    client.force_login(SuperUserActorFactory())
    path = reverse("consent-submissions", args=[camp.pk])
    response = client.get(path, {"status": "submitted", "page": 1})

    for _ in range(10):
        before = list(response.context["submissions"])
        submitted = before[1]
        assert response.context["status_filter"] == "submitted"
        response = client.post(
            review_url(camp, submitted),
            {"decision": "approved", "return_status": "submitted", "return_page": "1", "return_position": "1"},
            follow=True,
        )
        assert response.status_code == 200
        assert response.request["PATH_INFO"] == path
        assert response.context["status_filter"] == "submitted"
        assert response.context["page_obj"].number == 1
        assert response.context["resume_submission_id"] == before[2].pk
        assert [row.pk for row in response.context["submissions"]] == [row.pk for row in before if row != submitted]
        submitted.refresh_from_db()
        assert submitted.status == ConsentSubmission.Status.APPROVED


def test_admin_cannot_approve_kiosk_upload_after_signer_assignment_is_revoked(client):
    from billing.models import ConsentGuardianContact

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, birth_date="2010-01-01")
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-permission",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    definition.publish()
    profile = ConsentProfile.objects.create(participant=participant)
    signer = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetische Vertretung",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetische Prüfung",
        verified_by=SuperUserActorFactory(),
        verified_at=timezone.now(),
    )
    submission = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        attachment_data=b"validated-private-file",
        attachment_content_type="application/pdf",
        guardian_signer_contact=signer,
        guardian_signer_name=signer.name,
        intake_source=ConsentSubmission.IntakeSource.KIOSK_UPLOAD,
        paper_declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    unowned_profile = ConsentProfile(pk=profile.pk)
    unowned_submission = ConsentSubmission(
        profile=unowned_profile,
        definition=definition,
        attachment_data=b"validated-private-file",
        attachment_content_type="application/pdf",
        guardian_signer_contact=signer,
        guardian_signer_name=signer.name,
        intake_source=ConsentSubmission.IntakeSource.KIOSK_UPLOAD,
        paper_declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    with pytest.raises(ValidationError):
        unowned_submission.clean()
    signer.status = ConsentGuardianContact.Status.REVOKED
    signer.save(update_fields=["status"])
    client.force_login(SuperUserActorFactory())

    response = client.post(review_url(camp, submission), {"decision": "approved"})

    assert response.status_code == 409
    submission.refresh_from_db()
    assert submission.status == ConsentSubmission.Status.SUBMITTED


def test_rejection_notifies_only_the_current_verified_submitting_guardian(
    client, settings, monkeypatch, django_capture_on_commit_callbacks
):
    from billing.models import ConsentGuardianContact, EmailConfiguration

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic administrator review",
        verified_by=SuperUserActorFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-test",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Private declaration title",
        text="Private declaration text",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(profile=profile, definition=definition, guardian_contact=contact)
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "camp@example.test"
    config.save()
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    monkeypatch.setattr("billing.consent_review_notifications._smtp_connection", lambda _config: None)
    client.force_login(SuperUserActorFactory())

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            review_url(camp, submission),
            {"decision": "rejected", "reason": "Private rejection reason"},
        )

    assert response.status_code == 302
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["guardian@example.test"]
    assert message.subject == "Aktualisierung zu einer eingereichten Erklärung"
    assert "Private" not in message.body
    assert "Private declaration title" not in message.body


def test_rejection_delivery_failure_does_not_break_saved_decision(client, settings, monkeypatch):
    from billing.models import ConsentGuardianContact, EmailConfiguration

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic administrator review",
        verified_by=SuperUserActorFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-test",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic guardian declaration",
        text="Synthetic text",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(profile=profile, definition=definition, guardian_contact=contact)
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "camp@example.test"
    config.save()
    monkeypatch.setattr(
        "billing.consent_review_notifications._smtp_connection", lambda _config: (_ for _ in ()).throw(OSError())
    )
    client.force_login(SuperUserActorFactory())

    response = client.post(review_url(camp, submission), {"decision": "rejected", "reason": "Synthetic reason"})

    assert response.status_code == 302
    submission.refresh_from_db()
    assert submission.status == ConsentSubmission.Status.REJECTED


def test_rejection_does_not_notify_self_submission(client, settings, monkeypatch, django_capture_on_commit_callbacks):
    from billing.models import EmailConfiguration

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, email="not-verified@example.test")
    definition = make_published_definition(camp)
    submission = make_submission(participant, definition)
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "camp@example.test"
    config.save()
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    monkeypatch.setattr("billing.consent_review_notifications._smtp_connection", lambda _config: None)
    client.force_login(SuperUserActorFactory())

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(review_url(camp, submission), {"decision": "rejected", "reason": "Synthetic reason"})

    assert response.status_code == 302
    assert not mail.outbox


def test_rolled_back_rejection_does_not_send_notice(client, settings, monkeypatch):
    from billing.models import ConsentGuardianContact, EmailConfiguration

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic administrator review",
        verified_by=SuperUserActorFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-test",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic guardian declaration",
        text="Synthetic text",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(profile=profile, definition=definition, guardian_contact=contact)
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "camp@example.test"
    config.save()
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    monkeypatch.setattr("billing.consent_review_notifications._smtp_connection", lambda _config: None)
    client.force_login(SuperUserActorFactory())

    with transaction.atomic():
        response = client.post(review_url(camp, submission), {"decision": "rejected", "reason": "Synthetic reason"})
        assert response.status_code == 302
        transaction.set_rollback(True)

    submission.refresh_from_db()
    assert submission.status == ConsentSubmission.Status.SUBMITTED
    assert not mail.outbox


def test_changed_and_reverified_guardian_address_does_not_receive_old_submission_notice(
    client, settings, monkeypatch, django_capture_on_commit_callbacks
):
    from billing.models import ConsentGuardianContact, EmailConfiguration

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    verifier = SuperUserActorFactory()
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian-old@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic administrator review",
        verified_by=verifier,
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-test",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic guardian declaration",
        text="Synthetic text",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(profile=profile, definition=definition, guardian_contact=contact)
    original_digest = submission.guardian_recipient_digest
    assert original_digest
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "camp@example.test"
    config.save()
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    monkeypatch.setattr("billing.consent_review_notifications._smtp_connection", lambda _config: None)
    client.force_login(SuperUserActorFactory())

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        response = client.post(review_url(camp, submission), {"decision": "rejected", "reason": "Synthetic reason"})
    assert response.status_code == 302
    assert len(callbacks) == 1
    contact.email = "guardian-new@example.test"
    contact.verified_at = timezone.now()
    contact.verification_basis = "Synthetic re-verification of new address"
    contact.save(update_fields=["email", "verified_at", "verification_basis"])

    for callback in callbacks:
        callback()

    submission.refresh_from_db()
    assert submission.guardian_recipient_digest == original_digest
    assert not mail.outbox


def test_legacy_guardian_submission_without_address_binding_is_not_emailed(
    client, settings, monkeypatch, django_capture_on_commit_callbacks
):
    from billing.models import ConsentGuardianContact, EmailConfiguration

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic administrator review",
        verified_by=SuperUserActorFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-test",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic guardian declaration",
        text="Synthetic text",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(profile=profile, definition=definition, guardian_contact=contact)
    ConsentSubmission.objects.filter(pk=submission.pk).update(guardian_recipient_digest=None)
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "camp@example.test"
    config.save()
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    monkeypatch.setattr("billing.consent_review_notifications._smtp_connection", lambda _config: None)
    client.force_login(SuperUserActorFactory())

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = client.post(review_url(camp, submission), {"decision": "rejected", "reason": "Synthetic reason"})

    assert response.status_code == 302
    assert not callbacks
    assert not mail.outbox


def test_admin_records_scanned_paper_against_current_requirement(client):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from reportlab.pdfgen.canvas import Canvas

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel-form",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Einverständnis",
        text="Synthetischer Text",
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    definition.publish()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    output = BytesIO()
    pdf = Canvas(output)
    pdf.drawString(40, 100, "Synthetischer Papiernachweis")
    pdf.save()
    client.force_login(SuperUserActorFactory())

    response = client.post(
        reverse("consent-paper-intake", args=[camp.pk]),
        {
            "subject": f"participant:{participant.pk}",
            "definition": definition.pk,
            "declarant_role": "self",
            "attachment": SimpleUploadedFile("scan.pdf", output.getvalue(), "application/pdf"),
        },
    )

    assert response.status_code == 302
    submission = ConsentSubmission.objects.get(definition=definition)
    assert submission.profile.participant_id == participant.pk
    assert bytes(submission.attachment_data).startswith(b"%PDF-")
    assert submission.intake_source == ConsentSubmission.IntakeSource.PAPER
    assert submission.paper_declarant_role == "self"
    assert submission.received_by_id == int(client.session.get("_auth_user_id"))

    duplicate = client.post(
        reverse("consent-paper-intake", args=[camp.pk]),
        {
            "subject": f"participant:{participant.pk}",
            "definition": definition.pk,
            "declarant_role": "self",
            "attachment": SimpleUploadedFile("scan.pdf", output.getvalue(), "application/pdf"),
        },
    )
    assert duplicate.status_code == 409
    assert ConsentSubmission.objects.filter(definition=definition).count() == 1

    wrong_role = client.post(
        reverse("consent-paper-intake", args=[camp.pk]),
        {
            "subject": f"participant:{participant.pk}",
            "definition": definition.pk,
            "declarant_role": "guardian",
            "attachment": SimpleUploadedFile("scan.pdf", output.getvalue(), "application/pdf"),
        },
    )
    assert wrong_role.status_code == 400
    assert ConsentSubmission.objects.filter(definition=definition).count() == 1

    rejection = client.post(review_url(camp, submission), {"decision": "rejected", "reason": "Scan erneut prüfen."})
    assert rejection.status_code == 302
    resubmitted = client.post(
        reverse("consent-paper-intake", args=[camp.pk]),
        {
            "subject": f"participant:{participant.pk}",
            "definition": definition.pk,
            "declarant_role": "self",
            "attachment": SimpleUploadedFile("scan.pdf", output.getvalue(), "application/pdf"),
        },
    )
    assert resubmitted.status_code == 302
    assert list(
        ConsentSubmission.objects.filter(definition=definition).order_by("revision").values_list("revision", flat=True)
    ) == [1, 2]


def test_paper_intake_rejects_person_from_another_camp(client):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from reportlab.pdfgen.canvas import Canvas

    camp = CampFactory()
    outsider = ParticipantFactory(camp=CampFactory(year=2024))
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel-form",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Einverständnis",
        text="Synthetischer Text",
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    definition.publish()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    output = BytesIO()
    pdf = Canvas(output)
    pdf.drawString(40, 100, "Synthetischer Papiernachweis")
    pdf.save()
    client.force_login(SuperUserActorFactory())

    response = client.post(
        reverse("consent-paper-intake", args=[camp.pk]),
        {
            "subject": f"participant:{outsider.pk}",
            "definition": definition.pk,
            "declarant_role": "self",
            "attachment": SimpleUploadedFile("scan.pdf", output.getvalue(), "application/pdf"),
        },
    )

    assert response.status_code == 404
    assert not ConsentSubmission.objects.exists()


def test_paper_intake_rejects_superseded_version(client):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from reportlab.pdfgen.canvas import Canvas

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    old_definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel-form",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Einverständnis v1",
        text="Synthetischer Text",
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    old_definition.publish()
    current_definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel-form",
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Einverständnis v2",
        text="Synthetischer neuer Text",
        input_mode=CampConsentDefinitionVersion.InputMode.UPLOAD,
    )
    current_definition.publish()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    output = BytesIO()
    pdf = Canvas(output)
    pdf.drawString(40, 100, "Synthetischer Papiernachweis")
    pdf.save()
    client.force_login(SuperUserActorFactory())

    response = client.post(
        reverse("consent-paper-intake", args=[camp.pk]),
        {
            "subject": f"participant:{participant.pk}",
            "definition": old_definition.pk,
            "declarant_role": "self",
            "attachment": SimpleUploadedFile("scan.pdf", output.getvalue(), "application/pdf"),
        },
    )

    assert response.status_code == 409
    assert not ConsentSubmission.objects.exists()


def test_paper_submission_requires_actor_and_actual_scan():
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    definition = make_published_definition(camp)
    with pytest.raises(ValidationError):
        ConsentSubmission.objects.create(
            profile=profile,
            definition=definition,
            intake_source=ConsentSubmission.IntakeSource.PAPER,
            paper_declarant_role="self",
        )
    assert not ConsentSubmission.objects.exists()


def test_review_status_update_does_not_select_attachment_blob(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    submission = make_submission(participant, make_published_definition(camp))
    client.force_login(SuperUserActorFactory())

    with CaptureQueriesContext(connection) as queries:
        response = client.post(review_url(camp, submission), {"decision": "approved"})

    assert response.status_code in {200, 302}
    submission_queries = [
        query["sql"].lower() for query in queries if '"billing_consentsubmission"' in query["sql"].lower()
    ]
    assert submission_queries
    assert all("attachment_data" not in query for query in submission_queries)


def test_review_queue_paginates_latest_submissions_stably(client):
    camp = CampFactory()
    definition = make_published_definition(camp)
    for _ in range(51):
        make_submission(ParticipantFactory(camp=camp), definition)
    client.force_login(SuperUserActorFactory())
    url = reverse("consent-submissions", args=[camp.pk])

    first_page = client.get(url)
    second_page = client.get(url, {"page": "2"})

    assert first_page.status_code == 200
    assert len(first_page.context["submissions"]) == 50
    assert first_page.context["submissions"].paginator.num_pages == 2
    assert len(second_page.context["submissions"]) == 1
    assert first_page.context["submissions"][0].pk != second_page.context["submissions"][0].pk


def test_submission_history_is_loaded_only_when_requested_and_paginated(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    definition = make_published_definition(camp)
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    for revision in range(1, 23):
        ConsentSubmission.objects.create(
            profile=profile,
            definition=definition,
            revision=revision,
            status=ConsentSubmission.Status.REJECTED,
            reviewed_at=timezone.now(),
            rejection_reason="Bitte korrigieren.",
        )
    latest = make_submission(participant, definition, revision=23)
    client.force_login(SuperUserActorFactory())

    response = client.get(
        reverse("consent-submissions", args=[camp.pk]),
        {"history": str(latest.pk), "history_page": "2"},
    )

    history_page = response.context["history_page"]
    assert history_page.paginator.num_pages == 2
    assert len(history_page.object_list) == 2
    assert {attempt.revision for attempt in history_page.object_list} == {1, 2}


def test_rejection_requires_a_reason_and_records_reviewer(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    submission = make_submission(participant, make_published_definition(camp))
    reviewer = SuperUserActorFactory()
    client.force_login(reviewer)

    response = client.post(review_url(camp, submission), {"decision": "rejected", "reason": ""})
    assert response.status_code == 400
    submission.refresh_from_db()
    assert submission.status == ConsentSubmission.Status.SUBMITTED
    assert submission.reviewed_at is None
    assert submission.reviewed_by is None

    response = client.post(
        review_url(camp, submission), {"decision": "rejected", "reason": "Bitte vollständig einreichen."}
    )
    assert response.status_code in {200, 302}
    submission.refresh_from_db()
    assert submission.status == ConsentSubmission.Status.REJECTED
    assert submission.rejection_reason == "Bitte vollständig einreichen."
    assert submission.reviewed_at is not None
    assert submission.reviewed_by == reviewer


def test_review_rejects_non_pending_and_superseded_submissions_with_conflict(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    version_one = make_published_definition(camp)
    pending = make_submission(participant, version_one)
    client.force_login(SuperUserActorFactory())

    assert client.post(review_url(camp, pending), {"decision": "approved"}).status_code in {200, 302}
    assert client.post(review_url(camp, pending), {"decision": "rejected", "reason": "Später"}).status_code == 409

    version_two = make_published_definition(camp, version=2)
    stale = make_submission(participant, version_one, revision=2)
    assert client.post(review_url(camp, stale), {"decision": "approved"}).status_code == 409
    assert ConsentSubmission.objects.filter(definition=version_two).count() == 0


def test_rejected_submission_can_be_resubmitted_as_next_revision(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    definition = make_published_definition(camp)
    profile = ConsentProfile.objects.create(participant=participant)
    prior = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=1,
        status=ConsentSubmission.Status.REJECTED,
        reviewed_at=timezone.now(),
        rejection_reason="Bitte korrigieren.",
    )
    kiosk_sign_in(kiosk_client, participant)

    response = kiosk_client.post(
        reverse("kiosk-consent"), {"version": definition.pk, "accept": "yes", "previous": prior.pk}
    )

    assert response.status_code == 302
    revisions = ConsentSubmission.objects.filter(profile=profile, definition=definition).order_by("revision")
    assert list(revisions.values_list("revision", "status")) == [
        (1, ConsentSubmission.Status.REJECTED),
        (2, ConsentSubmission.Status.SUBMITTED),
    ]
    prior.refresh_from_db()
    assert prior.rejection_reason == "Bitte korrigieren."


def test_resubmission_rejects_stale_previous_revision(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    definition = make_published_definition(camp)
    profile = ConsentProfile.objects.create(participant=participant)
    ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=1,
        status=ConsentSubmission.Status.REJECTED,
        reviewed_at=timezone.now(),
        rejection_reason="Bitte korrigieren.",
    )
    kiosk_sign_in(kiosk_client, participant)

    response = kiosk_client.post(reverse("kiosk-consent"), {"version": definition.pk, "accept": "yes", "previous": "0"})

    assert response.status_code == 409
    assert ConsentSubmission.objects.filter(profile=profile, definition=definition).count() == 1


@pytest.mark.parametrize("role", ["anonymous", "user", "staff", "editor", "admin"])
def test_review_permissions_and_camp_isolation(client, role):
    from django.contrib.auth.models import Group

    from tests.factories import ActorFactory

    camp = CampFactory()
    item = make_submission(ParticipantFactory(camp=camp), make_published_definition(camp))
    if role != "anonymous":
        user = ActorFactory(is_staff=role == "staff")
        if role in ("editor", "admin"):
            user.groups.add(Group.objects.get_or_create(name="Admin" if role == "admin" else "Bearbeiter")[0])
        client.force_login(user)
    response = client.post(review_url(camp, item), {"decision": "approved"})
    item.refresh_from_db()
    if role == "admin":
        assert response.status_code == 302
        assert item.status == "approved"
        other_camp = CampFactory(name="Anderes Lager", is_active=False)
        assert client.post(review_url(other_camp, item), {"decision": "approved"}).status_code == 404
        assert not client.get(reverse("consent-submissions", args=[other_camp.pk])).context["submissions"]
    else:
        assert response.status_code == 302
        assert "/login/" in response.url
        assert item.status == "submitted"
        assert client.get(reverse("consent-submissions", args=[camp.pk])).status_code == 302


@pytest.mark.parametrize("route", ["kiosk", "central-kiosk"])
def test_review_roundtrip_preserves_signature_and_displays_history(client, kiosk_client, route):
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    definition = make_published_definition(camp)
    first = make_submission(participant, definition, signature_strokes=[[[10, 20], [30, 40]]])
    kiosk_sign_in(kiosk_client, participant)
    client.force_login(SuperUserActorFactory())
    url = reverse(f"{route}-consent")
    response = kiosk_client.get(url)
    assert response.status_code == 200
    assert response.context["rows"][0]["status"] == "submitted"
    assert (
        client.post(review_url(camp, first), {"decision": "rejected", "reason": "Bitte erneut bestätigen."}).status_code
        == 302
    )
    page = kiosk_client.get(url)
    assert page.context["rows"][0]["can_submit"]
    assert "Bitte erneut bestätigen." in page.content.decode()
    assert kiosk_client.post(url, {"version": definition.pk, "accept": "yes", "previous": first.pk}).status_code == 302
    second = ConsentSubmission.objects.get(profile=first.profile, definition=definition, revision=2)
    assert second.status == "submitted"
    first.refresh_from_db()
    assert first.signature_strokes == [[[10, 20], [30, 40]]]
    assert first.status == "rejected"
    assert second.signature_strokes == []
    assert client.post(review_url(camp, second), {"decision": "approved"}).status_code == 302
    assert kiosk_client.get(url).context["rows"][0]["status"] == "approved"
    # Repeated or stale requests cannot replace the reviewed record.
    assert kiosk_client.post(url, {"version": definition.pk, "accept": "yes", "previous": first.pk}).status_code == 302
    assert ConsentSubmission.objects.filter(profile=first.profile, definition=definition).count() == 2
    page = client.get(reverse("consent-submissions", args=[camp.pk]))
    assert page.status_code == 200
    assert page.context["submissions"][0].pk == second.pk
    assert page.context["submissions"][0].has_history
    assert "Frühere Einreichungen laden" in page.content.decode()
    history = client.get(reverse("consent-submissions", args=[camp.pk]), {"history": str(second.pk)})
    assert [old.pk for old in history.context["submissions"][0].history] == [first.pk]
    assert "Bitte erneut bestätigen." in history.content.decode()
    assert not client.get(reverse("consent-submissions", args=[camp.pk]), {"status": "rejected"}).context["submissions"]
    make_published_definition(camp, version=2)
    rows = kiosk_client.get(url).context["rows"]
    assert rows[0]["definition"].version == 2
    assert rows[0]["can_submit"]
    assert ConsentSubmission.objects.get(pk=second.pk).status == "approved"


def test_submission_signature_cannot_be_changed_during_normal_save():
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    submission = make_submission(
        participant,
        make_published_definition(camp),
        signature_strokes=[[[10, 20], [30, 40]]],
    )

    submission.signature_strokes = [[[11, 21], [31, 41]]]
    with pytest.raises(ValidationError, match="Unterschrift"):
        submission.save()

    submission.refresh_from_db()
    assert submission.signature_strokes == [[[10, 20], [30, 40]]]


def test_kiosk_identity_cannot_review(kiosk_client):
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    item = make_submission(participant, make_published_definition(camp))
    kiosk_sign_in(kiosk_client, participant)
    assert kiosk_client.post(review_url(camp, item), {"decision": "approved"}).status_code == 302
    item.refresh_from_db()
    assert item.status == "submitted"


@pytest.mark.parametrize("reason", ["  ", "<script>" + "a" * 2000])
def test_review_correction_keeps_decision_context_and_rechecks_on_retry(client, reason):
    camp = CampFactory()
    submission = make_submission(ParticipantFactory(camp=camp), make_published_definition(camp))
    client.force_login(SuperUserActorFactory())
    data = {
        "decision": "rejected",
        "reason": reason,
        "return_page": "1",
        "return_position": "0",
        "return_status": "submitted",
    }
    url = review_url(camp, submission)
    response = client.post(url, data)
    html = response.content.decode()
    assert response.status_code == 400
    submission.refresh_from_db()
    assert submission.status == "submitted" and submission.reviewed_by is None
    assert submission.definition.title in html and str(submission.profile.participant) in html
    assert f'href="#reason-{submission.pk}"' in html
    assert f'id="reason-error-{submission.pk}"' in html
    assert 'name="decision" value="rejected"' in html
    assert 'name="decision" value="approved"' not in html
    assert 'aria-invalid="true"' in html
    assert "<script>aaa" not in html
    if reason.strip():
        assert "&lt;script&gt;" + "a" * 2000 in html
        assert "höchstens 2.000 Zeichen" in html
    else:
        assert "Bitte gib einen Grund für die Rückgabe an." in html
    assert client.post(url, {**data, "reason": "Bitte ergänzen."}).status_code == 302
    conflict = client.post(url, data)
    assert conflict.status_code == 409
    body = conflict.content.decode()
    assert f'href="/camps/{camp.pk}/consent/submissions/?' in body
    assert "status=submitted" in body and "Prüfentscheidung gespeichert." not in body
    submission.refresh_from_db()
    assert submission.rejection_reason == "Bitte ergänzen."


@pytest.mark.parametrize(
    "decision, reason",
    [(["rejected", "approved"], "Ergänzen"), ("rejected", ["Zuerst", "Danach"]), ("rejected", "Test\x00grund")],
    ids=["ambiguous-choice", "ambiguous-reason", "invalid-reason"],
)
def test_review_rejects_ambiguous_or_invalid_corrections(client, decision, reason):
    camp = CampFactory()
    submission = make_submission(ParticipantFactory(camp=camp), make_published_definition(camp))
    client.force_login(SuperUserActorFactory())
    response = client.post(review_url(camp, submission), {"decision": decision, "reason": reason})
    submission.refresh_from_db()
    assert submission.status == "submitted" and submission.reviewed_by is None
    assert not submission.rejection_reason and not submission.reviewed_at
    assert response.status_code == 400
    assert b"\x00" not in response.content
    assert "Zurück zur Prüfliste" in response.content.decode()


@pytest.mark.parametrize(
    "scan", [None, b"kein PDF", b"x" * (10 * 1024 * 1024 + 1)], ids=["empty", "invalid", "oversized"]
)
def test_paper_fields_survive_scan_failure_and_own_correction(client, scan):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from tests.test_consent_guardian_submissions import _guardian_setup, _valid_pdf

    camp, child, profile, contact, definition = _guardian_setup(input_mode="upload")
    client.force_login(SuperUserActorFactory())
    url = reverse("consent-paper-intake", args=[camp.pk])
    data = {
        "subject": f"participant:{child.pk}",
        "definition": str(definition.pk),
        "declarant_role": "guardian",
        "guardian_contact": str(contact.pk),
    }
    if scan is not None:
        data["attachment"] = SimpleUploadedFile("falsch.pdf", scan, "application/pdf")
    response = client.post(url, data)
    assert response.status_code == 422
    assert not ConsentSubmission.objects.filter(profile=profile).exists()
    html = response.content.decode()
    assert html.count("<main") == 1
    assert 'href="#attachment"' in html and 'aria-invalid="true"' in html
    assert "erneut" in html and "[&#x27;" not in html and "falsch.pdf" not in html
    for key in ("subject", "definition", "declarant_role", "guardian_contact"):
        select = html.split(f'<select id="{key}"')[1].split("</select>")[0]
        assert f'value="{data[key]}" selected' in select
    data["attachment"] = SimpleUploadedFile("scan.pdf", _valid_pdf(), "application/pdf")
    assert client.post(url, data).status_code == 302
    saved = ConsentSubmission.objects.get(profile=profile)
    assert saved.status == "submitted" and saved.guardian_contact_id == contact.pk
    assert saved.definition_id == definition.pk and saved.received_by_id == int(client.session["_auth_user_id"])


def test_paper_wrong_role_and_new_lock_do_not_store_or_leak_upload(client, monkeypatch):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from billing import consent_admin
    from tests.test_consent_guardian_submissions import _guardian_setup, _valid_pdf

    camp, child, _, contact, definition = _guardian_setup(input_mode="upload")
    client.force_login(SuperUserActorFactory())
    url = reverse("consent-paper-intake", args=[camp.pk])
    data = {"subject": f"participant:{child.pk}", "definition": definition.pk, "declarant_role": "self"}
    response = client.post(url, data)
    assert response.status_code == 400
    assert b'href="#declarant_role"' in response.content
    assert f'value="participant:{child.pk}" selected' in response.content.decode()
    validate = consent_admin.validate_consent_upload

    def disable_during_validation(upload):
        validated = validate(upload)
        CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").update(enabled=False)
        return validated

    monkeypatch.setattr(consent_admin, "validate_consent_upload", disable_during_validation)
    response = client.post(
        url,
        {
            **data,
            "declarant_role": "guardian",
            "guardian_contact": contact.pk,
            "attachment": SimpleUploadedFile("scan.pdf", _valid_pdf(), "application/pdf"),
        },
    )
    assert response.status_code == 403
    assert b"<main" in response.content and b'href="/camps/' in response.content
    assert str(child) not in response.content.decode() and contact.email not in response.content.decode()
    assert not ConsentSubmission.objects.exists()


def test_review_history_labels_replaced_version_outside_current_status_filter(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    old = make_submission(participant, make_published_definition(camp))
    new = make_submission(participant, make_published_definition(camp, version=2))
    client.force_login(SuperUserActorFactory())
    url = reverse("consent-submissions", args=[camp.pk])
    unfiltered = client.get(url).content.decode()
    assert old.definition.title in unfiltered and new.definition.title in unfiltered
    assert "Fassung abgelöst" in unfiltered and "Damaliger Prüfstatus" in unfiltered
    assert review_url(camp, old) not in unfiltered and review_url(camp, new) in unfiltered
    filtered = client.get(url, {"status": "submitted"})
    assert filtered.context["status_totals"]["submitted"] == 1
    assert [row.pk for row in filtered.context["submissions"]] == [new.pk]
    assert client.post(review_url(camp, old), {"decision": "approved"}).status_code == 409
    assert ConsentSubmission.objects.filter(status="submitted").count() == 2


def test_review_last_card_places_single_success_inside_empty_result(client):
    camp = CampFactory()
    item = make_submission(ParticipantFactory(camp=camp), make_published_definition(camp))
    client.force_login(SuperUserActorFactory())
    response = client.post(
        review_url(camp, item),
        {
            "decision": "approved",
            "return_status": "submitted",
            "return_page": "1",
            "return_position": "0",
        },
        follow=True,
    )
    body = response.content.decode()
    assert response.status_code == 200 and response.context["status_filter"] == "submitted"
    assert body.count("Prüfentscheidung gespeichert.") == body.count("data-consent-review-resume") == 1
    assert body.index("data-consent-review-resume") < body.index("Prüfentscheidung gespeichert.")
    assert response.context["status_totals"]["submitted"] == 0


def test_paper_intake_no_longer_offers_upload_when_successor_is_online_only(client):
    from tests.test_consent_guardian_submissions import _guardian_setup

    camp, child, _, _, old = _guardian_setup(input_mode="upload")
    new = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key=old.key,
        version=2,
        kind="declaration",
        title="Aktuelle Onlinefassung",
        declarant_role="guardian",
        text="Nur online",
        input_mode="online",
    )
    new.publish()
    client.force_login(SuperUserActorFactory())
    url = reverse("consent-paper-intake", args=[camp.pk])
    assert client.get(url).context["definitions"] == []
    result = client.post(url, {"subject": f"participant:{child.pk}", "definition": old.pk})
    assert result.status_code == 409
    assert f'href="{url}"' in result.content.decode()
    assert not ConsentSubmission.objects.exists()


def test_paper_intake_rechecks_eligibility_after_the_file_has_been_decoded(client, monkeypatch):
    from datetime import date

    from django.core.files.uploadedfile import SimpleUploadedFile

    from billing import consent_admin
    from billing.models import Participant
    from tests.test_consent_guardian_submissions import _valid_pdf
    from tests.test_consent_requirements import make_definition

    camp = CampFactory(starts_on=date(2027, 8, 1))
    child = ParticipantFactory(camp=camp, birth_date=date(2015, 8, 1))
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    definition = make_definition(camp, target_group="minors", input_mode="upload")
    validate = consent_admin.validate_consent_upload

    def change_age_after_decode(upload):
        result = validate(upload)
        Participant.objects.filter(pk=child.pk).update(birth_date=date(1980, 8, 1))
        return result

    monkeypatch.setattr(consent_admin, "validate_consent_upload", change_age_after_decode)
    client.force_login(SuperUserActorFactory())
    url = reverse("consent-paper-intake", args=[camp.pk])
    result = client.post(
        url,
        {
            "subject": f"participant:{child.pk}",
            "definition": definition.pk,
            "declarant_role": "self",
            "attachment": SimpleUploadedFile("scan.pdf", _valid_pdf(), "application/pdf"),
        },
    )
    assert result.status_code == 409
    assert f'href="{url}"' in result.content.decode()
    assert not ConsentSubmission.objects.exists() and not ConsentProfile.objects.filter(participant=child).exists()
