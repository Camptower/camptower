from datetime import date

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from tests.factories import ParticipantFactory, SuperUserFactory


def _subject_choice(client, url, child):
    choices = client.get(url).context["form"].fields["subject"].choices
    return next(key for key, label in choices if label.startswith(f"{child.full_name} · Teilnehmende Person"))


def _confirm_revocation(client, url, data):
    preview = client.post(url, data)
    assert preview.status_code == 200
    return client.post(url, {**data, "confirmation": preview.context["revocation"]["token"]})


@pytest.mark.django_db
def test_admin_can_open_guardian_assignment_page_for_camp_identity():
    participant = ParticipantFactory()
    client = Client()
    client.force_login(SuperUserFactory())

    response = client.get(f"/camps/{participant.camp_id}/consent/guardians/")

    assert response.status_code == 200
    assert "Elternkontakte zuordnen" in response.content.decode()


@pytest.mark.django_db
def test_admin_can_create_contact_and_must_explicitly_verify_with_basis(client):
    from billing.models import ConsentGuardianContact, ConsentProfile

    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"
    response = client.post(
        url,
        {
            "action": "create",
            "subject": _subject_choice(client, url, participant),
            "name": "Sabine Beispiel",
            "email": "SABINE@example.test",
        },
    )
    assert response.status_code == 302
    contact = ConsentGuardianContact.objects.get()
    assert contact.profile == ConsentProfile.objects.get(participant=participant)
    assert contact.email == "sabine@example.test"
    assert contact.status == ConsentGuardianContact.Status.PENDING
    assert contact.verified_at is None

    response = client.post(
        url,
        {
            "action": "verify",
            "contact_id": contact.pk,
            "verification_basis": "Unterlagen geprüft",
        },
    )
    contact.refresh_from_db()
    assert response.status_code == 302
    assert contact.status == ConsentGuardianContact.Status.VERIFIED
    assert contact.verification_basis == "Unterlagen geprüft"
    assert contact.verified_by_id == int(client.session.get("_auth_user_id"))
    assert contact.verified_at is not None


@pytest.mark.django_db
def test_offline_guardian_contact_can_be_verified_without_enabling_access_or_email(client):
    from datetime import timedelta

    from django.core.exceptions import ValidationError

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import CampConsentDefinitionVersion, ConsentGuardianContact

    participant = ParticipantFactory()
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        key="offline",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic offline declaration",
        text="Synthetic content",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"
    created = client.post(
        url,
        {
            "action": "create",
            "subject": _subject_choice(client, url, participant),
            "name": "Synthetic guardian without email",
            "email": "",
        },
    )
    assert created.status_code == 302
    contact = ConsentGuardianContact.objects.get(profile__participant=participant)
    assert contact.email == ""
    verified = client.post(
        url,
        {"action": "verify", "contact_id": contact.pk, "verification_basis": "Paper proof checked offline"},
    )
    assert verified.status_code == 302
    contact.refresh_from_db()
    assert contact.status == ConsentGuardianContact.Status.VERIFIED
    with pytest.raises(ValidationError, match="E-Mail"):
        issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(minutes=5))


@pytest.mark.django_db
def test_admin_can_revoke_contact_and_foreign_camp_contacts_are_hidden(client):
    from billing.models import ConsentGuardianContact, ConsentProfile
    from tests.factories import CampFactory

    participant = ParticipantFactory()
    other_camp = CampFactory(name="Other camp", year=2026)
    other_participant = ParticipantFactory(camp=other_camp)
    profile = ConsentProfile.objects.create(participant=other_participant)
    contact = ConsentGuardianContact.objects.create(profile=profile, name="Katrin Beispiel", email="k@example.test")
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"

    assert (
        client.post(url, {"action": "verify", "contact_id": contact.pk, "verification_basis": "Basis"}).status_code
        == 404
    )
    assert client.post(url, {"action": "revoke", "contact_id": contact.pk}).status_code == 404


