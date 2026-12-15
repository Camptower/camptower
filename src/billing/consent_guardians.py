"""Camp-scoped administrative review of external guardian contacts."""

from typing import Any, cast

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Camp, ConsentGuardianContact, ConsentProfile, Participant, ParticipantFamilyMember
from .permissions import admin_required


class GuardianContactForm(forms.Form):
    subject_type = forms.ChoiceField(
        label="Identität des Kindes",
        choices=(("participant", "Teilnehmende Person"), ("family_member", "Familienmitglied")),
    )
    subject_id = forms.IntegerField(label="Kind", min_value=1)
    name = forms.CharField(label="Name der Kontaktperson", max_length=160)
    email = forms.EmailField(label="E-Mail-Adresse", max_length=254)

    def __init__(self, *args, camp: Camp, **kwargs):
        self.camp = camp
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        subject_type, subject_id = cleaned.get("subject_type"), cleaned.get("subject_id")
        if subject_type == "participant" and subject_id:
            cleaned["subject"] = Participant.objects.filter(camp=self.camp, pk=subject_id).first()
        elif subject_type == "family_member" and subject_id:
            cleaned["subject"] = ParticipantFamilyMember.objects.filter(guardian__camp=self.camp, pk=subject_id).first()
        if subject_type and subject_id and cleaned.get("subject") is None:
            self.add_error("subject_id", "Das Kind gehört nicht zu diesem Lager.")
        return cleaned


@admin_required
@require_http_methods(["GET", "POST"])
def guardian_contacts(request: HttpRequest, camp_id: int) -> HttpResponse:
    camp = get_object_or_404(Camp, pk=camp_id)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create":
            form = GuardianContactForm(request.POST, camp=camp)
            if form.is_valid():
                subject = form.cleaned_data["subject"]
                owner = {"participant": subject} if isinstance(subject, Participant) else {"family_member": subject}
                with transaction.atomic():
                    Camp.objects.select_for_update().get(pk=camp.pk)
                    profile, _ = ConsentProfile.objects.get_or_create(**owner)
                    ConsentGuardianContact.objects.get_or_create(
                        profile=profile,
                        email=form.cleaned_data["email"].strip().casefold(),
                        defaults={"name": form.cleaned_data["name"].strip()},
                    )
                messages.success(request, "Kontaktperson wurde ungeprüft gespeichert.")
                return redirect("consent-guardian-contacts", camp_id=camp.pk)
        elif action in {"verify", "revoke"}:
            value = request.POST.get("contact_id", "")
            if not value.isascii() or not value.isdigit() or len(value) > 18:
                return HttpResponse(status=400)
            scoped = ConsentGuardianContact.objects.filter(
                Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp)
            )
            with transaction.atomic():
                Camp.objects.select_for_update().get(pk=camp.pk)
                contact = get_object_or_404(
                    scoped.select_for_update().select_related(
                        "profile__participant", "profile__family_member__guardian"
                    ),
                    pk=int(value),
                )
            if action == "verify":
                basis = request.POST.get("verification_basis", "").strip()
                if not basis or len(basis) > 2000:
                    return HttpResponse("Eine Prüfgrundlage ist erforderlich.", status=400)
                contact.status = ConsentGuardianContact.Status.VERIFIED
                contact.verification_basis = basis
                contact.verified_by = cast(Any, request.user)
                contact.verified_at = timezone.now()
            else:
                contact.status = ConsentGuardianContact.Status.REVOKED
                contact.verification_basis = contact.verification_basis or "Zuordnung widerrufen"
                contact.verified_by = contact.verified_by or cast(Any, request.user)
                contact.verified_at = contact.verified_at or timezone.now()
            try:
                contact.save(update_fields=["status", "verification_basis", "verified_by", "verified_at"])
            except ValidationError as error:
                return HttpResponse(" ".join(error.messages), status=400)
            return redirect("consent-guardian-contacts", camp_id=camp.pk)
        else:
            return HttpResponse(status=400)
    else:
        form = GuardianContactForm(camp=camp)

    participant_contacts = ConsentGuardianContact.objects.filter(profile__participant__camp=camp).select_related(
        "profile__participant", "profile__family_member__guardian", "verified_by"
    )
    family_contacts = ConsentGuardianContact.objects.filter(profile__family_member__guardian__camp=camp).select_related(
        "profile__participant", "profile__family_member__guardian", "verified_by"
    )
    contact_list = list(participant_contacts) + list(family_contacts)
    return render(request, "billing/consent_guardians.html", {"camp": camp, "form": form, "contacts": contact_list})
