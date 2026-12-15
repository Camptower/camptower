"""Preview or explicitly remove consent evidence for one participant."""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Sum

from billing.consent_retention import delete_participant_consent_evidence
from billing.models import (
    ConsentGuardianContact,
    ConsentProfile,
    ConsentPublicationNoticeRecipient,
    ConsentSubmission,
    Participant,
)


class Command(BaseCommand):
    help = "Preview or explicitly delete consent evidence for one camp participant."

    def add_arguments(self, parser):
        parser.add_argument("--camp-id", type=int, required=True)
        parser.add_argument("--participant-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true", help="Apply the deletion; default is a read-only preview.")

    def handle(self, *args, **options):
        try:
            participant = Participant.objects.get(pk=options["participant_id"], camp_id=options["camp_id"])
        except Participant.DoesNotExist as error:
            raise CommandError("Participant not found in the specified camp.") from error

        profile_ids = ConsentProfile.objects.filter(participant_id=participant.pk).values_list("pk", flat=True)
        submissions = ConsentSubmission.objects.filter(profile_id__in=profile_ids)
        submission_ids = submissions.values_list("pk", flat=True)
        result = {
            "submissions": submissions.count(),
            "attachments_bytes": submissions.aggregate(total=Sum("attachment_size"))["total"] or 0,
            "contacts": ConsentGuardianContact.objects.filter(profile_id__in=profile_ids).count(),
            "notice_recipients": ConsentPublicationNoticeRecipient.objects.filter(
                submission_id__in=submission_ids
            ).count(),
        }
        if options["apply"]:
            result = delete_participant_consent_evidence(participant, camp_id=options["camp_id"])
            verb = "Deleted"
        else:
            verb = "Preview (no data changed)"
        self.stdout.write(
            f"{verb}: camp_id={options['camp_id']} participant_id={participant.pk} "
            + " ".join(f"{key}={value}" for key, value in result.items())
        )
