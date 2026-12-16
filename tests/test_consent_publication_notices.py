"""Neutral notices for guardian declarations that need a new published version."""

from datetime import date, timedelta

import pytest
from django.core import mail
from django.core.mail import get_connection
from django.core.management import call_command
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentPublicationNoticeJob,
    ConsentPublicationNoticeRecipient,
    ConsentSubmission,
    EmailConfiguration,
)
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory, SuperUserFactory


@pytest.mark.django_db
def test_publish_post_notifies_verified_guardian_for_new_required_version(
    client, monkeypatch, django_capture_on_commit_callbacks
):
    camp = CampFactory(name="Synthetic Camp")
    camp.starts_on = date(2027, 7, 1)
    camp.save(update_fields=["starts_on"])
    participant = ParticipantFactory(camp=camp, birth_date=date(2010, 1, 1))
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    old = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Old synthetic declaration",
        text="Old synthetic content",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    old.publish()
    ConsentSubmission.objects.create(profile=profile, definition=old, guardian_contact=contact)
    second_participant = ParticipantFactory(camp=camp, birth_date=date(2011, 2, 2))
    second_profile = ConsentProfile.objects.create(participant=second_participant)
    second_contact = ConsentGuardianContact.objects.create(
        profile=second_profile,
        name="Another Synthetic Guardian",
        email="GUARDIAN@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Separate synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    ConsentSubmission.objects.create(profile=second_profile, definition=old, guardian_contact=second_contact)
    family_member = ParticipantFamilyMemberFactory(
        guardian=ParticipantFactory(camp=camp), birth_date=date(2012, 3, 3), is_active=True
    )
    family_profile = ConsentProfile.objects.create(family_member=family_member)
    family_contact = ConsentGuardianContact.objects.create(
        profile=family_profile,
        name="Family Synthetic Guardian",
        email="family@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    ConsentSubmission.objects.create(profile=family_profile, definition=old, guardian_contact=family_contact)
    no_contact_participant = ParticipantFactory(camp=camp, birth_date=date(2013, 4, 4))
    ConsentProfile.objects.create(participant=no_contact_participant)
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="New synthetic declaration",
        text="New synthetic content",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    admin = SuperUserFactory()
    client.force_login(admin)
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "camp@example.test"
    configuration.save()
    monkeypatch.setattr(
        "billing.consent_publication_notifications._smtp_connection",
        lambda _config: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            reverse("consent-rules-manage", args=[camp.pk]),
            {"action": "publish", "version": str(draft.pk)},
        )

    assert response.status_code == 302
    assert ConsentPublicationNoticeJob.objects.count() == 1
    assert mail.outbox == []
    for _ in range(3):
        call_command("run_consent_publication_notice_worker")
    assert len(mail.outbox) == 2
    assert ConsentPublicationNoticeJob.objects.get().recipients.count() == 2
    message = mail.outbox[0]
    assert message.to == ["guardian@example.test"]
    assert participant.full_name not in message.body
    assert camp.name not in message.body
    assert "Old synthetic declaration" not in message.body
    assert "New synthetic declaration" not in message.body
    assert "synthetic content" not in message.body.lower()

    with django_capture_on_commit_callbacks(execute=True):
        duplicate = client.post(
            reverse("consent-rules-manage", args=[camp.pk]),
            {"action": "publish", "version": str(draft.pk)},
        )
    assert duplicate.status_code == 302
    assert len(mail.outbox) == 2
    assert ConsentPublicationNoticeJob.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "case",
    [
        "changed_address",
        "missing_digest",
        "wrong_camp",
        "adult_out_of_scope",
        "self_role",
        "optional",
        "new_submission",
        "changed_after_collection",
        "revoked_after_collection",
        "newer_old_revision",
        "archived_subject",
        "superseded_after_collection",
    ],
)
def test_publish_notice_skips_unbound_or_inapplicable_guardian_submission(
    client, monkeypatch, django_capture_on_commit_callbacks, case
):
    camp = CampFactory(name="Synthetic Camp")
    camp.starts_on = date(2027, 7, 1)
    camp.save(update_fields=["starts_on"])
    birth_date = date(2010, 1, 1) if case != "adult_out_of_scope" else date(2000, 1, 1)
    participant = ParticipantFactory(
        camp=CampFactory(name="Other synthetic camp") if case == "wrong_camp" else camp,
        birth_date=birth_date,
    )
    if case == "archived_subject":
        from django.utils import timezone as django_timezone

        type(participant).objects.filter(pk=participant.pk).update(archived_at=django_timezone.now())
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    old = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Old synthetic declaration",
        text="Old synthetic content",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    old.publish()
    if case == "wrong_camp":
        from billing.consent_email_binding import consent_recipient_digest

        prior = ConsentSubmission(
            profile=profile,
            definition=old,
            guardian_contact=contact,
            guardian_recipient_digest=consent_recipient_digest(contact.email),
        )
        ConsentSubmission.objects.bulk_create([prior])
    else:
        prior = ConsentSubmission.objects.create(profile=profile, definition=old, guardian_contact=contact)
    if case == "changed_address":
        contact.email = "changed@example.test"
        contact.save(update_fields=["email"])
    elif case == "missing_digest":
        ConsentSubmission.objects.filter(pk=prior.pk).update(guardian_recipient_digest="")

    role = (
        CampConsentDefinitionVersion.DeclarantRole.SELF
        if case == "self_role"
        else CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
    )
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="New synthetic declaration",
        text="New synthetic content",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=role,
        required=case != "optional",
    )
    admin = SuperUserFactory()
    client.force_login(admin)
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "camp@example.test"
    configuration.save()
    monkeypatch.setattr(
        "billing.consent_publication_notifications._smtp_connection",
        lambda _config: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            reverse("consent-rules-manage", args=[camp.pk]),
            {"action": "publish", "version": str(draft.pk)},
        )

    assert response.status_code == 302
    if case == "new_submission":
        ConsentSubmission.objects.create(profile=profile, definition=draft, guardian_contact=contact)
    if case in {
        "changed_after_collection",
        "revoked_after_collection",
        "newer_old_revision",
        "superseded_after_collection",
    }:
        from billing.consent_publication_notifications import process_consent_publication_notices

        process_consent_publication_notices()
        if case == "changed_after_collection":
            contact.email = "changed@example.test"
            contact.save(update_fields=["email"])
        elif case == "revoked_after_collection":
            contact.status = ConsentGuardianContact.Status.REVOKED
            contact.save(update_fields=["status"])
        elif case == "newer_old_revision":
            ConsentSubmission.objects.create(
                profile=profile,
                definition=old,
                revision=2,
                guardian_contact=contact,
            )
        else:
            later = CampConsentDefinitionVersion.objects.create(
                camp=camp,
                key="travel",
                version=3,
                kind=CampConsentDefinitionVersion.Kind.DECLARATION,
                title="Later synthetic declaration",
                text="Later synthetic content",
                target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
                declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
            )
            later.publish()
    for _ in range(3):
        from billing.consent_publication_notifications import process_consent_publication_notices

        process_consent_publication_notices()
    assert mail.outbox == []


