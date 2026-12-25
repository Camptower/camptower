import base64
import json
from unittest.mock import Mock, patch

import pytest
from django.core.mail import EmailMultiAlternatives

from billing.cloudflare_email import CloudflareBackend, CloudflareDeliveryError, cloudflare_address


def _message(**kwargs):
    options = {
        "subject": "Synthetic test",
        "body": "Plain body",
        "from_email": "CampTower <sender@example.test>",
        "to": ["recipient@example.test"],
        "reply_to": ["reply@example.test"],
    }
    options.update(kwargs)
    message = EmailMultiAlternatives(
        **options,
    )
    message.attach_alternative("<p>HTML body</p>", "text/html")
    message.attach("invoice.pdf", b"synthetic-pdf", "application/pdf")
    return message


class _Response:
    def __init__(self, status, payload):
        self.status = status
        self.payload = payload

    def read(self, _limit=-1):
        return json.dumps(self.payload).encode()


def test_backend_posts_one_message_with_text_html_reply_to_and_pdf_over_verified_tls():
    response = _Response(
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "message_id": "synthetic-id",
                "delivered": ["recipient@example.test"],
                "queued": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    connection = Mock()
    connection.getresponse.return_value = response
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection) as https:
        backend = CloudflareBackend(account_id="account-123", token="synthetic-token")
        assert backend.send_messages([_message()]) == 1

    https.assert_called_once()
    assert https.call_args.args[0] == "api.cloudflare.com"
    assert https.call_args.kwargs["timeout"] <= 10
    assert https.call_args.kwargs["context"].check_hostname
    assert https.call_args.kwargs["context"].verify_mode
    request_path = connection.request.call_args.args[1]
    assert request_path == "/client/v4/accounts/account-123/email/sending/send"
    headers = connection.request.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer synthetic-token"
    payload = json.loads(connection.request.call_args.kwargs["body"])
    assert payload["to"] == "recipient@example.test"
    assert payload["from"] == {"address": "sender@example.test", "name": "CampTower"}
    assert payload["reply_to"] == "reply@example.test"
    assert payload["text"] == "Plain body"
    assert payload["html"] == "<p>HTML body</p>"
    attachment = payload["attachments"][0]
    assert attachment["filename"] == "invoice.pdf"
    assert attachment["type"] == "application/pdf"
    assert base64.b64decode(attachment["content"]) == b"synthetic-pdf"


@pytest.mark.parametrize(
    ("status", "api_code", "permanent", "ambiguous"),
    [
        (400, 10202, True, False),
        (401, 10101, True, False),
        (409, 10206, False, False),
        (429, 10004, False, False),
        (500, 10002, False, True),
    ],
)
def test_api_failures_have_safe_retry_classification(status, api_code, permanent, ambiguous):
    response = _Response(status, {"success": False, "errors": [{"code": api_code, "message": "safe-code"}]})
    connection = Mock()
    connection.getresponse.return_value = response
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert caught.value.permanent is permanent
    assert caught.value.ambiguous is ambiguous
    assert len(caught.value.code) <= 40
    assert "recipient@example.test" not in str(caught.value)
    assert "synthetic-token" not in str(caught.value)


def test_transport_failure_after_post_is_ambiguous_without_leaking_details():
    connection = Mock()
    connection.getresponse.side_effect = OSError("token=synthetic-token recipient@example.test")
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert caught.value.ambiguous
    assert not caught.value.permanent
    assert "synthetic-token" not in str(caught.value)
    assert "recipient@example.test" not in str(caught.value)


def test_backend_rejects_multiple_recipients_without_network_request():
    connection = Mock()
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        with pytest.raises(CloudflareDeliveryError):
            CloudflareBackend("account-123", "synthetic-token").send_messages(
                [_message(to=["recipient@example.test", "other@example.test"])]
            )
    connection.request.assert_not_called()


