"""Personal settings for the authenticated back-office account."""

from typing import cast

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .login_email_change import login_email_change_profile_context
from .models import Camp, UserProfile
from .notification_views import account_notification_context
from .operator_policy import push_policy
from .permissions import is_editor
from .pwa_views import pwa_template_context

PROFILE_RETURN_VIEWS = {
    "admin-guide",
    "camp-attendance-overview",
    "camp-detail",
    "camp-participant-settlements",
    "camp-downloads",
    "camp-edit",
    "camp-kiosk-access-settings",
    "camp-list",
    "camp-meal-overview",
    "camp-position-report",
    "consent-overview",
    "consent-rules-manage",
    "deployment-update",
    "email-settings",
    "legal-page-settings",
    "notification-settings",
    "participant-detail",
    "participant-edit",
    "passkey-manage",
    "price-rules-manage",
    "shift-manage",
    "user-edit",
    "user-list",
}


def _profile_return_path(request: HttpRequest) -> str:
    """Accept an origin-relative path to an established administration page."""
    target = request.GET.get("next", "")
    if (
        not target.startswith("/")
        or len(target) > 256
        or any(character in target for character in "?#\\")
        or not url_has_allowed_host_and_scheme(target, allowed_hosts=set(), require_https=request.is_secure())
    ):
        return ""
    try:
        return target if resolve(target).url_name in PROFILE_RETURN_VIEWS else ""
    except Resolver404:
        return ""


def _profile_camp(user: User, return_path: str) -> Camp | None:
    """Keep camp navigation for editors returning to a camp-specific view."""
    if not return_path or not is_editor(user):
        return None
    camp_id = resolve(return_path).kwargs.get("camp_id")
    if not isinstance(camp_id, int) or not 0 < camp_id < 2**63:
        return None
    return Camp.objects.filter(pk=camp_id).first()


class OwnProfileForm(forms.ModelForm):
    """Allow changes to contact fields only, never login or authorization fields."""

    first_name = forms.CharField(label="Vorname", max_length=150, required=False)
    last_name = forms.CharField(label="Nachname", max_length=150, required=False)
    phone = forms.CharField(
        label="Telefon", max_length=80, required=False, widget=forms.TextInput(attrs={"type": "tel"})
    )

    class Meta:
        model = User
        fields = ("first_name", "last_name")


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def own_profile(request: HttpRequest) -> HttpResponse:
    """Display or update only the signed-in user's profile."""
    user = cast(User, request.user)
    return_path = _profile_return_path(request)
    phone = UserProfile.objects.filter(user=user).values_list("phone", flat=True).first() or ""
    form = OwnProfileForm(request.POST if request.method == "POST" else None, instance=user, initial={"phone": phone})
    if request.method == "POST":
        json_response = request.get_preferred_type(["text/html", "application/json"]) == "application/json"
        contextual_dialog = json_response and request.headers.get("X-CampTower-Dialog") == "1"
        if form.is_valid():
            with transaction.atomic():
                account = form.save(commit=False)
                account.save(update_fields=("first_name", "last_name"))
                if form.cleaned_data["phone"] != phone:
                    UserProfile.objects.update_or_create(user=user, defaults={"phone": form.cleaned_data["phone"]})
            messages.success(request, "Profileinstellungen gespeichert.")
            profile_url = reverse("own-profile", query={"next": return_path} if return_path else None)
            if contextual_dialog:
                return JsonResponse({"saved": True})
            if json_response:
                return JsonResponse({"location": profile_url})
            return redirect(profile_url)
        if json_response:
            return JsonResponse({"fields": str(form.as_p())}, status=422)

    notification_context = (
        account_notification_context(user) if push_policy().enabled else pwa_template_context("admin")
    )
    return render(
        request,
        "billing/own_profile.html",
        {
            "form": form,
            "close_url": return_path or reverse("camp-list"),
            "camp": _profile_camp(user, return_path),
            **notification_context,
            **login_email_change_profile_context(user, request),
        },
    )
