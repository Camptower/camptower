"""Django email backend for Cloudflare Email Sending's fixed HTTPS REST API."""

from __future__ import annotations

import base64
import http.client
import json
import re
import ssl
import unicodedata
from collections.abc import Sequence
from email.header import decode_header, make_header
from email.utils import parseaddr
from typing import Any
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.core.mail.backends.base import BaseEmailBackend
from django.core.validators import validate_email

API_HOST = "api.cloudflare.com"
API_TIMEOUT_SECONDS = 8
MAX_RESPONSE_BYTES = 1_000_000
MAX_ATTACHMENT_BYTES = 24 * 1024 * 1024
MAX_REQUEST_BYTES = 25 * 1024 * 1024
_SAFE_CODE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")


class CloudflareDeliveryError(OSError):
    """Safe email delivery error with outbox retry and ambiguity classification."""

    def __init__(self, code: str, *, permanent: bool, ambiguous: bool = False) -> None:
        safe_code = code if _SAFE_CODE.fullmatch(code) else "provider_error"
        super().__init__(f"Cloudflare Email Sending failed ({safe_code}).")
        self.code = safe_code
        self.permanent = permanent
        self.ambiguous = ambiguous


class CloudflareBackend(BaseEmailBackend):
    """Send Django messages to Cloudflare using a fixed, TLS-verified API host.

    The backend deliberately accepts a single recipient per message. Network errors
    after the POST begins are marked ambiguous so recovery/outbox code will not
    automatically send a duplicate. Cloudflare 409/429 responses are documented as
    retryable; other explicit 4xx responses are permanent. Most 5xx outcomes are ambiguous.
    """

    def __init__(self, account_id: str, token: str, *, fail_silently: bool = False, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.fail_silently = fail_silently
        self.account_id = account_id.strip()
        self.token = token
        if not self.account_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.account_id):
            raise CloudflareDeliveryError("invalid_account", permanent=True)
        if not self.token or not self.token.isascii() or any(ord(char) < 33 or ord(char) == 127 for char in self.token):
            raise CloudflareDeliveryError("missing_token", permanent=True)

    def open(self) -> bool:
        """Backend connections are short lived per request; nothing to open here."""
        return True

    def close(self) -> None:
        """Backend connections are closed immediately after each request."""

    def send_messages(self, email_messages: Sequence[Any]) -> int:
        """Send valid one-recipient messages and return Cloudflare accepted count."""
        sent = 0
        for message in email_messages:
            try:
                self._send_message(message)
                sent += 1
            except CloudflareDeliveryError:
                if not self.fail_silently:
                    raise
        return sent

    def _send_message(self, message: Any) -> None:
        payload = _message_payload(message)
        path = f"/client/v4/accounts/{quote(self.account_id, safe='')}/email/sending/send"
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(body) > MAX_REQUEST_BYTES:
            raise CloudflareDeliveryError("message_too_large", permanent=True)
        posted = False
        connection: http.client.HTTPSConnection | None = None
        try:
            connection = http.client.HTTPSConnection(
                API_HOST,
                timeout=API_TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
            connection.connect()
            posted = True
            connection.request(
                "POST",
                path,
                body=body,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Content-Length": str(len(body)),
                },
            )
            response = connection.getresponse()
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise CloudflareDeliveryError("response_too_large", permanent=False, ambiguous=True)
        except CloudflareDeliveryError:
            raise
        except (OSError, http.client.HTTPException, ssl.SSLError):
            # The request may have been accepted even when the response was lost.
            raise CloudflareDeliveryError("transport_error", permanent=False, ambiguous=posted) from None
        finally:
            if connection is not None:
                connection.close()

        try:
            result = json.loads(raw)
        except (ValueError, RecursionError):
            raise CloudflareDeliveryError("invalid_response", permanent=False, ambiguous=True) from None
        _validate_response(response.status, result, payload["to"])


def _message_payload(message: Any) -> dict[str, Any]:
    """Convert one Django email message into Cloudflare's JSON message schema."""
    recipients = list(message.recipients())
    if len(recipients) != 1 or len(message.to) != 1 or message.cc or message.bcc:
        raise CloudflareDeliveryError("recipient_count", permanent=True)
    recipient = cloudflare_address(recipients[0])
    from_value = str(message.from_email or "")
    _reject_controls(from_value)
    # Only the sender may have the display-name form produced by formataddr.
    display_name, sender = parseaddr(from_value, strict=True) if from_value.endswith(">") else ("", from_value)
    sender = cloudflare_address(sender)
    payload: dict[str, Any] = {
        "to": recipient,
        "from": {"address": sender},
        "subject": _clean_header(message.subject),
        "text": _clean_text(message.body),
    }
    if display_name.strip():
        try:
            decoded_name = str(make_header(decode_header(display_name)))
        except (UnicodeDecodeError, LookupError, ValueError):
            raise CloudflareDeliveryError("invalid_sender_name", permanent=True) from None
        payload["from"]["name"] = _clean_header(decoded_name)
    alternatives = [alternative for alternative, mimetype in message.alternatives if mimetype == "text/html"]
    if len(alternatives) > 1:
        raise CloudflareDeliveryError("multiple_html_parts", permanent=True)
    if alternatives:
        payload["html"] = _clean_text(alternatives[0])
    if message.reply_to:
        if len(message.reply_to) != 1:
            raise CloudflareDeliveryError("reply_to_count", permanent=True)
        payload["reply_to"] = cloudflare_address(message.reply_to[0])

    attachments = []
    total_bytes = 0
    for attachment in message.attachments:
        if isinstance(attachment, tuple) and len(attachment) >= 3:
            filename, content, mimetype = attachment[:3]
        else:
            raise CloudflareDeliveryError("invalid_attachment", permanent=True)
        if (
            not isinstance(filename, str)
            or not filename
            or len(filename) > 180
            or any(ch in filename for ch in "\r\n/\\")
        ):
            raise CloudflareDeliveryError("invalid_attachment_name", permanent=True)
        _reject_controls(filename)
        if isinstance(content, str):
            content = content.encode("utf-8")
        if not isinstance(content, bytes):
            raise CloudflareDeliveryError("invalid_attachment", permanent=True)
        total_bytes += len(content)
        if total_bytes > MAX_ATTACHMENT_BYTES:
            raise CloudflareDeliveryError("attachment_too_large", permanent=True)
        safe_type = (
            mimetype
            if isinstance(mimetype, str) and re.fullmatch(r"[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+", mimetype)
            else "application/octet-stream"
        )
        attachments.append(
            {
                "content": base64.b64encode(content).decode("ascii"),
                "filename": filename,
                "type": safe_type,
                "disposition": "attachment",
            }
        )
    if attachments:
        payload["attachments"] = attachments
    return payload