@pytest.mark.parametrize("sender", ["sender@example.test", "=?utf-8?b?SsO2cmc=?= <sender@example.test>"])
def test_sender_name_is_optional_and_encoded_words_are_decoded(sender):
    response = _Response(
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "delivered": ["recipient@example.test"],
                "queued": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    connection = Mock()
    connection.getresponse.return_value = response
    message = _message(from_email=sender)
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        assert CloudflareBackend("account-123", "synthetic-token").send_messages([message]) == 1
    payload = json.loads(connection.request.call_args.kwargs["body"])
    assert payload["from"]["address"] == "sender@example.test"
    if sender.startswith("=?"):
        assert payload["from"]["name"] == "Jörg"
    else:
        assert "name" not in payload["from"]


@pytest.mark.parametrize("status", [201, 202, 204])
def test_non_200_success_status_is_ambiguous(status):
    connection = Mock()
    connection.getresponse.return_value = _Response(status, {})
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert caught.value.ambiguous


def test_conflicting_status_arrays_are_ambiguous():
    connection = Mock()
    connection.getresponse.return_value = _Response(
        200,
        {
            "success": True,
            "result": {
                "delivered": ["recipient@example.test"],
                "queued": ["recipient@example.test"],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert caught.value.ambiguous
    assert caught.value.code == "conflicting_recipient_status"


def test_invalid_address_and_token_controls_are_rejected_before_network():
    connection = Mock()
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        with pytest.raises(CloudflareDeliveryError):
            CloudflareBackend("account-123", "bad\ntoken")
        with pytest.raises(CloudflareDeliveryError):
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message(from_email="Not an address")])
    connection.request.assert_not_called()


@pytest.mark.parametrize(
    "outcome", ["suppressed_recipients", "permanent_bounces", "errors", "unknown", "null", "extra"]
)
def test_acceptance_needs_one_unambiguous_recipient_and_no_api_errors(outcome):
    address = "recipient@example.test"
    result = {"queued": [], "delivered": [], "permanent_bounces": [], "suppressed_recipients": []}
    data = {"success": True, "errors": [], "result": result}
    if outcome in result:
        result[outcome] = [address]
    elif outcome == "errors":
        result["queued"] = [address]
        data["errors"] = [{"code": 10001}]
    elif outcome == "extra":
        result["delivered"] = [address, "other@example.test"]
    elif outcome == "null":
        result["delivered"] = None
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https:
        https.return_value.getresponse.return_value = _Response(200, data)
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert caught.value.permanent is (outcome in result)
    assert caught.value.ambiguous is (outcome not in result)


def test_client_refuses_dangerous_filename_and_non_ascii_token_before_connect():
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https:
        with pytest.raises(CloudflareDeliveryError):
            CloudflareBackend("account-123", "ü")
        msg = _message()
        msg.attach("a\x00b.pdf", b"x", "application/pdf")
        with pytest.raises(CloudflareDeliveryError):
            CloudflareBackend("account-123", "synthetic-token").send_messages([msg])
        https.assert_not_called()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("person@bücher.example", "person@xn--bcher-kva.example"),
        ("MiXeD@xn--bcher-kva.example", "MiXeD@xn--bcher-kva.example"),
        ("person@example.test", "person@example.test"),
    ],
)
def test_cloudflare_address_canonicalizes_domain_without_changing_local_part(value, expected):
    assert cloudflare_address(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "Person <person@example.test>",
        "person@example.test,other@example.test",
        "person@bücher.example.",
        "person@xn--.example",
        "üser@example.test",
        "person@-invalid.example",
        "person@example.test ",
    ],
)
def test_cloudflare_address_rejects_ambiguous_or_lossy_input(value):
    with pytest.raises(CloudflareDeliveryError):
        cloudflare_address(value)


def test_recipient_and_reply_to_use_same_canonical_address_in_request_and_result():
    response = _Response(
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "delivered": ["person@xn--bcher-kva.example"],
                "queued": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    connection = Mock()
    connection.getresponse.return_value = response
    message = _message(to=["person@bücher.example"], reply_to=["response@bücher.example"])
    with patch("billing.cloudflare_email.http.client.HTTPSConnection", return_value=connection):
        assert CloudflareBackend("account-123", "synthetic-token").send_messages([message]) == 1
    payload = json.loads(connection.request.call_args.kwargs["body"])
    assert payload["to"] == "person@xn--bcher-kva.example"
    assert payload["reply_to"] == "response@xn--bcher-kva.example"


def test_pre_post_connection_failure_can_safely_retry():
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https:
        https.return_value.connect.side_effect = TimeoutError("private connection detail")
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert not caught.value.permanent and not caught.value.ambiguous
    https.return_value.request.assert_not_called()


@pytest.mark.parametrize(
    "status,errors,permanent,ambiguous",
    [
        (500, [{"code": 10003}], True, False),
        (503, [{"code": 10100}, {"code": 10002}], False, True),
        (503, [{"code": 10100}], False, False),
    ],
)
def test_service_errors_only_retry_recovery_on_definite_failure(status, errors, permanent, ambiguous):
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https:
        https.return_value.getresponse.return_value = _Response(status, {"success": False, "errors": errors})
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message()])
    assert caught.value.permanent is permanent
    assert caught.value.ambiguous is ambiguous


@pytest.mark.parametrize(
    "invalid",
    [
        "a@ex\u200bample.test",
        "a@xn--a.test",
        "a@bad..test",
        "a" * 65 + "@müller.test",
        "a" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 54 + ".müller.test",
        "a@bücher.test,other@example.test",
        "a@bücher.test\r\nTo: other@example.test",
        "a@bücher.test (multiple)",
    ],
)
def test_cloudflare_invalid_or_overlong_addresses_fail_before_network(invalid):
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https:
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message(to=[invalid])])
        assert caught.value.permanent
        https.assert_not_called()


@pytest.mark.parametrize(
    "sender",
    ["one@example.test, two@example.test", "Team <one@example.test>, <two@example.test>", "one@example.test (extra)"],
)
def test_cloudflare_rejects_ambiguous_sender_headers(sender):
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https:
        with pytest.raises(CloudflareDeliveryError) as caught:
            CloudflareBackend("account-123", "synthetic-token").send_messages([_message(from_email=sender)])
        assert caught.value.permanent
        https.assert_not_called()
