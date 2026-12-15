"""Request limits for camp consent forms, applied before CSRF form parsing."""

import re
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

CONSENT_REQUEST_BODY_LIMIT = 10 * 1024 * 1024 + 512 * 1024
_CONSENT_POST_PATH = re.compile(
    r"\A/(?:kiosk/consent(?:/settings)?|central/kiosk/consent(?:/settings)?|guardian/portal/submit|"
    r"camps/[0-9]+/consent/(?:rules|paper))/\Z"
)


class ConsentRequestBodyLimitMiddleware:
    """Reject oversized consent form bodies before CSRF middleware parses them."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.method == "POST" and _CONSENT_POST_PATH.fullmatch(request.path_info):
            content_type = request.META.get("CONTENT_TYPE", "").partition(";")[0].strip().lower()
            raw_length = request.META.get("CONTENT_LENGTH", "")
            if content_type == "multipart/form-data" and not raw_length:
                return HttpResponse("Content-Length wird für Datei-Uploads benötigt.", status=411)
            if raw_length:
                if not raw_length.isascii() or not raw_length.isdigit():
                    return HttpResponse("Ungültige Request-Größe.", status=400)
                if int(raw_length) > CONSENT_REQUEST_BODY_LIMIT:
                    return HttpResponse("Die Einreichung ist zu groß.", status=413)
        return self.get_response(request)