def cloudflare_address(value: str) -> str:
    """Encode only the domain of a single bare mailbox for Cloudflare's ASCII schema.

    Reject malformed A-labels and lossy IDNA mappings instead of silently changing
    the destination. The local part must already be printable ASCII.
    """
    if not isinstance(value, str) or value.count("@") != 1:
        raise CloudflareDeliveryError("invalid_address", permanent=True)
    local, domain = value.split("@")
    if not re.fullmatch(r"[!-~]{1,64}", local) or '"' in local or not domain or len(value) > 254:
        raise CloudflareDeliveryError("invalid_address", permanent=True)
    try:
        validate_email(value)
        labels = unicodedata.normalize("NFC", domain).lower().split(".")
        encoded = []
        for label in labels:
            ascii_label = label.encode("idna")
            decoded = ascii_label.decode("idna")
            if not label.isascii() and decoded != label:
                raise CloudflareDeliveryError("invalid_address", permanent=True)
            encoded.append(ascii_label.decode("ascii"))
        address = local + "@" + ".".join(encoded)
        validate_email(address)
    except (UnicodeError, ValidationError):
        raise CloudflareDeliveryError("invalid_address", permanent=True) from None
    if len(address) > 254:
        raise CloudflareDeliveryError("invalid_address", permanent=True)
    return address


def _clean_header(value: Any) -> str:
    text = str(value or "").strip()
    _reject_controls(text)
    if not text or len(text) > 998:
        raise CloudflareDeliveryError("invalid_header", permanent=True)
    return text


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        raise CloudflareDeliveryError("invalid_body", permanent=True)
    _reject_controls(value, allow_newlines=True)
    return value


def _reject_controls(value: str, *, allow_newlines: bool = False) -> None:
    if any((ord(char) < 32 and not (allow_newlines and char in "\r\n\t")) or ord(char) == 127 for char in value):
        raise CloudflareDeliveryError("invalid_content", permanent=True)


def _validate_response(status: int, data: Any, recipient: str) -> None:
    """Classify explicit API results without retaining provider text or PII."""
    errors = data.get("errors", []) if isinstance(data, dict) else []
    code = "http_error"
    if isinstance(errors, list) and len(errors) == 1 and isinstance(errors[0], dict):
        candidate = errors[0].get("code")
        if isinstance(candidate, int) and 0 <= candidate <= 99999:
            code = str(candidate)
    if status != 200:
        if status == 500 and code == "10003":
            raise CloudflareDeliveryError(code, permanent=True)
        permanent = 400 <= status < 500 and status not in (409, 429)
        ambiguous = (
            (status >= 500 and not (status == 503 and code == "10100")) or 200 <= status < 300 or 300 <= status < 400
        )
        raise CloudflareDeliveryError(code, permanent=permanent, ambiguous=ambiguous)
    if (
        errors != []
        or not isinstance(data, dict)
        or data.get("success") is not True
        or not isinstance(data.get("result"), dict)
    ):
        raise CloudflareDeliveryError(
            code if code != "http_error" else "invalid_response", permanent=False, ambiguous=True
        )
    result = data["result"]
    keys = ("delivered", "queued", "permanent_bounces", "suppressed_recipients")
    if any(
        not isinstance(result.get(key), list) or any(not isinstance(item, str) for item in result[key]) for key in keys
    ):
        raise CloudflareDeliveryError("invalid_response", permanent=False, ambiguous=True)
    recipient_statuses = [key for key in keys if recipient in result[key]]
    if len(recipient_statuses) > 1 or sum(len(result[key]) for key in keys) > 1:
        raise CloudflareDeliveryError("conflicting_recipient_status", permanent=False, ambiguous=True)
    if recipient_statuses and recipient_statuses[0] in ("permanent_bounces", "suppressed_recipients"):
        raise CloudflareDeliveryError("recipient_rejected", permanent=True)
    if recipient_statuses and recipient_statuses[0] in ("delivered", "queued"):
        return
    raise CloudflareDeliveryError("recipient_status_unknown", permanent=False, ambiguous=True)
