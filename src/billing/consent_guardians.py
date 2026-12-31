"""Camp-scoped administrative review of external guardian contacts."""

import json
from collections import Counter, defaultdict
from typing import Any, cast
from uuid import UUID

from django import forms
from django.contrib import messages
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.http import HttpRequest, HttpResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import consent_guardian_delivery
from .consent_requirements import ConsentRequirement, get_consent_requirements_for_subjects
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

Subject = Participant | ParticipantFamilyMember
REVOCATION_SALT = "billing.guardian-revocation.v1"
REVOCATION_MAX_AGE = 60 * 60


def _subject_label(subject: Subject) -> str:
    if isinstance(subject, ParticipantFamilyMember):
        label = f"{subject.full_name} · Familienmitglied bei {subject.guardian.full_name}"
        if not subject.is_active:
            label += " · Inaktiv"
        participant = subject.guardian
    else:
        label = f"{subject.full_name} · Teilnehmende Person"
        participant = subject
    if participant.archived_at:
        return label + " · Archiviert"
    if participant.status == Participant.Status.CANCELLED:
        return label + " · Storniert"
    return label


def _subject_labels(camp: Camp) -> dict[Subject, str]:
    """Use the contact form's camp scope, including existing offline identities."""
    participants = Participant.objects.filter(camp=camp).only("first_name", "last_name", "status", "archived_at")
    members = (
        ParticipantFamilyMember.objects.filter(guardian__camp=camp)
        .select_related("guardian")
        .only(
            "first_name",
            "last_name",
            "is_active",
            "guardian__first_name",
            "guardian__last_name",
            "guardian__status",
            "guardian__archived_at",
        )
    )
    subjects: list[Subject] = [*participants, *members]
    subjects.sort(
        key=lambda person: (
            person.last_name.casefold(),
            person.first_name.casefold(),
            isinstance(person, ParticipantFamilyMember),
            _subject_label(person),
            person.pk,
        )
    )
    labels = {subject: _subject_label(subject) for subject in subjects}
    totals = Counter(label.casefold() for label in labels.values())
    seen: Counter[str] = Counter()
    for subject, label in labels.items():
        key = label.casefold()
        if totals[key] > 1:
            seen[key] += 1
            labels[subject] = f"{label} · Eintrag {seen[key]} von {totals[key]}"
    return labels


class GuardianContactForm(forms.Form):
    subject = forms.ChoiceField(
        label="Kind",
        error_messages={
            "required": "Bitte ein Kind aus diesem Lager auswählen.",
            "invalid_choice": "Die Auswahl ist nicht mehr gültig. Bitte das Kind erneut auswählen.",
        },
    )
    name = forms.CharField(label="Name der Kontaktperson", max_length=160)
    email = forms.EmailField(
        label="E-Mail-Adresse (optional)",
        max_length=254,
        required=False,
        help_text="Eine Einladung per E-Mail ist erst nach der Prüfung möglich.",
    )

    def __init__(self, *args, camp: Camp, **kwargs):
        super().__init__(*args, **kwargs)
        self.labels = _subject_labels(camp)
        self.subjects: dict[str, Subject] = {}
        choices = [("", "Kind auswählen")]
        for subject, label in self.labels.items():
            kind = "participant" if isinstance(subject, Participant) else "family_member"
            # A swapped type must not silently select another person with the same numeric ID.
            signer = signing.Signer(salt=f"billing.guardian-subject:{camp.pk}:{label}")
            value = signer.sign(f"{kind}:{subject.pk}")
            self.subjects[value] = subject
            choices.append((value, label))
        cast(forms.ChoiceField, self.fields["subject"]).choices = choices

    def clean_subject(self) -> Subject:
        if (
            "subject_type" in self.data
            or "subject_id" in self.data
            or (isinstance(self.data, QueryDict) and len(self.data.getlist("subject")) != 1)
        ):
            raise ValidationError("Bitte genau ein Kind auswählen.")
        return self.subjects[self.cleaned_data["subject"]]


def _contacts(camp: Camp) -> QuerySet[ConsentGuardianContact]:
    return ConsentGuardianContact.objects.filter(
        Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp)
    ).select_related("profile__participant__camp", "profile__family_member__guardian__camp", "verified_by")