@pytest.mark.django_db
def test_repeated_case_variant_contact_does_not_duplicate_or_reset_status(client):
    from billing.models import ConsentGuardianContact, ConsentProfile

    participant = ParticipantFactory()
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Kontakt",
        email="parent@example.test",
        status="verified",
        verification_basis="Geprüft",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"
    response = client.post(
        url,
        {
            "action": "create",
            "subject": _subject_choice(client, url, participant),
            "name": "Andere Eingabe",
            "email": "PARENT@example.test",
        },
    )

    assert response.status_code == 302
    assert ConsentGuardianContact.objects.filter(profile=profile, email="parent@example.test").count() == 1
    contact.refresh_from_db()
    assert contact.status == "verified"
    assert contact.verification_basis == "Geprüft"


@pytest.mark.django_db
def test_admin_can_send_invitation_from_verified_contact_row(
    client, monkeypatch, settings, django_capture_on_commit_callbacks
):
    from datetime import date

    from django.core import mail
    from django.core.mail import get_connection
    from django.utils import timezone

    from billing.models import (
        CampConsentDefinitionVersion,
        CampFeatureOverride,
        ConsentGuardianContact,
        ConsentProfile,
        EmailConfiguration,
    )

    participant = ParticipantFactory(birth_date=date(2010, 4, 5))
    participant.camp.starts_on = date(2025, 7, 1)
    participant.camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.update_or_create(
        camp=participant.camp, feature_id="consent", defaults={"enabled": True}
    )
    profile = ConsentProfile.objects.create(participant=participant)
    now = timezone.now()
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetische Kontaktperson",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetische Testgrundlage",
        verified_by=SuperUserFactory(),
        verified_at=now,
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        key="guardian-test",
        version=1,
        kind="declaration",
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group="minors",
        declarant_role="guardian",
    )
    definition.publish()
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "lager@example.test"
    config.set_password("test-only-smtp-password")
    config.save()
    settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://trusted.example.test"
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    client.force_login(SuperUserFactory())

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            f"/camps/{participant.camp_id}/consent/guardians/",
            {
                "action": "send_invitation",
                "contact_id": str(contact.pk),
                "definition_id": str(definition.pk),
            },
        )

    assert response.status_code == 302
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_admin_can_renew_and_revoke_invitation_from_contact_row(
    client, monkeypatch, settings, django_capture_on_commit_callbacks
):
    from datetime import timedelta

    from django.core import mail
    from django.core.mail import get_connection

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import ConsentGuardianInvite, EmailConfiguration
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    now, camp, _participant, contact, definition, admin = _ready_invitation_scope()
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "lager@example.test"
    config.set_password("test-only-smtp-password")
    config.save()
    settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://trusted.example.test"
    settings.CONSENT_GUARDIAN_RESEND_COOLDOWN_SECONDS = 30
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    issued = issue_guardian_access(
        contact,
        definition,
        expires_at=now + timedelta(hours=1),
        now=now - timedelta(minutes=2),
    )
    previous = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    ConsentGuardianInvite.objects.filter(pk=previous.pk).update(created_at=now - timedelta(minutes=2))
    client.force_login(admin)
    url = f"/camps/{camp.pk}/consent/guardians/"

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            url,
            {
                "action": "renew_invitation",
                "contact_id": str(contact.pk),
                "definition_id": str(definition.pk),
            },
        )
    assert response.status_code == 302
    previous.refresh_from_db()
    assert previous.revoked_at is not None
    assert ConsentGuardianInvite.objects.filter(contact=contact, definition=definition).count() == 2
    assert len(mail.outbox) == 1

    current = ConsentGuardianInvite.objects.filter(contact=contact, definition=definition).first()
    assert current is not None and current.revoked_at is None
    response = _confirm_revocation(client, url, {"action": "revoke_invitation", "ticket_id": str(current.pk)})
    current.refresh_from_db()
    assert response.status_code == 302
    assert current.revoked_at is not None


