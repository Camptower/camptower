"""Camp-scoped administrative review of external guardian contacts."""

from typing import Any, cast

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .consent_requirements import get_consent_requirements_for_subjects
from .feature_controls import feature_enabled
from .models import (
    Camp,
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    Participant,
    ParticipantFamilyMember,
)
from .permissions import admin_required


class GuardianContactForm(forms.Form):
    subject_type = forms.ChoiceField(
        label="Identität des Kindes",
        choices=(("participant", "Teilnehmende Person"), ("family_member", "Familienmitglied")),
    )
    subject_id = forms.IntegerField(label="Kind", min_value=1)
    name = forms.CharField(label="Name der Kontaktperson", max_length=160)
    email = forms.EmailField(label="E-Mail-Adresse", max_length=254, required=False)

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
        if action in {"send_invitation", "renew_invitation"}:
            contact_id = _positive_post_id(request, "contact_id")
            definition_id = _positive_post_id(request, "definition_id")
            if contact_id is None or definition_id is None:
                return HttpResponse(status=400)
            from . import consent_guardian_delivery

            delivery = (
                consent_guardian_delivery.renew_guardian_invitation
                if action == "renew_invitation"
                else consent_guardian_delivery.send_guardian_invitation
            )
            try:
                result = delivery(
                    actor=request.user,
                    camp_id=camp.pk,
                    contact_id=contact_id,
                    definition_id=definition_id,
                )
            except PermissionDenied:
                return HttpResponse(status=404)
            except (
                consent_guardian_delivery.GuardianInvitationRateLimited,
                consent_guardian_delivery.GuardianInvitationAlreadyActive,
                consent_guardian_delivery.GuardianInvitationDeliveryError,
                ValidationError,
            ) as error:
                messages.error(request, str(error))
            else:
                if result.delivery_status == "sent":
                    messages.success(request, "Die neutrale Einladung wurde an die bestätigte Kontaktadresse gesendet.")
                elif result.delivery_status == "scheduled":
                    messages.info(request, "Der E-Mail-Versand wird nach Abschluss der Transaktion ausgelöst.")
                else:
                    messages.error(request, "Die Einladung wurde nicht gesendet.")
            return redirect("consent-guardian-contacts", camp_id=camp.pk)
        if action == "revoke_invitation":
            from uuid import UUID

            from . import consent_guardian_delivery

            try:
                ticket_id = UUID(request.POST.get("ticket_id", ""))
            except (ValueError, AttributeError):
                return HttpResponse(status=400)
            try:
                revoked = consent_guardian_delivery.revoke_guardian_invitation(
                    actor=request.user,
                    camp_id=camp.pk,
                    ticket_id=ticket_id,
                )
            except PermissionDenied:
                return HttpResponse(status=404)
            if revoked:
                messages.success(request, "Der Einmalzugang wurde widerrufen.")
            else:
                messages.info(request, "Der Einmalzugang war bereits verbraucht oder widerrufen.")
            return redirect("consent-guardian-contacts", camp_id=camp.pk)
        if action == "create":
            form = GuardianContactForm(request.POST, camp=camp)
            if form.is_valid():
                subject = form.cleaned_data["subject"]
                owner = {"participant": subject} if isinstance(subject, Participant) else {"family_member": subject}
                with transaction.atomic():
                    Camp.objects.select_for_update().get(pk=camp.pk)
                    profile, _ = ConsentProfile.objects.get_or_create(**owner)
                    email = form.cleaned_data["email"].strip().casefold()
                    if email:
                        ConsentGuardianContact.objects.get_or_create(
                            profile=profile,
                            email=email,
                            defaults={"name": form.cleaned_data["name"].strip()},
                        )
                    else:
                        ConsentGuardianContact.objects.create(
                            profile=profile,
                            email="",
                            name=form.cleaned_data["name"].strip(),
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
            if action == "revoke":
                with transaction.atomic():
                    Camp.objects.select_for_update().get(pk=camp.pk)
                    contact = get_object_or_404(scoped.select_for_update(of=("self",)), pk=int(value))
                    tickets = list(
                        ConsentGuardianInvite.objects.select_for_update(of=("self",))
                        .filter(contact=contact)
                        .order_by("pk")
                    )
                    revoked_at = timezone.now()
                    for ticket in tickets:
                        fields = []
                        if ticket.invalidated_at is None:
                            ticket.invalidated_at = revoked_at
                            fields.append("invalidated_at")
                        if ticket.consumed_at is None and ticket.revoked_at is None:
                            ticket.revoked_at = revoked_at
                            fields.append("revoked_at")
                        if fields:
                            ticket.save(update_fields=fields)
                    if contact.status != ConsentGuardianContact.Status.REVOKED:
                        contact.status = ConsentGuardianContact.Status.REVOKED
                        contact.verification_basis = contact.verification_basis or "Zuordnung widerrufen"
                        contact.verified_by = contact.verified_by or cast(Any, request.user)
                        contact.verified_at = contact.verified_at or revoked_at
                        contact.save(update_fields=["status", "verification_basis", "verified_by", "verified_at"])
                return redirect("consent-guardian-contacts", camp_id=camp.pk)
            with transaction.atomic():
                Camp.objects.select_for_update().get(pk=camp.pk)
                contact = get_object_or_404(
                    scoped.select_for_update(of=("self",)).select_related(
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
    consent_active = feature_enabled(camp, "consent")
    subjects_by_contact = {
        contact.pk: subject
        for contact in contact_list
        if (subject := (contact.profile.participant or contact.profile.family_member)) is not None
    }
    contact_ids = list(subjects_by_contact)
    batched_requirements = get_consent_requirements_for_subjects(list(subjects_by_contact.values()))
    requirements_by_contact = dict(zip(contact_ids, batched_requirements, strict=True))
    relevant_pairs = {
        (contact.pk, requirement.definition.pk)
        for contact in contact_list
        for requirement in requirements_by_contact.get(contact.pk, [])
        if requirement.role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        and requirement.status in {"pending", "unresolved"}
    }
    latest_invite_by_pair: dict[tuple[int, int], ConsentGuardianInvite] = {}
    if relevant_pairs:
        contact_ids_by_definition: dict[int, set[int]] = {}
        for contact_id, definition_id in relevant_pairs:
            contact_ids_by_definition.setdefault(definition_id, set()).add(contact_id)
        invite_scope = Q()
        for definition_id, pair_contact_ids in contact_ids_by_definition.items():
            invite_scope |= Q(definition_id=definition_id, contact_id__in=pair_contact_ids)
        invites = (
            ConsentGuardianInvite.objects.filter(
                invite_scope,
                definition__camp_id=camp.pk,
            )
            .only(
                "id",
                "contact_id",
                "definition_id",
                "invalidated_at",
                "consumed_at",
                "revoked_at",
                "expires_at",
                "created_at",
            )
            .order_by("contact_id", "definition_id", "-created_at", "id")
        )
        for loaded_ticket in invites:
            pair = (loaded_ticket.contact_id, loaded_ticket.definition_id)
            if pair in relevant_pairs:
                latest_invite_by_pair.setdefault(pair, loaded_ticket)

    for contact in contact_list:
        requirements = requirements_by_contact.get(contact.pk, [])
        guardian_requirements = [
            requirement
            for requirement in requirements
            if requirement.role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
            and requirement.status in {"pending", "unresolved"}
        ]
        guardian_actions = []
        for requirement in guardian_requirements:
            definition = requirement.definition
            invitation_ticket = latest_invite_by_pair.get((contact.pk, definition.pk))
            ticket_state = ""
            active_ticket = None
            if invitation_ticket is not None:
                if invitation_ticket.invalidated_at is not None:
                    ticket_state = "Einmalzugang widerrufen."
                elif invitation_ticket.consumed_at is not None:
                    ticket_state = "Einmalzugang eingelöst; dies bestätigt noch keine Erklärung."
                elif invitation_ticket.revoked_at is not None:
                    ticket_state = "Einmalzugang widerrufen."
                elif invitation_ticket.expires_at <= timezone.now():
                    ticket_state = "Einmalzugang abgelaufen."
                else:
                    ticket_state = "Einladung aktiv."
                    active_ticket = invitation_ticket
            can_revoke_ticket = bool(
                invitation_ticket is not None
                and invitation_ticket.invalidated_at is None
                and invitation_ticket.revoked_at is None
                and invitation_ticket.expires_at > timezone.now()
            )
            eligible = (
                consent_active
                and contact.status == ConsentGuardianContact.Status.VERIFIED
                and requirement.status == "pending"
            )
            guardian_actions.append(
                {
                    "definition": definition,
                    "status": requirement.status,
                    "reason": requirement.reason,
                    "ticket_state": ticket_state,
                    "active_ticket": active_ticket,
                    "ticket_to_revoke": invitation_ticket if can_revoke_ticket else None,
                    "can_revoke_ticket": can_revoke_ticket,
                    "eligible": eligible,
                    "can_send": eligible and active_ticket is None,
                    "can_renew": eligible and active_ticket is not None,
                }
            )
        cast(Any, contact).guardian_actions = guardian_actions
    return render(
        request,
        "billing/consent_guardians.html",
        {
            "camp": camp,
            "form": form,
            "contacts": contact_list,
            "feature_active": consent_active,
        },
    )


def _positive_post_id(request: HttpRequest, key: str) -> int | None:
    value = request.POST.get(key, "")
    if not value.isascii() or not value.isdigit() or len(value) > 18 or int(value) < 1:
        return None
    return int(value)