@never_cache
@admin_required
@require_http_methods(["GET", "POST"])
def guardian_contacts(request: HttpRequest, camp_id: int) -> HttpResponse:
    camp = get_object_or_404(Camp, pk=camp_id)
    status = 200
    review_error = ""
    review_basis = ""
    failed_contact = None
    form = None
    if request.method == "POST":
        actions = request.POST.getlist("action")
        if len(actions) != 1:
            return HttpResponse(status=400)
        action = actions[0]
        if action in {"revoke", "revoke_invitation"}:
            return _review_revocation(request, camp, action)
        if "confirmation" in request.POST:
            return HttpResponse(status=400)
        if action in {"send_invitation", "renew_invitation"}:
            contact_id = _positive_post_id(request, "contact_id")
            definition_id = _positive_post_id(request, "definition_id")
            if contact_id is None or definition_id is None:
                return HttpResponse(status=400)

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
                messages.error(request, " ".join(error.messages) if isinstance(error, ValidationError) else str(error))
            else:
                if result.delivery_status == "sent":
                    messages.success(request, "Die neutrale Einladung wurde an die bestätigte Kontaktadresse gesendet.")
                elif result.delivery_status == "scheduled":
                    messages.info(request, "Der E-Mail-Versand wird nach Abschluss der Transaktion ausgelöst.")
                else:
                    messages.error(request, "Die Einladung wurde nicht gesendet.")
            return redirect("consent-guardian-contacts", camp_id=camp.pk)
        if action == "create":
            with transaction.atomic():
                Camp.objects.select_for_update().get(pk=camp.pk)
                form = GuardianContactForm(request.POST, camp=camp)
                status = 400
                if form.is_valid():
                    subject = form.cleaned_data["subject"]
                    owner = {"participant": subject} if isinstance(subject, Participant) else {"family_member": subject}
                    profile, _ = ConsentProfile.objects.get_or_create(**owner)
                    email = form.cleaned_data["email"].strip().casefold()
                    _, created = ConsentGuardianContact.objects.get_or_create(
                        profile=profile, email=email, defaults={"name": form.cleaned_data["name"]}
                    )
                    if created:
                        messages.success(request, "Kontaktperson wurde ungeprüft gespeichert.")
                    elif email:
                        messages.info(request, "Diese E-Mail-Adresse ist dem Kind bereits zugeordnet. Keine Änderung.")
                    else:
                        form.add_error(
                            "email",
                            "Für dieses Kind gibt es bereits einen Kontakt ohne E-Mail-Adresse. "
                            "Bitte eine E-Mail-Adresse angeben oder den vorhandenen Kontakt prüfen.",
                        )
                        status = 409
                    if not form.errors:
                        return redirect("consent-guardian-contacts", camp_id=camp.pk)
            form.fields[next(iter(form.errors))].widget.attrs["autofocus"] = True
        elif action == "verify":
            contact_id = _positive_post_id(request, "contact_id")
            if contact_id is None:
                return HttpResponse(status=400)
            with transaction.atomic():
                Camp.objects.select_for_update().get(pk=camp.pk)
                contact = get_object_or_404(_contacts(camp).select_for_update(of=("self",)), pk=contact_id)
                if contact.status != ConsentGuardianContact.Status.PENDING:
                    return _changed_contact(request, camp, status=400)
                values = request.POST.getlist("verification_basis")
                review_basis = values[0] if len(values) == 1 else ""
                basis = review_basis.strip()
                if len(values) > 1 or "\x00" in basis:
                    review_basis = ""
                    review_error = "Bitte eine gültige Prüfgrundlage angeben."
                elif not basis:
                    review_error = "Eine Prüfgrundlage ist erforderlich."
                elif len(basis) > 2000:
                    review_error = "Die Prüfgrundlage darf höchstens 2000 Zeichen lang sein."
                else:
                    contact.status = ConsentGuardianContact.Status.VERIFIED
                    contact.verification_basis = basis
                    contact.verified_by = cast(Any, request.user)
                    contact.verified_at = timezone.now()
                    try:
                        contact.save(update_fields=["status", "verification_basis", "verified_by", "verified_at"])
                    except ValidationError as error:
                        review_error = " ".join(error.messages)
                    else:
                        messages.success(request, "Vertretung bestätigt. Es wurde keine Einladung verschickt.")
                        return redirect("consent-guardian-contacts", camp_id=camp.pk)
                failed_contact = contact_id
                status = 400
        else:
            return HttpResponse(status=400)
    if form is None:
        form = GuardianContactForm(camp=camp)
    contacts = list(_contacts(camp))
    active = feature_enabled(camp, "consent")
    _prepare_actions(request, camp, contacts, form.labels, active)
    return render(
        request,
        "billing/consent_guardians.html",
        {
            "camp": camp,
            "form": form,
            "contacts": contacts,
            "feature_active": active,
            "failed_contact": failed_contact,
            "review_error": review_error,
            "review_basis": review_basis,
        },
        status=status,
    )


