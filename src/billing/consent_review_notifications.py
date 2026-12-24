"""Deliver a neutral notice after a consent submission is returned for correction."""

from __future__ import annotations

import logging

from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Q
from django.utils.html import escape

from .consent_email_binding import consent_recipient_matches
from .email_delivery import _check_recipient, _smtp_connection, is_email_configuration_usable, normalize_recipient_email
from .models import ConsentGuardianContact, ConsentSubmission, EmailConfiguration

logger = logging.getLogger(__name__)


def schedule_return_notice(submission: ConsentSubmission) -> None:
    """Schedule a neutral guardian notice for after the successful review commit.

    Only the exact verified contact recorded as the submitter is eligible. Self and
    paper submissions without that provenance have no safe destination.
    """
    if submission.guardian_contact_id is None:
        return
    contact = submission.guardian_contact
    if (
        contact is None
        or contact.profile_id != submission.profile_id
        or contact.status != ConsentGuardianContact.Status.VERIFIED
        or contact.verified_at is None
        or contact.verified_by_id is None
    ):
        return
    expected_digest = submission.guardian_recipient_digest
    if not expected_digest or not consent_recipient_matches(contact.email, expected_digest):
        return

    transaction.on_commit(
        lambda: _deliver_return_notice(
            submission_id=submission.pk,
            profile_id=submission.profile_id,
            camp_id=submission.definition.camp_id,
            contact_id=contact.pk,
            expected_digest=expected_digest,
        )
    )


def _deliver_return_notice(
    *, submission_id: int, profile_id: int, camp_id: int, contact_id: int, expected_digest: str
) -> None:
    """Revalidate provenance and send one message without exposing submission details."""
    try:
        with transaction.atomic():
            contact = (
                ConsentGuardianContact.objects.select_for_update(of=("self",))
                .filter(
                    pk=contact_id,
                    profile_id=profile_id,
                    status=ConsentGuardianContact.Status.VERIFIED,
                    verified_at__isnull=False,
                    verified_by__isnull=False,
                )
                .filter(Q(profile__participant__camp_id=camp_id) | Q(profile__family_member__guardian__camp_id=camp_id))
                .first()
            )
            submission = (
                ConsentSubmission.objects.select_for_update(of=("self",))
                .filter(
                    pk=submission_id,
                    profile_id=profile_id,
                    definition__camp_id=camp_id,
                    guardian_contact_id=contact_id,
                    status=ConsentSubmission.Status.REJECTED,
                )
                .only("guardian_recipient_digest")
                .first()
            )
            if contact is None or submission is None:
                return
            try:
                recipient = normalize_recipient_email(contact.email)
            except ValueError:
                return
            if submission.guardian_recipient_digest != expected_digest or not consent_recipient_matches(
                recipient, expected_digest
            ):
                return
            configuration = EmailConfiguration.load()
            if not is_email_configuration_usable(configuration):
                return
        # Send outside DB locks; a contact can change in this tiny check/send interval.
        body = (
            "Eine von dir eingereichte Erklärung benötigt eine Korrektur. "
            "Bitte wende dich an die Lagerleitung, um die nächsten Schritte zu erfahren."
        )
        message = EmailMultiAlternatives(
            subject="Aktualisierung zu einer eingereichten Erklärung",
            body=body,
            from_email=configuration.from_email,
            to=[recipient],
            reply_to=[configuration.reply_to] if configuration.reply_to else None,
            connection=_smtp_connection(configuration),
        )
        message.attach_alternative(f"<p>{escape(body)}</p>", "text/html")
        _check_recipient(recipient, configuration)
        if message.send(fail_silently=False) != 1:
            logger.warning("Consent return notice delivery was not accepted by the mail service.")
    except Exception:
        # A delivery outage must not undo the already committed leadership decision.
        logger.warning("Consent return notice delivery failed.")
