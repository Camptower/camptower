"""Calculate current consent obligations for one camp identity."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal, cast

from django.core.exceptions import ValidationError
from django.db.models import Q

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
    return get_consent_requirements_for_subjects([subject])[0]


def get_consent_requirements_for_subjects(
    subjects: list[Participant | ParticipantFamilyMember],
) -> list[list[ConsentRequirement]]:
    """Resolve current requirements for many identities with bounded camp-level queries.

    Results preserve input order. Definitions, profiles, and submissions are loaded in
    batches per camp; attachment bytes are excluded from all status metadata queries.
    """
    results: list[list[ConsentRequirement]] = [[] for _ in subjects]
    grouped: dict[int, list[tuple[int, Participant | ParticipantFamilyMember]]] = defaultdict(list)
    camps = {}
    for index, subject in enumerate(subjects):
        camp = subject.guardian.camp if isinstance(subject, ParticipantFamilyMember) else subject.camp
        camps[camp.pk] = camp
        grouped[camp.pk].append((index, subject))

    for camp_id, indexed_subjects in grouped.items():
        camp = camps[camp_id]
        latest_by_key: dict[str, CampConsentDefinitionVersion] = {}
        for definition in (
            CampConsentDefinitionVersion.objects.filter(camp_id=camp_id, status="published")
            .defer("pdf_data")
            .order_by("key", "-version")
        ):
            latest_by_key.setdefault(definition.key, definition)
        declarations = [
            definition
            for definition in latest_by_key.values()
            if definition.kind == CampConsentDefinitionVersion.Kind.DECLARATION
        ]
        participant_ids = [subject.pk for _, subject in indexed_subjects if isinstance(subject, Participant)]
        family_member_ids = [
            subject.pk for _, subject in indexed_subjects if isinstance(subject, ParticipantFamilyMember)
        ]
        profiles_by_owner: dict[tuple[str, int], ConsentProfile] = {}
        if participant_ids or family_member_ids:
            owner_query = Q()
            if participant_ids:
                owner_query |= Q(participant_id__in=participant_ids)
            if family_member_ids:
                owner_query |= Q(family_member_id__in=family_member_ids)
            for loaded_profile in ConsentProfile.objects.filter(owner_query).only(
                "pk", "participant_id", "family_member_id"
            ):
                if loaded_profile.participant_id is not None:
                    profiles_by_owner[("participant", loaded_profile.participant_id)] = loaded_profile
                elif loaded_profile.family_member_id is not None:
                    profiles_by_owner[("family_member", loaded_profile.family_member_id)] = loaded_profile

        profile_ids = [profile.pk for profile in profiles_by_owner.values()]
        definition_ids = [definition.pk for definition in declarations]
        latest_any: dict[tuple[int, int], ConsentSubmission] = {}
        latest_verified_guardian: dict[tuple[int, int], ConsentSubmission] = {}
        if profile_ids and definition_ids:
            submissions = (
                ConsentSubmission.objects.filter(profile_id__in=profile_ids, definition_id__in=definition_ids)
                .select_related("guardian_contact", "guardian_signer_contact")
                .defer("attachment_data")
                .order_by("profile_id", "definition_id", "-revision", "-pk")
            )
            for loaded_submission in submissions:
                submission_pair = (loaded_submission.profile_id, loaded_submission.definition_id)
                latest_any.setdefault(submission_pair, loaded_submission)
                contact = loaded_submission.guardian_contact
                if (
                    contact is not None
                    and contact.profile_id == loaded_submission.profile_id
                    and contact.status == "verified"
                    and contact.verified_at is not None
                    and contact.verified_by_id is not None
                    and bool(contact.verification_basis.strip())
                ):
                    latest_verified_guardian.setdefault(submission_pair, loaded_submission)
                signer = loaded_submission.guardian_signer_contact
                if (
                    loaded_submission.intake_source == ConsentSubmission.IntakeSource.KIOSK_UPLOAD
                    and signer is not None
                    and signer.profile_id == loaded_submission.profile_id
                    and signer.status == "verified"
                    and signer.verified_at is not None
                    and signer.verified_by_id is not None
                    and bool(signer.verification_basis.strip())
                ):
                    latest_verified_guardian.setdefault(submission_pair, loaded_submission)

        for index, subject in indexed_subjects:
            owner_key = (
                ("family_member", subject.pk)
                if isinstance(subject, ParticipantFamilyMember)
                else ("participant", subject.pk)
            )
            subject_profile = profiles_by_owner.get(owner_key)
            try:
                age = subject.age_on(camp.starts_on) if camp.starts_on is not None else None
            except ValidationError:
                age = None
            requirements: list[ConsentRequirement] = []
            for definition in declarations:
                pair = (subject_profile.pk, definition.pk) if subject_profile is not None else None
                if not definition.required:
                    matched_submission = (
                        latest_any.get(pair)
                        if pair is not None
                        and definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.SELF
                        else None
                    )
                    status = (
                        cast(RequirementStatus, matched_submission.status)
                        if matched_submission is not None
                        else "not_required"
                    )
                    requirements.append(
                        ConsentRequirement(definition, definition.declarant_role, status, matched_submission)
                    )
                    continue

                in_scope: bool | None = True
                if definition.target_group == CampConsentDefinitionVersion.TargetGroup.MINORS:
                    in_scope = None if age is None else age < 18
                if in_scope is None:
                    status = "unresolved"
                elif not in_scope:
                    status = "not_required"
                elif definition.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN:
                    matched_submission = latest_verified_guardian.get(pair) if pair is not None else None
                    status = (
                        cast(RequirementStatus, matched_submission.status)
                        if matched_submission is not None
                        else "pending"
                    )
                    requirements.append(
                        ConsentRequirement(
                            definition,
                            "guardian",
                            status,
                            matched_submission,
                            reason="Vertretungserklärung wird geprüft." if status == "submitted" else "",
                        )
                    )
                    continue
                else:
                    matched_submission = latest_any.get(pair) if pair is not None else None
                    status = (
                        cast(RequirementStatus, matched_submission.status)
                        if matched_submission is not None
                        else "missing"
                    )
                    requirements.append(ConsentRequirement(definition, "self", status, matched_submission))
                    continue

                requirements.append(
                    ConsentRequirement(
                        definition,
                        definition.declarant_role,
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
            results[index] = requirements
    return results
