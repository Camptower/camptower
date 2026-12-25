"""Private revision-scoped consent attachment validation and downloads."""

from typing import Any

from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import F, Sum
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .feature_controls import feature_enabled
from .models import Camp, ConsentSubmission
from .permissions import is_admin
from .profile_views import _active_identity
from .runtime_limits import current_limits

MAX_CONSENT_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_CONSENT_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
CONTENT_TYPE_BY_EXTENSION = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}
EXTENSION_BY_CONTENT_TYPE = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


class ConsentCampAttachmentQuotaExceeded(Exception):
    """The camp's configured cumulative attachment budget would be exceeded."""


def lock_camp_attachment_quota(camp_id: int) -> None:
    """Acquire the shared camp write lock before reading any submission metadata.

    SQLite has no row-level ``SELECT FOR UPDATE``; a no-op camp update obtains its
    database write lock so concurrent upload transactions serialize. PostgreSQL
    relies on the camp row lock already held by each submission view.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("Camp attachment quotas must be checked inside the camp transaction.")
    if connection.vendor == "sqlite":
        updated = Camp.objects.filter(pk=camp_id).update(is_active=F("is_active"))
        if not updated:
            raise Camp.DoesNotExist


def enforce_camp_attachment_quota(camp_id: int, incoming_bytes: int) -> None:
    """Check cumulative bytes while the caller holds its camp transaction lock."""
    if incoming_bytes <= 0:
        return
    if not connection.in_atomic_block:
        raise RuntimeError("Camp attachment quotas must be checked inside the camp transaction.")
    limits = current_limits()
    used_bytes = (
        ConsentSubmission.objects.filter(definition__camp_id=camp_id).aggregate(total=Sum("attachment_size"))["total"]
        or 0
    )
    if used_bytes + incoming_bytes > limits.consent_bytes:
        raise ConsentCampAttachmentQuotaExceeded


def validate_consent_upload(upload: Any) -> tuple[bytes, str]:
    """Return the bounded, validated bytes and canonical media type."""
    extension = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if extension not in ALLOWED_CONSENT_EXTENSIONS:
        raise ValidationError("Erlaubt sind PDF-, JPEG- und PNG-Dateien.")
    from .forms import read_validated_receipt_upload

    data = read_validated_receipt_upload(
        upload,
        max_bytes=MAX_CONSENT_UPLOAD_BYTES,
        allowed_extensions=ALLOWED_CONSENT_EXTENSIONS,
    )
    return data, CONTENT_TYPE_BY_EXTENSION[extension]


@never_cache
@require_GET
def submission_attachment(
    request: HttpRequest, submission_id: int, kiosk_mode: str | None = None, camp_id: int | None = None
) -> HttpResponse:
    """Return private attachment bytes only to their owner or a camp admin."""
    submissions = ConsentSubmission.objects.select_related(
        "definition", "profile__participant", "profile__family_member"
    )
    if kiosk_mode is not None:
        identity = _active_identity(request, kiosk_mode)
        if identity is None or not feature_enabled(identity[0].camp, "consent"):
            raise Http404
        participant, member = identity
        owner = {"profile__family_member": member} if member else {"profile__participant": participant}
        submission = get_object_or_404(
            submissions.filter(
                **owner,
                definition__camp_id=participant.camp_id,
                definition__status="published",
                guardian_contact__isnull=True,
            ),
            pk=submission_id,
            attachment_content_type__in=EXTENSION_BY_CONTENT_TYPE,
        )
    else:
        if camp_id is None or not is_admin(request.user):
            raise Http404
        submission = get_object_or_404(
            submissions.filter(definition__camp_id=camp_id),
            pk=submission_id,
            attachment_content_type__in=EXTENSION_BY_CONTENT_TYPE,
        )

    content_type = submission.attachment_content_type
    extension = EXTENSION_BY_CONTENT_TYPE[content_type]
    response = HttpResponse(bytes(submission.attachment_data or b""), content_type=content_type)
    response["Content-Disposition"] = (
        f'attachment; filename="unterlage-v{submission.definition.version}-r{submission.revision}.{extension}"'
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
