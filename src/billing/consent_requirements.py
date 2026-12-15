"""Calculate current consent obligations for one camp identity."""

from dataclasses import dataclass
from typing import Literal, cast

from django.core.exceptions import ValidationError

from .models import (
    CampConsentDefinitionVersion,
    ConsentProfile,
    ConsentSubmission,
    Participant,
    ParticipantFamilyMember,
)

RequirementStatus = Literal["not_required", "unresolved", "missing", "submitted", "approved", "rejected", "pending"]


@dataclass(frozen=True)
class ConsentRequirement:
    """One latest published requirement and its independently matched status."""

    definition: CampConsentDefinitionVersion
    role: str
    status: RequirementStatus
    submission: ConsentSubmission | None = None
    reason: str = ""


def get_consent_requirements(
    subject: Participant | ParticipantFamilyMember,
) -> list[ConsentRequirement]:
    """Return current published declaration requirements for a participant identity.

    Guardian requirements remain pending until a separately verified guardian
    submission flow exists. Historical kiosk submissions are always self-submissions.
    """
    if isinstance(subject, ParticipantFamilyMember):
        camp = subject.guardian.camp
        profile_filter: dict[str, object] = {"family_member": subject}
    else:
        camp = subject.camp
        profile_filter = {"participant": subject}

    published = CampConsentDefinitionVersion.objects.filter(camp=camp, status="published")
    latest_by_key: dict[str, CampConsentDefinitionVersion] = {}
    for definition in published.order_by("key", "-version"):
        latest_by_key.setdefault(definition.key, definition)

    try:
        age = subject.age_on(camp.starts_on) if camp.starts_on is not None else None
    except ValidationError:
        age = None
    profile = ConsentProfile.objects.filter(**profile_filter).first()
    requirements: list[ConsentRequirement] = []
    for definition in latest_by_key.values():
        if definition.kind != CampConsentDefinitionVersion.Kind.DECLARATION:
            continue
        if not definition.required:
            submission = None
            if profile is not None and definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.SELF:
                submission = (
                    ConsentSubmission.objects.filter(profile=profile, definition=definition)
                    .defer("attachment_data")
                    .order_by("-revision")
                    .first()
                )
            status = cast(RequirementStatus, submission.status) if submission is not None else "not_required"
            requirements.append(ConsentRequirement(definition, definition.declarant_role, status, submission))
            continue
        in_scope: bool | None = True
        if definition.target_group == CampConsentDefinitionVersion.TargetGroup.MINORS:
            in_scope = None if age is None else age < 18
        if in_scope is None:
            status = "unresolved"
        elif not in_scope:
            status = "not_required"
        elif definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN:
            submission = None
            if profile is not None:
                submission = (
                    ConsentSubmission.objects.filter(
                        profile=profile,
                        definition=definition,
                        guardian_contact__profile=profile,
                        guardian_contact__verified_at__isnull=False,
                        guardian_contact__verified_by__isnull=False,
                    )
                    .defer("attachment_data")
                    .exclude(guardian_contact__verification_basis="")
                    .order_by("-revision")
                    .first()
                )
            status = cast(RequirementStatus, submission.status) if submission is not None else "pending"
            requirements.append(
                ConsentRequirement(
                    definition,
                    "guardian",
                    status,
                    submission,
                    reason="Vertretungserklärung wird geprüft." if status == "submitted" else "",
                )
            )
            continue
        else:
            submission = None
            if profile is not None:
                submission = (
                    ConsentSubmission.objects.filter(profile=profile, definition=definition)
                    .defer("attachment_data")
                    .order_by("-revision")
                    .first()
                )
            status = cast(RequirementStatus, submission.status) if submission is not None else "missing"
            requirements.append(ConsentRequirement(definition, "self", status, submission))
            continue
        role = definition.declarant_role
        requirements.append(
            ConsentRequirement(
                definition,
                role,
                status,
                reason=(
                    "Vertretungsprüfung und gesonderte Einreichung sind noch nicht verfügbar."
                    if status == "pending"
                    else "Alter oder Lagerbeginn muss erst geklärt werden."
                    if status == "unresolved"
                    else ""
                ),
            )
        )
    return requirements