@pytest.mark.django_db
def test_worker_claim_lease_skips_active_claim_and_fails_abandoned_sending_item(
    client, django_capture_on_commit_callbacks
):
    from billing.consent_publication_notifications import process_consent_publication_notices

    camp = CampFactory(name="Synthetic Lease Camp")
    camp.starts_on = date(2027, 7, 1)
    camp.save(update_fields=["starts_on"])
    participant = ParticipantFactory(camp=camp, birth_date=date(2010, 1, 1))
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    old = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Old synthetic declaration",
        text="Old synthetic content",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    old.publish()
    ConsentSubmission.objects.create(profile=profile, definition=old, guardian_contact=contact)
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="New synthetic declaration",
        text="New synthetic content",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    client.force_login(SuperUserFactory())
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            reverse("consent-rules-manage", args=[camp.pk]),
            {"action": "publish", "version": str(draft.pk)},
        )
    job = ConsentPublicationNoticeJob.objects.get()

    job.claimed_at = timezone.now()
    job.save(update_fields=["claimed_at", "updated_at"])
    assert process_consent_publication_notices().jobs_claimed == 0
    job.claimed_at = timezone.now() - timedelta(minutes=6)
    job.save(update_fields=["claimed_at", "updated_at"])
    assert process_consent_publication_notices().jobs_claimed == 1
    process_consent_publication_notices()
    recipient = ConsentPublicationNoticeRecipient.objects.get(job=job)
    ConsentPublicationNoticeRecipient.objects.filter(pk=recipient.pk).update(
        status=ConsentPublicationNoticeRecipient.Status.SENDING,
        updated_at=timezone.now() - timedelta(minutes=6),
    )
    job.refresh_from_db()
    job.status = ConsentPublicationNoticeJob.Status.SENDING
    job.claimed_at = timezone.now() - timedelta(minutes=6)
    job.save(update_fields=["status", "claimed_at", "updated_at"])

    result = process_consent_publication_notices()

    recipient.refresh_from_db()
    job.refresh_from_db()
    assert result.jobs_claimed == 1
    assert recipient.status == ConsentPublicationNoticeRecipient.Status.FAILED
    assert job.status == ConsentPublicationNoticeJob.Status.COMPLETED


