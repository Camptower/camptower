"""Validate structured answers against one published declaration version."""

from datetime import date

from django.core.exceptions import ValidationError
from django.http import QueryDict

from .models import CampConsentDefinitionVersion

MAX_ANSWER_TEXT_LENGTH = 500
MAX_ANSWER_TEXTAREA_LENGTH = 4000


def validate_consent_answers(definition: CampConsentDefinitionVersion, data: QueryDict) -> dict[str, str | bool]:
    """Return bounded answers for a definition or raise a field validation error."""
    schema = definition.form_schema
    expected_names = {f"answer_{field['key']}" for field in schema}
    received_names = {name for name in data.keys() if name.startswith("answer_")}
    if received_names - expected_names:
        raise ValidationError({"__all__": "Das Formular enthält ein unbekanntes Feld."})

    answers: dict[str, str | bool] = {}
    for field in schema:
        key = field["key"]
        field_name = f"answer_{key}"
        values = data.getlist(field_name)
        if len(values) > 1:
            raise ValidationError({key: "Bitte nur einen Wert übermitteln."})
        raw = values[0] if values else ""
        field_type = field["type"]
        required = field["required"]

        if field_type == "checkbox":
            if values and raw != "yes":
                raise ValidationError({key: "Ungültiger Checkbox-Wert."})
            bool_value = bool(values)
            if required and not bool_value:
                raise ValidationError({key: "Dieses Feld ist erforderlich."})
            answers[key] = bool_value
            continue

        if field_type == "text":
            if len(raw) > MAX_ANSWER_TEXT_LENGTH:
                raise ValidationError({key: "Der Text ist zu lang."})
            text_value = raw.strip()
            if required and not text_value:
                raise ValidationError({key: "Dieses Feld ist erforderlich."})
            answers[key] = text_value
            continue

        if field_type == "textarea":
            if len(raw) > MAX_ANSWER_TEXTAREA_LENGTH:
                raise ValidationError({key: "Der Text ist zu lang."})
            textarea_value = raw.strip()
            if required and not textarea_value:
                raise ValidationError({key: "Dieses Feld ist erforderlich."})
            answers[key] = textarea_value
            continue

        if field_type == "date":
            if not raw:
                if required:
                    raise ValidationError({key: "Dieses Feld ist erforderlich."})
                answers[key] = ""
                continue
            try:
                parsed_date = date.fromisoformat(raw)
            except ValueError as exc:
                raise ValidationError({key: "Bitte ein gültiges Datum angeben."}) from exc
            if parsed_date.isoformat() != raw:
                raise ValidationError({key: "Bitte ein Datum im ISO-Format angeben."})
            answers[key] = raw
            continue

        raise ValidationError({key: "Dieser Feldtyp wird nicht unterstützt."})

    return answers


def bound_consent_form_values(definition: CampConsentDefinitionVersion, data: QueryDict) -> dict[str, str | bool]:
    """Return known, size-limited submitted values for safe error redisplay."""
    values: dict[str, str | bool] = {}
    for field in definition.form_schema:
        key = field["key"]
        submitted = data.getlist(f"answer_{key}")
        raw = submitted[0] if len(submitted) == 1 else ""
        if field["type"] == "checkbox":
            values[key] = raw == "yes"
        elif field["type"] == "textarea":
            values[key] = raw[:MAX_ANSWER_TEXTAREA_LENGTH]
        elif field["type"] == "date":
            values[key] = raw[:10]
        else:
            values[key] = raw[:MAX_ANSWER_TEXT_LENGTH]
    return values


def consent_answer_fields(
    definition: CampConsentDefinitionVersion,
    values: dict[str, str | bool],
    errors: dict[str, list[str]],
    *,
    portal: bool = False,
) -> list[dict]:
    """Keep labels, summary links and inline errors scoped to the same form."""
    prefix = "guardian-answer" if portal else "answer"
    fields = []
    for field in definition.form_schema:
        key = field["key"]
        suffix = key if portal else f"{definition.pk}-{key}"
        fields.append(
            {
                "field": field,
                "id": f"{prefix}-{suffix}",
                "error_id": f"{prefix}-error-{suffix}",
                "value": values.get(key, ""),
                "errors": errors.get(key, []),
            }
        )
    return fields