def _revocation(
    request: HttpRequest,
    camp: Camp,
    contact: ConsentGuardianContact,
    tickets: list[ConsentGuardianInvite],
    definition: CampConsentDefinitionVersion | None = None,
    *,
    obligations: list[ConsentRequirement] | None = None,
) -> dict[str, Any]:
    """Bind the decision to the displayed identity and affected grants, without serializing PII into HTML tokens."""
    state = [
        request.session.session_key,
        request.user.pk,
        camp.pk,
        camp.name,
        camp.year,
        contact.pk,
        contact.profile_id,
        contact.profile.participant_id,
        contact.profile.family_member_id,
        cast(Any, contact).subject_label,
        contact.name,
        contact.email,
        contact.status,
        contact.verified_at,
        contact.verified_by_id,
        contact.verification_basis,
        [definition.pk, definition.title, definition.version] if definition else None,
        # A new declaration can change the effect of ending the entire assignment.
        [[r.definition.pk, r.status, r.submission.pk if r.submission else None] for r in obligations or ()],
        [[t.pk, t.definition_id, t.consumed_at, t.revoked_at, t.invalidated_at, t.expires_at] for t in tickets],
    ]
    signer = signing.TimestampSigner(salt=REVOCATION_SALT)
    digest = signer.signature(json.dumps(state, default=str))
    return {
        "id": f"ticket-{contact.pk}-{definition.pk}" if definition else f"assignment-{contact.pk}",
        "target": tickets[0].pk if definition else contact.pk,
        "definition": definition,
        "digest": digest,
        "token": signer.sign(digest),
    }


def _prepare_actions(
    request: HttpRequest,
    camp: Camp,
    contacts: list[ConsentGuardianContact],
    labels: dict[Subject, str],
    consent_active: bool,
    *,
    lock: bool = False,
) -> dict[int, list[ConsentGuardianInvite]]:
    """Resolve the same actions for display and for a locked confirmation."""
    subjects = {
        contact.pk: subject
        for contact in contacts
        if (subject := (contact.profile.participant or contact.profile.family_member)) is not None
    }
    requirements = get_consent_requirements_for_subjects(list(subjects.values()))
    requirements_by_contact = dict(zip(subjects, requirements, strict=True))
    tickets: dict[int, list[ConsentGuardianInvite]] = defaultdict(list)
    invites = (
        ConsentGuardianInvite.objects.filter(contact_id__in=subjects, definition__camp_id=camp.pk)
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
        .order_by("pk")
    )
    if lock:
        invites = invites.defer(None).select_for_update(of=("self",))
    latest: dict[tuple[int, int], ConsentGuardianInvite] = {}
    for invite in invites:
        tickets[invite.contact_id].append(invite)
        pair = (invite.contact_id, invite.definition_id)
        if pair not in latest or invite.created_at > latest[pair].created_at:
            latest[pair] = invite

    for contact in contacts:
        row = cast(Any, contact)
        row.subject_label = labels.get(subjects[contact.pk], str(subjects[contact.pk]))
        obligations = [
            requirement
            for requirement in requirements_by_contact[contact.pk]
            if requirement.role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        ]
        row.revocation = None
        if contact.status != ConsentGuardianContact.Status.REVOKED:
            row.revocation = _revocation(request, camp, contact, tickets[contact.pk], obligations=obligations)
        guardian_actions = []
        for requirement in obligations:
            if requirement.status not in {"pending", "unresolved"}:
                continue
            definition = requirement.definition
            ticket = latest.get((contact.pk, definition.pk))
            ticket_state = ""
            active = False
            revoke = None
            if ticket is not None:
                if ticket.invalidated_at is not None or ticket.revoked_at is not None:
                    ticket_state = "Einmalzugang widerrufen."
                elif ticket.expires_at <= timezone.now():
                    ticket_state = "Einmalzugang abgelaufen."
                else:
                    active = ticket.consumed_at is None
                    ticket_state = "Einladung aktiv." if active else "Einmalzugang eingelöst. Erklärung noch offen."
                    revoke = _revocation(request, camp, contact, [ticket], definition)
            eligible = (
                consent_active
                and contact.status == ConsentGuardianContact.Status.VERIFIED
                and bool(contact.email)
                and requirement.status == "pending"
            )
            guardian_actions.append(
                {
                    "definition": definition,
                    "status": requirement.status,
                    "reason": requirement.reason,
                    "ticket_state": ticket_state,
                    "revocation": revoke,
                    "can_send": eligible and not active,
                    "can_renew": eligible and active,
                }
            )
        row.guardian_actions = guardian_actions
    return tickets