@pytest.mark.django_db
def test_contact_page_offers_only_latest_current_guardian_definition(client):
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    _now, camp, _participant, contact, first, admin = _ready_invitation_scope()
    newer = type(first).objects.create(
        camp=camp,
        key=first.key,
        version=first.version + 1,
        kind=first.kind,
        title="Aktuelle synthetische Erklärung",
        text="Nur Testinhalt.",
        target_group=first.target_group,
        declarant_role=first.declarant_role,
    )
    newer.publish()
    client.force_login(admin)

    response = client.get(f"/camps/{camp.pk}/consent/guardians/")
    html = response.content.decode()

    assert response.status_code == 200
    assert "Aktuelle synthetische Erklärung · Version 2" in html
    assert "Synthetische Vertretungserklärung · Version 1" not in html
    assert f'name="definition_id" value="{newer.pk}"' in html
    assert f'name="definition_id" value="{first.pk}"' not in html
    assert contact.email in html


@pytest.mark.django_db
def test_contact_page_requirement_and_invite_queries_do_not_scale_per_contact(client):
    from billing.models import CampConsentDefinitionVersion, ConsentGuardianContact, ConsentProfile
    from tests.factories import CampFactory

    camp = CampFactory(starts_on=date(2026, 8, 1))
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-permission",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    for index in range(4):
        participant = ParticipantFactory(camp=camp, birth_date=date(2010, 1, index + 1))
        profile = ConsentProfile.objects.create(participant=participant)
        ConsentGuardianContact.objects.create(
            profile=profile,
            name=f"Kontakt {index}",
            email=f"guardian{index}@example.test",
            status="verified",
            verification_basis="Synthetische Grundlage",
            verified_by=SuperUserFactory(),
            verified_at=timezone.now(),
        )
    client.force_login(SuperUserFactory())

    with CaptureQueriesContext(connection) as queries:
        response = client.get(f"/camps/{camp.pk}/consent/guardians/")

    assert response.status_code == 200
    assert len(response.context["contacts"]) == 4
    assert all(contact.guardian_actions[0]["status"] == "pending" for contact in response.context["contacts"])
    sql = [query["sql"].lower() for query in queries]
    assert sum('"billing_campconsentdefinitionversion"' in query for query in sql) <= 2
    assert sum('"billing_consentsubmission"' in query for query in sql) <= 2
    assert sum('"billing_consentguardianinvite"' in query for query in sql) <= 2


@pytest.mark.django_db
def test_blank_email_collision_is_a_correctable_error_and_does_not_merge_contacts(client, logged_in_admin):
    from billing.models import ConsentGuardianContact, ConsentProfile

    child = ParticipantFactory()
    profile = ConsentProfile.objects.create(participant=child)
    existing = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Bestehender Kontakt",
        email="",
        status="verified",
        verification_basis="Beleg eingesehen",
        verified_by=logged_in_admin,
        verified_at=timezone.now(),
    )
    url = f"/camps/{child.camp_id}/consent/guardians/"
    for name in ("Neuer Kontakt", existing.name):
        response = client.post(
            url,
            {
                "action": "create",
                "subject": _subject_choice(client, url, child),
                "name": name,
                "email": "",
            },
        )
        assert response.status_code == 409
        assert response.context["form"].has_error("email")
        assert response.context["form"]["name"].value() == name
        assert "ohne E-Mail-Adresse" in response.content.decode()
        assert ConsentGuardianContact.objects.count() == 1
        existing.refresh_from_db()
        assert existing.status == "verified"
        assert existing.name == "Bestehender Kontakt"
        assert existing.verification_basis == "Beleg eingesehen"
        assert not existing.access_invites.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("basis", ["", "   ", "ü" * 2001], ids=["empty", "spaces", "too-long"])
