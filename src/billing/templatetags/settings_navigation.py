from django import template

from billing.models import Camp

register = template.Library()

# Include global administration and authenticated account settings, not public or kiosk routes.
ADMIN_SECTIONS = {
    "camp-list": "",
    "camp-create": "",
    "admin-guide": "",
    "deployment-update": "",
    "preorder-settings": "",
    "passkey-manage": "",
    "own-profile": "own-profile",
    "notification-settings": "",
    "email-settings": "email-settings",
    "legal-page-settings": "legal-page-settings",
    "user-list": "user-list",
    "user-create": "user-list",
    "user-edit": "user-list",
    "user-password-reset": "user-list",
}


@register.inclusion_tag("includes/global_settings_nav.html")
def global_settings_navigation(current_route: str) -> dict[str, str | bool]:
    return {
        "show_settings_nav": current_route in ADMIN_SECTIONS,
        "current_route": current_route,
        "current_section": ADMIN_SECTIONS.get(current_route, ""),
    }


@register.simple_tag
def settings_sidebar_camp(current_route: str) -> Camp | None:
    if not ADMIN_SECTIONS.get(current_route):
        return None
    return Camp.objects.filter(is_active=True).only("id", "name", "year").first()


@register.filter
def settings_sidebar_section(current_route: str) -> str:
    return ADMIN_SECTIONS.get(current_route, "")
