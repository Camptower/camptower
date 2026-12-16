"""Personal settings for the authenticated back-office account."""

from typing import cast

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import UserProfile
from .notification_views import account_notification_context
from .pwa_views import pwa_template_context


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
    phone = UserProfile.objects.filter(user=user).values_list("phone", flat=True).first() or ""
    form = OwnProfileForm(request.POST if request.method == "POST" else None, instance=user, initial={"phone": phone})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            account = form.save(commit=False)
            account.save(update_fields=("first_name", "last_name"))
            if form.cleaned_data["phone"] != phone:
                UserProfile.objects.update_or_create(user=user, defaults={"phone": form.cleaned_data["phone"]})
        messages.success(request, "Profileinstellungen gespeichert.")
        return redirect("own-profile")

    notification_context = (
        account_notification_context(user) if settings.WEB_PUSH_ENABLED else pwa_template_context("admin")
    )
    return render(request, "billing/own_profile.html", {"form": form, **notification_context})