def test_bad_review_basis_returns_to_the_right_contact_and_can_be_corrected(client, logged_in_admin, basis):
    from billing.models import ConsentGuardianContact, ConsentProfile

    child = ParticipantFactory()
    profile = ConsentProfile.objects.create(participant=child)
    other = ConsentGuardianContact.objects.create(profile=profile, name="Anderer Kontakt", email="andere@example.test")
    pending = ConsentGuardianContact.objects.create(profile=profile, name="Testkontakt", email="test@example.test")
    url = f"/camps/{child.camp_id}/consent/guardians/"
    data = {"action": "verify", "contact_id": pending.pk, "verification_basis": basis}
    response = client.post(url, data)

    assert response.status_code == 400
    body = response.content.decode()
    assert "Elternkontakte zuordnen" in body
    assert f'aria-describedby="basis-error-{pending.pk}"' in body
    assert f'id="basis-error-{pending.pk}"' in body
    assert f'id="basis-error-{other.pk}"' not in body
    expected = "2000 Zeichen" if len(basis) > 2000 else "Prüfgrundlage ist erforderlich"
    assert expected in body
    assert basis in body
    assert not ConsentGuardianContact.objects.exclude(status="pending", verification_basis="").exists()
    assert client.post(url, {**data, "verification_basis": "  Beleg geprüft  "}).status_code == 302
    pending.refresh_from_db()
    assert pending.status == "verified"
    assert pending.verified_by == logged_in_admin
    assert pending.verification_basis == "Beleg geprüft"
    assert not pending.access_invites.exists()
    other.refresh_from_db()
    assert other.status == "pending"
    assert not other.access_invites.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("ticket_only", [True, False])
def test_initial_revocation_post_shows_scope_and_has_no_effect(client, ticket_only):
    from datetime import timedelta

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import ConsentGuardianInvite
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    now, camp, child, contact, definition, admin = _ready_invitation_scope()
    issued = issue_guardian_access(contact, definition, expires_at=now + timedelta(hours=1))
    client.force_login(admin)
    url = f"/camps/{camp.pk}/consent/guardians/"
    data = (
        {"action": "revoke_invitation", "ticket_id": str(issued.ticket_id)}
        if ticket_only
        else {"action": "revoke", "contact_id": contact.pk}
    )
    preview = client.post(url, data)
    contact.refresh_from_db()
    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    assert contact.status == "verified"
    assert ticket.revoked_at is None and ticket.invalidated_at is None
    assert preview.status_code == 200
    body = preview.content.decode()
    for text in (camp.name, child.full_name, contact.name, contact.email, "Abbrechen"):
        assert text in body
    if ticket_only:
        assert definition.title in body
        assert "Zugang jetzt widerrufen" in body
        assert "Zuordnung jetzt widerrufen" not in body
    else:
        assert "Zuordnung jetzt widerrufen" in body
        assert "Zugang jetzt widerrufen" not in body
    assert client.get(url).status_code == 200
    ticket.refresh_from_db()
    contact.refresh_from_db()
    assert ticket.revoked_at is None and ticket.invalidated_at is None
    assert contact.status == "verified"


@pytest.mark.django_db
def test_contacts_unavailable_without_people_and_empty_selection_does_not_create(client, logged_in_admin):
    from billing.models import ConsentGuardianContact, ConsentProfile
    from tests.factories import CampFactory

    camp = CampFactory()
    url = f"/camps/{camp.pk}/consent/guardians/"
    response = client.get(url)
    body = response.content.decode()
    assert "noch keine Teilnehmenden oder Familienmitglieder" in body
    assert "Kontakt ungeprüft speichern" not in body
    rejected = client.post(url, {"action": "create", "subject": "Freier Name", "name": "Kontakt"})
    assert rejected.status_code == 400
    assert not ConsentProfile.objects.exists()
    assert not ConsentGuardianContact.objects.exists()