@pytest.mark.django_db
def test_publish_rollback_does_not_leave_notice_job():
    camp = CampFactory()
    old = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Old synthetic declaration",
        text="Old synthetic content",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    old.publish()
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=2,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="New synthetic declaration",
        text="New synthetic content",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )

    with transaction.atomic():
        draft.publish()
        transaction.set_rollback(True)

    draft.refresh_from_db()
    assert draft.status == CampConsentDefinitionVersion.Status.DRAFT
    assert not ConsentPublicationNoticeJob.objects.exists()


@pytest.mark.django_db
def test_publication_worker_rotates_old_collecting_jobs_with_batch_size_one(monkeypatch):
    import billing.consent_publication_notifications as notices

    camp = CampFactory()
    jobs = []
    for key in ("older", "newer"):
        previous = CampConsentDefinitionVersion.objects.create(
            camp=camp,
            key=key,
            version=1,
            kind=CampConsentDefinitionVersion.Kind.DECLARATION,
            title="Old synthetic declaration",
            text="Old synthetic content",
        )
        current = CampConsentDefinitionVersion.objects.create(
            camp=camp,
            key=key,
            version=2,
            kind=CampConsentDefinitionVersion.Kind.DECLARATION,
            title="New synthetic declaration",
            text="New synthetic content",
        )
        jobs.append(
            ConsentPublicationNoticeJob.objects.create(
                camp=camp, previous_definition=previous, current_definition=current
            )
        )
    processed = []

    def leave_collecting(job):
        processed.append(job.pk)

    monkeypatch.setattr(notices, "_collect_recipient_page", leave_collecting)

    assert notices.process_consent_publication_notices(job_batch_size=1).jobs_claimed == 1
    assert notices.process_consent_publication_notices(job_batch_size=1).jobs_claimed == 1

    assert processed == [job.pk for job in jobs]


@pytest.mark.django_db
def test_notice_worker_loop_uses_bounded_interval_and_redacts_database_errors(monkeypatch, capsys):
    from django.db import DatabaseError

    class StopLoop(Exception):
        pass

    observed = {}

    def fail_pass(**_kwargs):
        raise DatabaseError("synthetic sensitive database detail")

    def stop_after_one_sleep(interval):
        observed["interval"] = interval
        raise StopLoop

    monkeypatch.setattr(
        "billing.management.commands.run_consent_publication_notice_worker.process_consent_publication_notices",
        fail_pass,
    )
    monkeypatch.setattr(
        "billing.management.commands.run_consent_publication_notice_worker.time.sleep", stop_after_one_sleep
    )
    with pytest.raises(StopLoop):
        call_command("run_consent_publication_notice_worker", loop=True, interval=1)

    assert observed["interval"] == 30
    output = capsys.readouterr().err
    assert "retrying next interval" in output
    assert "sensitive database detail" not in output
