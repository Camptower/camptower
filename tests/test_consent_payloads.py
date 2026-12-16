"""Shared, side-effect-free validation for consent online and upload modes."""

from types import SimpleNamespace

import pytest
from django.http import QueryDict

from billing import consent_payloads
from billing.consent_payloads import ConsentPayloadValidationError, validate_consent_payload

SCHEMA = [{"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True}]


def definition(mode):
    return SimpleNamespace(input_mode=mode, form_schema=SCHEMA)


@pytest.mark.parametrize(
    ("mode", "post", "has_upload", "category"),
    [
        ("online", {"answer_contact_name": "Test"}, False, None),
        ("upload", {}, False, "missing-upload"),
        ("upload", {}, True, None),
        ("either", {"answer_contact_name": "Test"}, False, None),
        ("either", {}, True, None),
        ("either", {"answer_contact_name": "Test"}, True, "mixed"),
        ("online", {}, True, "unsupported-upload"),
    ],
)
def test_shared_consent_payload_mode_matrix(monkeypatch, mode, post, has_upload, category):
    data = QueryDict("", mutable=True)
    data.update(post)
    upload = object() if has_upload else None
    monkeypatch.setattr(consent_payloads, "validate_consent_upload", lambda file: (b"validated", "image/png"))

    if category:
        with pytest.raises(ConsentPayloadValidationError) as error:
            validate_consent_payload(definition(mode), data, upload)
        assert error.value.category == category
        return

    payload = validate_consent_payload(definition(mode), data, upload)
    if has_upload:
        assert payload.answers == {}
        assert payload.attachment_data == b"validated"
        assert payload.attachment_content_type == "image/png"
    else:
        assert payload.answers == {"contact_name": "Test"}
        assert payload.attachment_data is None
        assert payload.attachment_content_type == ""


def test_shared_consent_payload_keeps_required_answer_validation():
    with pytest.raises(ConsentPayloadValidationError) as error:
        validate_consent_payload(definition("online"), QueryDict(""), None)

    assert error.value.category == "answers"
    assert error.value.message_dict == {"contact_name": ["Dieses Feld ist erforderlich."]}
