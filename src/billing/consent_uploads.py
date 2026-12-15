"""Private revision-scoped consent attachment validation and downloads."""

from typing import Any

from django.core.exceptions import ValidationError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .feature_controls import feature_enabled
from .models import ConsentSubmission
from .permissions import is_admin
from .profile_views import _active_identity

MAX_CONSENT_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_CONSENT_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
CONTENT_TYPE_BY_EXTENSION = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}
EXTENSION_BY_CONTENT_TYPE = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


def validate_consent_upload(upload: Any) -> tuple[bytes, str]:
    """Return the bounded, validated bytes and canonical media type."""
    extension = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if extension not in ALLOWED_CONSENT_EXTENSIONS:
        raise ValidationError("Erlaubt sind PDF-, JPEG- und PNG-Dateien.")
    try:
        upload.seek(0)
        data = upload.read(MAX_CONSENT_UPLOAD_BYTES + 1)
        upload.seek(0)
    except (AttributeError, OSError, ValueError) as error:
        raise ValidationError("Die Unterlage konnte nicht gelesen werden.") from error
    if not isinstance(data, bytes) or len(data) > MAX_CONSENT_UPLOAD_BYTES:
        raise ValidationError("Die Unterlage darf höchstens 10 MiB groß sein.")

    from .forms import validate_receipt_upload

    validate_receipt_upload(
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
