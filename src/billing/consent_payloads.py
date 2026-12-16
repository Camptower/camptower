"""Validate one consent declaration's online answer or upload payload."""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.http import QueryDict

from .consent_answers import validate_consent_answers
from .consent_uploads import validate_consent_upload
from .models import CampConsentDefinitionVersion


class ConsentPayloadValidationError(ValidationError):
    """Validation failure tagged so each caller can preserve its existing UX."""

    def __init__(self, message, *, category: str):
        super().__init__(message)
        self.category = category


@dataclass(frozen=True)
class ValidatedConsentPayload:
    """Validated answer values or one validated upload, never both."""

    answers: dict[str, str | bool]
    attachment_data: bytes | None = None
    attachment_content_type: str = ""


def validate_consent_payload(
    definition: CampConsentDefinitionVersion,
    data: QueryDict,
    uploaded_file: UploadedFile | None,
) -> ValidatedConsentPayload:
    """Validate the definition's online/upload/either contract without writing data."""
    has_answer_content = any(str(value).strip() for name, value in data.items() if name.startswith("answer_"))
    mode = definition.input_mode

    if uploaded_file is not None:
        if mode not in (CampConsentDefinitionVersion.InputMode.UPLOAD, CampConsentDefinitionVersion.InputMode.EITHER):
            raise ConsentPayloadValidationError(
                "Für diese Erklärung ist kein persönlicher Datei-Upload vorgesehen.", category="unsupported-upload"
            )
        if has_answer_content:
            raise ConsentPayloadValidationError(
                "Reiche entweder die Online-Antworten oder eine Unterlage ein.", category="mixed"
            )
        try:
            attachment_data, attachment_content_type = validate_consent_upload(uploaded_file)
        except ValidationError as error:
            raise ConsentPayloadValidationError(error, category="invalid-upload") from error
        return ValidatedConsentPayload({}, attachment_data, attachment_content_type)

    if mode == CampConsentDefinitionVersion.InputMode.UPLOAD:
        raise ConsentPayloadValidationError(
            "Bitte wähle eine PDF-, JPEG- oder PNG-Unterlage aus.", category="missing-upload"
        )
    if mode not in (CampConsentDefinitionVersion.InputMode.ONLINE, CampConsentDefinitionVersion.InputMode.EITHER):
        raise ConsentPayloadValidationError("Diese Erklärung kann nicht online eingereicht werden.", category="mode")
    try:
        answers = validate_consent_answers(definition, data)
    except ValidationError as error:
        raise ConsentPayloadValidationError(error, category="answers") from error
    return ValidatedConsentPayload(answers)