@pytest.mark.django_db
def test_subject_choices_disambiguate_names_type_and_camp_without_personal_details(client, logged_in_admin):
    from billing.models import ConsentGuardianContact, ConsentGuardianInvite
    from tests.factories import CampFactory, ParticipantFamilyMemberFactory

    name = {"first_name": "Mika", "last_name": "Beispiel"}
    participant = ParticipantFactory(pk=10_001, **name, phone="NichtSichtbar", email="private@example.test")
    camp = participant.camp
    guardian = ParticipantFactory(camp=camp, first_name="Noa")
    member = ParticipantFamilyMemberFactory(pk=participant.pk, guardian=guardian, **name)
    sibling = ParticipantFamilyMemberFactory(guardian=guardian, **name)
    other = ParticipantFamilyMemberFactory(guardian=ParticipantFactory(camp=camp, first_name="Toni"), **name)
    foreign = ParticipantFactory(camp=CampFactory(name="Anderes Lager"), **name)
    ParticipantFamilyMemberFactory(guardian=foreign, first_name="Fremde Person")
    url = f"/camps/{camp.pk}/consent/guardians/"
    response = client.get(url)
    body = response.content.decode()
    assert "Fremde Person" not in body and "NichtSichtbar" not in body and "private@example.test" not in body
    assert 'name="subject_type"' not in body and 'name="subject_id"' not in body
    choices = dict(response.context["form"].fields["subject"].choices)
    matches = {key: label for key, label in choices.items() if label.startswith("Mika Beispiel")}
    assert len(set(matches.values())) == len(matches) == 4
    participant_key, member_key, sibling_key, other_key = [
        next(key for key in matches if key.startswith(prefix))
        for prefix in (
            f"participant:{participant.pk}:",
            f"family_member:{member.pk}:",
            f"family_member:{sibling.pk}:",
            f"family_member:{other.pk}:",
        )
    ]
    assert "Teilnehmende Person" in matches[participant_key]
    assert "Familienmitglied" in matches[member_key] and guardian.full_name in matches[member_key]
    assert other.guardian.full_name in matches[other_key]
    assert guardian.full_name in matches[sibling_key]
    payload = {"action": "create", "name": "Ungeprüfter Kontakt", "email": "test@example.test"}
    response = client.post(url, {**payload, "subject": member_key})
    assert response.status_code == 302
    contact = ConsentGuardianContact.objects.get()
    assert contact.profile.family_member == member and contact.profile.participant is None
    assert contact.status == "pending" and not contact.verified_at and not contact.verified_by_id
    assert not contact.verification_basis and not ConsentGuardianInvite.objects.exists()
    assert matches[member_key] in client.get(url).content.decode()
    assert client.post(url, {**payload, "subject": participant_key}).status_code == 302
    assert ConsentGuardianContact.objects.filter(profile__participant=participant, status="pending").count() == 1
    assert ConsentGuardianContact.objects.count() == 2
    assert not ConsentGuardianInvite.objects.exists()


@pytest.mark.django_db
def test_subject_selection_rejects_unbound_ambiguous_stale_and_foreign_values(client, logged_in_admin):
    from billing.models import ConsentGuardianContact, ConsentProfile
    from tests.factories import CampFactory, ParticipantFamilyMemberFactory

    child = ParticipantFactory(pk=10_002, first_name="Mika")
    guardian = ParticipantFactory(camp=child.camp, first_name="Andere")
    ParticipantFamilyMemberFactory(pk=child.pk, guardian=guardian, first_name="Drittes")
    other = ParticipantFactory(camp=CampFactory(name="Fremdes Lager"), first_name="Extern")
    gone = ParticipantFactory(camp=child.camp, first_name="Entfernt")
    url = f"/camps/{child.camp_id}/consent/guardians/"
    valid_key = _subject_choice(client, url, child)
    foreign = _subject_choice(client, f"/camps/{other.camp_id}/consent/guardians/", other)
    removed = _subject_choice(client, url, gone)
    gone.delete()
    payload = {"action": "create", "name": "Kontakt", "email": "synthetic@example.test"}
    for value in (
        "",
        "Freie Eingabe",
        "participant:999999",
        valid_key.replace("participant:", "family_member:"),
        [valid_key, foreign],
        [foreign, valid_key],
        foreign,
        removed,
    ):
        response = client.post(url, {**payload, "subject": value})
        assert response.status_code == 400
        assert response.context["form"].has_error("subject")
        assert "Extern" not in response.content.decode()
        assert "synthetic@example.test" in response.content.decode()
        assert not ConsentProfile.objects.exists()
        assert not ConsentGuardianContact.objects.exists()
    legacy = {"subject_type": "participant", "subject_id": child.pk}
    assert client.post(url, {**payload, **legacy}).status_code == 400
    assert client.post(url, {**payload, **legacy, "subject": valid_key}).status_code == 400
    child.first_name = "Neuer Name"
    child.save(update_fields=["first_name"])
    assert client.post(url, {**payload, "subject": valid_key}).status_code == 400
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(logged_in_admin)
    assert strict.post(url, {**payload, "subject": valid_key}).status_code == 403
    assert not ConsentGuardianContact.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("ticket_only", [True, False])
