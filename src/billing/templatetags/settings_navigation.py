from django import template

register = template.Library()

# Include global administration and authenticated account settings, not public or kiosk routes.
ADMIN_SECTIONS = {
    "camp-list": "",
    "camp-create": "",
    "admin-guide": "",
    "deployment-update": "",
    "preorder-settings": "",
    "passkey-manage": "",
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
