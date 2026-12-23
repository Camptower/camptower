from django import template

from billing.models import Camp
from billing.permissions import is_admin, is_editor
from billing.runtime_limits import mib_text

register = template.Library()
register.filter("mib", mib_text)

# Include global administration and authenticated account settings, not public or kiosk routes.
ADMIN_SECTIONS = {
    "camp-list": "camp-list",
    "camp-create": "camp-list",
    "admin-guide": "",
    "deployment-update": "",
    "limit-settings": "",
    "operator-settings": "",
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
def global_settings_navigation(current_route: str, user) -> dict:
    can_manage_users = is_admin(user)
    return {
        "operator_area": user.is_active
        and user.is_superuser
        and current_route in {"operator-settings", "limit-settings", "deployment-update"},
        "show_settings_nav": current_route in ADMIN_SECTIONS and (can_manage_users or current_route == "camp-list"),
        "can_manage_users": can_manage_users,
        "current_route": current_route,
        "current_section": ADMIN_SECTIONS.get(current_route, ""),
    }


@register.simple_tag(takes_context=True)
def settings_sidebar_camp(context, current_route: str) -> Camp | None:
    section = ADMIN_SECTIONS.get(current_route)
    request = context["request"]
    if not section or not is_editor(request.user):
        return None
    try:
        camp_id = int(request.GET.get("lager", ""))
    except ValueError:
        return None
    if not 0 < camp_id < 2**63:
        return None
    return Camp.objects.filter(pk=camp_id).only("id", "name", "year").first()


@register.filter
def settings_sidebar_section(current_route: str) -> str:
    return ADMIN_SECTIONS.get(current_route, "")