def test_revocation_is_bound_to_actor_session_contact_ticket_and_current_state(client, ticket_only):
    from datetime import timedelta

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import ConsentGuardianContact, ConsentGuardianInvite
    from tests.factories import GroupFactory, UserFactory
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    now, camp, _child, contact, definition, admin = _ready_invitation_scope()
    other = ConsentGuardianContact.objects.create(
        profile=contact.profile,
        name="Andere Vertretung",
        email="other@example.test",
        status="verified",
        verified_at=now,
        verification_basis="Unabhängig geprüft",
        verified_by=admin,
    )
    first = issue_guardian_access(contact, definition, expires_at=now + timedelta(hours=1))
    second = issue_guardian_access(other, definition, expires_at=now + timedelta(hours=1))
    url = f"/camps/{camp.pk}/consent/guardians/"
    client.force_login(admin)
    action, field, target, different = (
        ("revoke_invitation", "ticket_id", first.ticket_id, second.ticket_id)
        if ticket_only
        else ("revoke", "contact_id", contact.pk, other.pk)
    )
    data = {"action": action, field: str(target)}
    token = client.post(url, data).context["revocation"]["token"]
    confirmed = {**data, "confirmation": token}
    for invalid, expected in (
        ({**confirmed, field: str(different)}, 409),
        ({**confirmed, "confirmation": token + "x"}, 409),
        ({**confirmed, "confirmation": [token, token]}, 409),
        ({**confirmed, field: [str(different), str(target)]}, 400),
        ({**confirmed, "action": ["verify", action]}, 400),
        ({**confirmed, "action": "send_invitation", "contact_id": contact.pk, "definition_id": definition.pk}, 400),
    ):
        assert client.post(url, invalid).status_code == expected
    for actor in (SuperUserFactory(), admin):
        another = Client()
        another.force_login(actor)
        assert another.post(url, confirmed).status_code == 409
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(admin)
    assert strict.post(url, confirmed).status_code == 403
    user = UserFactory()
    user.groups.add(GroupFactory(name="Admin"))
    restricted = Client()
    restricted.force_login(user)
    old_token = restricted.post(url, data).context["revocation"]["token"]
    user.groups.clear()
    assert restricted.post(url, {**data, "confirmation": old_token}).url.startswith("/login/")
    assert not ConsentGuardianContact.objects.exclude(status="verified").exists()
    assert not ConsentGuardianInvite.objects.exclude(invalidated_at=None, revoked_at=None).exists()

    contact.name = "Geänderter Name"
    contact.save(update_fields=["name"])
    stale = client.post(url, confirmed)
    assert stale.status_code == 409
    assert "Aktuellen Stand laden" in stale.content.decode()
    assert not ConsentGuardianContact.objects.exclude(status="verified").exists()
    assert not ConsentGuardianInvite.objects.exclude(invalidated_at=None, revoked_at=None).exists()

    token = client.post(url, data).context["revocation"]["token"]
    renewed = issue_guardian_access(contact, definition, expires_at=now + timedelta(hours=2))
    assert client.post(url, {**data, "confirmation": token}).status_code == 409
    assert not ConsentGuardianContact.objects.exclude(status="verified").exists()
    assert ConsentGuardianInvite.objects.get(pk=first.ticket_id).revoked_at is not None
    assert not ConsentGuardianInvite.objects.filter(invalidated_at__isnull=False).exists()
    assert ConsentGuardianInvite.objects.get(pk=renewed.ticket_id).revoked_at is None
    assert ConsentGuardianInvite.objects.get(pk=second.ticket_id).revoked_at is None


