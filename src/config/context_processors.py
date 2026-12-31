from typing import Any

from django.http import HttpRequest
from django.utils.functional import SimpleLazyObject

from billing.branding import template_branding
from billing.operator_policy import passkey_policy, push_policy
from billing.pwa_views import pwa_template_context


def optional_authentication_features(request: HttpRequest) -> dict[str, Any]:
    """Expose optional authentication feature flags to server-rendered templates."""
    return {
        "brand": SimpleLazyObject(lambda: template_branding(request)),
        "passkey_enabled": SimpleLazyObject(lambda: passkey_policy().enabled),
        "web_push_enabled": SimpleLazyObject(lambda: push_policy().enabled),
        **pwa_template_context("admin"),
    }