def _changed_contact(request: HttpRequest, camp: Camp, status: int = 409) -> HttpResponse:
    return render(request, "billing/consent_guardians.html", {"camp": camp, "conflict": True}, status=status)


@transaction.atomic
def _review_revocation(request: HttpRequest, camp: Camp, action: str) -> HttpResponse:
    """A plain POST previews the action. Only the dedicated confirmation button supplies the bound decision."""
    camp = get_object_or_404(Camp.objects.select_for_update(), pk=camp.pk)
    scoped = _contacts(camp).select_for_update(of=("self",))
    ticket_id = None
    if action == "revoke_invitation":
        if len(request.POST.getlist("ticket_id")) != 1 or "contact_id" in request.POST:
            return HttpResponse(status=400)
        try:
            ticket_id = UUID(request.POST["ticket_id"])
        except ValueError:
            return HttpResponse(status=400)
        contact = get_object_or_404(scoped, access_invites__pk=ticket_id, access_invites__definition__camp=camp)
    else:
        contact_id = _positive_post_id(request, "contact_id")
        if contact_id is None or "ticket_id" in request.POST:
            return HttpResponse(status=400)
        contact = get_object_or_404(scoped, pk=contact_id)
    tickets = _prepare_actions(
        request, camp, [contact], _subject_labels(camp), feature_enabled(camp, "consent"), lock=True
    )
    row = cast(Any, contact)
    decision = row.revocation
    if ticket_id is not None:
        decision = next(
            (
                item["revocation"]
                for item in row.guardian_actions
                if item["revocation"] and item["revocation"]["target"] == ticket_id
            ),
            None,
        )
    if decision is None:
        return _changed_contact(request, camp)
    tokens = request.POST.getlist("confirmation")
    if not tokens:
        return render(
            request, "billing/consent_guardians.html", {"camp": camp, "contact": contact, "revocation": decision}
        )
    try:
        digest = signing.TimestampSigner(salt=REVOCATION_SALT).unsign(tokens[0], max_age=REVOCATION_MAX_AGE)
    except signing.BadSignature:
        return _changed_contact(request, camp)
    if len(tokens) != 1 or not constant_time_compare(digest, decision["digest"]):
        return _changed_contact(request, camp)

    if ticket_id is not None:
        try:
            revoked = consent_guardian_delivery.revoke_guardian_invitation(
                actor=request.user, camp_id=camp.pk, ticket_id=ticket_id
            )
        except PermissionDenied:
            return HttpResponse(status=404)
        if not revoked:
            return _changed_contact(request, camp)
        messages.success(request, "Der Einmalzugang wurde widerrufen.")
    else:
        revoked_at = timezone.now()
        for ticket in tickets[contact.pk]:
            fields = []
            if ticket.invalidated_at is None:
                ticket.invalidated_at = revoked_at
                fields.append("invalidated_at")
            if ticket.consumed_at is None and ticket.revoked_at is None:
                ticket.revoked_at = revoked_at
                fields.append("revoked_at")
            if fields:
                ticket.save(update_fields=fields)
        contact.status = ConsentGuardianContact.Status.REVOKED
        contact.verification_basis = contact.verification_basis or "Zuordnung widerrufen"
        contact.verified_by = contact.verified_by or cast(Any, request.user)
        contact.verified_at = contact.verified_at or revoked_at
        contact.save(update_fields=["status", "verification_basis", "verified_by", "verified_at"])
        messages.success(request, "Die Zuordnung und alle zugehörigen Zugänge wurden widerrufen.")
    return redirect("consent-guardian-contacts", camp_id=camp.pk)


def _positive_post_id(request: HttpRequest, key: str) -> int | None:
    if len(request.POST.getlist(key)) != 1:
        return None
    value = request.POST[key]
    if not value.isascii() or not value.isdigit() or len(value) > 18 or int(value) < 1:
        return None
    return int(value)
