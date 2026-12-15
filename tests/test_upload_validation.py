from io import BytesIO

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import InMemoryUploadedFile, SimpleUploadedFile

from billing.forms import validate_receipt_upload


@pytest.mark.parametrize(
    ("name", "content_type", "content"),
    [
        ("fake.pdf", "application/pdf", b"%PDF-1.7\nthis is not a PDF"),
        ("fake.png", "image/png", b"\x89PNG\r\n\x1a\nthis is not a PNG"),
    ],
)
def test_receipt_rejects_files_that_only_match_signature(name, content_type, content):
    upload = SimpleUploadedFile(name, content, content_type=content_type)
    with pytest.raises(ValidationError):
        validate_receipt_upload(upload)


def test_receipt_rejects_actual_bytes_over_limit_when_metadata_underreports():
    content = b"%PDF-1.7\n" + b"x" * (5 * 1024 * 1024)
    upload = InMemoryUploadedFile(BytesIO(content), "receipt", "large.pdf", "application/pdf", 10, None)
    with pytest.raises(ValidationError, match="höchstens 5 MB"):
        validate_receipt_upload(upload)
    assert upload.tell() == 0


def test_heic_receipt_also_enforces_actual_bytes_over_limit():
    content = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"x" * (5 * 1024 * 1024)
    upload = InMemoryUploadedFile(BytesIO(content), "receipt", "large.heic", "image/heic", 10, None)
    with pytest.raises(ValidationError, match="höchstens 5 MB"):
        validate_receipt_upload(upload)
    assert upload.tell() == 0
