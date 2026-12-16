from __future__ import annotations

from io import BytesIO
from typing import Any
from wsgiref.util import setup_testing_defaults

import pytest
from django.conf import settings

from config.wsgi import application

pytestmark = pytest.mark.django_db

CONSENT_REQUEST_BODY_LIMIT = 10 * 1024 * 1024 + 512 * 1024


class ReadCountingStream(BytesIO):
    def __init__(self, value: bytes) -> None:
        super().__init__(value)
        self.read_calls = 0

    def read(self, size: int = -1, /) -> bytes:
        self.read_calls += 1
        return super().read(size)


def call_wsgi(
    path: str,
    *,
    content_type: str,
    body: bytes = b"",
    content_length: str | None = None,
) -> tuple[str, bytes, ReadCountingStream]:
    environ: dict[str, Any] = {}
    setup_testing_defaults(environ)
    stream = ReadCountingStream(body)
    environ.update(
        {
            "PATH_INFO": path,
            "REQUEST_METHOD": "POST",
            "CONTENT_TYPE": content_type,
            "wsgi.input": stream,
            "wsgi.input_terminated": True,
        }
    )
    if content_length is not None:
        environ["CONTENT_LENGTH"] = content_length

    results: dict[str, Any] = {}

    def start_response(status: str, headers: list[tuple[str, str]], exc_info: Any = None) -> None:
        results["status"] = status
        results["headers"] = headers

    response_body = b"".join(application(environ, start_response))
    return results["status"], response_body, stream


@pytest.mark.parametrize(
    "path",
    (
        "/kiosk/consent/",
        "/kiosk/consent/settings/",
        "/central/kiosk/consent/",
        "/central/kiosk/consent/settings/",
        "/guardian/portal/submit/",
        "/camps/1/consent/rules/",
        "/camps/1/consent/paper/",
    ),
)
def test_oversized_consent_post_is_rejected_before_csrf_or_body_read(path: str) -> None:
    status, _, stream = call_wsgi(
        path,
        content_type="application/x-www-form-urlencoded",
        content_length=str(CONSENT_REQUEST_BODY_LIMIT + 1),
    )

    assert status.startswith("413")
    assert stream.read_calls == 0


@pytest.mark.parametrize(
    "path",
    (
        "/kiosk/consent/",
        "/central/kiosk/consent/settings/",
        "/guardian/portal/submit/",
        "/camps/1/consent/rules/",
        "/camps/1/consent/paper/",
    ),
)
def test_multipart_without_content_length_is_rejected_before_csrf_or_body_read(path: str) -> None:
    status, _, stream = call_wsgi(
        path,
        content_type="multipart/form-data; boundary=synthetic-boundary",
        body=b"--synthetic-boundary\r\n",
    )

    assert status.startswith("411")
    assert stream.read_calls == 0


def test_consent_request_at_body_limit_reaches_csrf_parser() -> None:
    status, _, _ = call_wsgi(
        "/guardian/portal/submit/",
        content_type="application/x-www-form-urlencoded",
        content_length=str(CONSENT_REQUEST_BODY_LIMIT),
    )

    assert status.startswith("403")


def test_large_non_consent_post_is_not_rejected_by_consent_limit() -> None:
    status, _, _ = call_wsgi(
        "/account/recovery/confirm/synthetic-token/",
        content_type="application/x-www-form-urlencoded",
        content_length=str(CONSENT_REQUEST_BODY_LIMIT + 1),
    )

    assert status.startswith("403")


def test_consent_request_limit_middleware_precedes_csrf() -> None:
    middleware = settings.MIDDLEWARE

    assert middleware.index("billing.middleware.ConsentRequestBodyLimitMiddleware") < middleware.index(
        "django.middleware.csrf.CsrfViewMiddleware"
    )