@pytest.mark.django_db
@pytest.mark.parametrize("ticket_only", [True, False])
def test_only_confirmed_scope_changes_once_even_when_consent_is_disabled(client, ticket_only):
    from datetime import timedelta

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import CampFeatureOverride, ConsentGuardianContact, ConsentGuardianInvite
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    now, camp, _child, contact, definition, admin = _ready_invitation_scope()
    other = ConsentGuardianContact.objects.create(
        profile=contact.profile,
        name="Andere Vertretung",
        email="other@example.test",
        status="verified",
        verification_basis="Unterlagen geprüft",
        verified_by=admin,
        verified_at=now,
    )
    another = type(definition).objects.create(
        camp=camp,
        key="other-guardian-rule",
        version=1,
        kind=definition.kind,
        title="Zweite Erklärung",
        text="Nur Testinhalt.",
        target_group=definition.target_group,
        declarant_role=definition.declarant_role,
    )
    another.publish()
    issued = [
        issue_guardian_access(signer, rule, expires_at=now + timedelta(hours=1))
        for signer, rule in [(contact, definition), (contact, another), (other, definition)]
    ]
    CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").update(enabled=False)
    client.force_login(admin)
    url = f"/camps/{camp.pk}/consent/guardians/"
    data = (
        {"action": "revoke_invitation", "ticket_id": str(issued[0].ticket_id)}
        if ticket_only
        else {"action": "revoke", "contact_id": contact.pk}
    )
    confirmed = {**data, "confirmation": client.post(url, data).context["revocation"]["token"]}
    assert client.post(url, confirmed).status_code == 302
    contact.refresh_from_db()
    other.refresh_from_db()
    assert contact.status == ("verified" if ticket_only else "revoked")
    assert other.status == "verified"
    tickets = [ConsentGuardianInvite.objects.get(pk=item.ticket_id) for item in issued]
    expected = [True, not ticket_only, False]
    assert [bool(ticket.invalidated_at) for ticket in tickets] == expected
    assert [bool(ticket.revoked_at) for ticket in tickets] == expected
    assert client.post(url, confirmed).status_code == 409
    assert list(ConsentGuardianInvite.objects.order_by("pk").values_list("invalidated_at", flat=True)) == [
        ticket.invalidated_at for ticket in sorted(tickets, key=lambda item: item.pk)
    ]
    assert ConsentGuardianContact.objects.get(pk=other.pk).status == "verified"


@pytest.mark.django_db
@pytest.mark.parametrize("basis", ["Test\x00beleg", ["Beleg", "Anderer Beleg"]], ids=["invalid", "two-bases"])
def test_ambiguous_review_basis_cannot_verify_contact(client, logged_in_admin, basis):
    from billing.models import ConsentGuardianContact, ConsentProfile

    child = ParticipantFactory()
    pending = ConsentGuardianContact.objects.create(
        profile=ConsentProfile.objects.create(participant=child), name="Kontakt"
    )
    url = f"/camps/{child.camp_id}/consent/guardians/"
    response = client.post(url, {"action": "verify", "contact_id": pending.pk, "verification_basis": basis})
    assert response.status_code == 400
    assert f'id="basis-error-{pending.pk}"' in response.content.decode()
    pending.refresh_from_db()
    assert pending.status == "pending" and not pending.verification_basis and not pending.verified_at


@pytest.mark.django_db
def test_assignment_confirmation_expires_and_tracks_new_guardian_submissions(client, monkeypatch):
    from time import time

    from billing.consent_guardians import REVOCATION_MAX_AGE
    from billing.models import ConsentSubmission
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    now, camp, _child, contact, definition, admin = _ready_invitation_scope()
    url = f"/camps/{camp.pk}/consent/guardians/"
    client.force_login(admin)
    action = {"action": "revoke", "contact_id": contact.pk}
    confirmed = {**action, "confirmation": client.post(url, action).context["revocation"]["token"]}
    with monkeypatch.context() as clock:
        expired = time() + REVOCATION_MAX_AGE + 1
        clock.setattr("django.core.signing.time.time", lambda: expired)
        assert client.post(url, confirmed).status_code == 409
    original = ConsentSubmission.objects.create(
        profile=contact.profile,
        definition=definition,
        guardian_contact=contact,
        status=ConsentSubmission.Status.APPROVED,
        reviewed_by=admin,
        reviewed_at=now,
    )
    assert client.post(url, confirmed).status_code == 409
    contact.refresh_from_db()
    assert contact.status == "verified"
    assert ConsentSubmission.objects.get().pk == original.pk
    assert _confirm_revocation(client, url, action).status_code == 302
    contact.refresh_from_db()
    assert contact.status == "revoked"
    assert ConsentSubmission.objects.get().pk == original.pk
