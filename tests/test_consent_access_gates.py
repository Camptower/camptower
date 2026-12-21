"""Server side access restrictions for participants with pending consent."""

import pytest
from django.urls import reverse
from django.utils import timezone

from billing import consent_access_gate
from billing.kiosk_access import KIOSK_MODE_SESSION_KEY
from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentProfile,
    ConsentSubmission,
)
from tests.factories import ParticipantFactory as MakeParticipant
from tests.factories import SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session
from tests.test_consent_rules_pdf import pdf

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_participant_with_missing_current_consent_cannot_open_booking_home(kiosk_client, prefix):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="rules",
        version=1,
        title="Regeln",
        text="Beispiel",
        required=True,
    ).publish()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "central" if prefix == "central-kiosk" else "private"
    session.save()

    response = kiosk_client.get(reverse(f"{prefix}-home"))

    assert response.status_code == 302
    assert response["Location"] == reverse(f"{prefix}-consent")


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
@pytest.mark.parametrize("required", [None, False, True], ids=["empty", "optional", "required"])
def test_consent_return_link_uses_safe_same_mode_destination(kiosk_client, prefix, required):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    if required is not None:
        CampConsentDefinitionVersion.objects.create(
            camp=participant.camp,
            kind=CampConsentDefinitionVersion.Kind.DECLARATION,
            key="rules",
            version=1,
            title="Regeln",
            text="Beispiel",
            required=required,
        ).publish()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "central" if prefix == "central-kiosk" else "private"
    session.save()

    consent = reverse(f"{prefix}-consent")
    destination = reverse(f"{prefix}-{'logout' if required else 'home'}")
    response = kiosk_client.get(consent)
    assert response.status_code == 200
    content = response.content.decode()
    if required:
        assert 'class="kiosk-consent-back button-link" type="submit" form="kiosk-logout-form"' in content
        assert f'action="{destination}"' in content
    else:
        assert f'class="kiosk-consent-back" href="{destination}"' in content
    assert content.count("Abmelden und zur Anmeldung" if required else "Zurück zum Kiosk") == 1
    assert "kiosk-consent-nav-link" not in content
    assert 'class="topbar kiosk-topbar kiosk-live-header ' in content
    header_nav = content.split('<nav class="kiosk-nav"', 1)[1].split("</nav>", 1)[0]
    assert ('type="submit" form="kiosk-logout-form"' in header_nav) is (not required)
    assert f'action="{reverse(f"{prefix}-logout")}"' in content
    assert f'href="{reverse(f"{prefix}-logout")}"' not in content
    if prefix == "kiosk" and required:
        assert 'class="kiosk-mobile-bottom-nav"' not in content
    follows_action = (
        kiosk_client.post(destination, follow=True) if required else kiosk_client.get(destination, follow=True)
    )
    assert follows_action.status_code == 200
    assert all(url != consent for url, _ in follows_action.redirect_chain)
    if required:
        assert follows_action.redirect_chain == [(reverse(f"{prefix}-login"), 302)]
        assert kiosk_client.get(consent)["Location"] == reverse(f"{prefix}-login")
    else:
        assert follows_action.redirect_chain == []
    assert ConsentSubmission.objects.count() == 0


@pytest.mark.parametrize("status", ["submitted", "rejected"])
def test_unapproved_or_returned_submission_still_blocks_booking_write(kiosk_client, status):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    version = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="rules",
        version=1,
        title="Regeln",
        text="Beispiel",
        required=True,
    )
    version.publish()
    submission_fields = {"status": status}
    if status == "rejected":
        submission_fields.update(reviewed_at=timezone.now(), rejection_reason="Bitte korrigieren")
    ConsentSubmission.objects.create(
        profile=ConsentProfile.objects.create(participant=participant), definition=version, **submission_fields
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "private"
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick"})

    assert response.status_code == 403


def test_missing_age_for_minor_requirement_blocks_and_consent_and_profile_remain_reachable(kiosk_client):
    participant = MakeParticipant()
    participant.camp.starts_on = timezone.localdate() + timezone.timedelta(days=30)
    participant.camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="guardian-rules",
        version=1,
        title="Erklärung",
        text="Beispiel",
        required=True,
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
    ).publish()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "private"
    session.save()

    assert kiosk_client.get(reverse("kiosk-home")).status_code == 302
    assert kiosk_client.get(reverse("kiosk-consent")).status_code == 200
    assert kiosk_client.get(reverse("kiosk-profile", args=[participant.pk])).status_code == 200
    # PIN management is explicitly permitted even when other kiosk writes are gated.
    assert kiosk_client.post(reverse("kiosk-home"), {"action": "pin_change"}).status_code != 403


def test_approved_current_submission_allows_kiosk_home(kiosk_client):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    version = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="rules",
        version=1,
        title="Regeln",
        text="Beispiel",
        required=True,
    )
    version.publish()
    ConsentSubmission.objects.create(
        profile=ConsentProfile.objects.create(participant=participant),
        definition=version,
        status="approved",
        reviewed_at=timezone.now(),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "private"
    session.save()

    assert kiosk_client.get(reverse("kiosk-home")).status_code == 200


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_required_camp_rule_gates_through_signing_review_and_new_version(kiosk_client, client, prefix):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    rule = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        key="camp-rules",
        version=1,
        title="Verbindliche Lagerregel",
        text="Synthetischer Regeltext.",
        pdf_data=pdf(),
        required=True,
    )
    rule.publish()
    mode = "central" if prefix == "central-kiosk" else "private"
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = mode
    session.save()
    home_url = reverse(f"{prefix}-home")
    consent_url = reverse(f"{prefix}-consent")

    assert kiosk_client.get(home_url).status_code == 302
    assert kiosk_client.get(home_url)["Location"] == consent_url

    blocked_page = kiosk_client.get(consent_url)
    assert blocked_page.status_code == 200
    assert "kiosk-consent-nav-link" not in blocked_page.content.decode()
    assert "Verbindliche Lagerregel" in blocked_page.content.decode()
    download = kiosk_client.get(reverse(f"{prefix}-consent-pdf", args=[rule.pk]))
    assert download.status_code == 200
    assert download.content == bytes(rule.pdf_data)
    profile = kiosk_client.get(reverse(f"{prefix}-profile", args=[participant.pk]))
    assert profile.status_code == 200
    profile_html = profile.content.decode()
    assert profile_html.split("</header>", 1)[0].count(f'href="{consent_url}"') == 1
    assert f'href="{consent_url}">Abbrechen</a>' in profile_html
    assert profile_html.count("kiosk-consent-nav-link") == 1
    assert 'aria-label="Mobile Navigation"' not in profile_html
    assert 'aria-label="Zurück zum Kiosk"' not in profile.content.decode()
    profile_header_nav = profile.content.decode().split('<nav class="kiosk-nav"', 1)[1].split("</nav>", 1)[0]
    assert 'type="submit" form="kiosk-logout-form"' in profile_header_nav
    assert f'action="{reverse(f"{prefix}-logout")}"' in profile_html

    kiosk_response = kiosk_client.post(
        consent_url,
        {"version": str(rule.pk), "previous": "0", "accept": "yes"},
    )
    assert kiosk_response.status_code == 302
    submission = ConsentSubmission.objects.get(profile__participant=participant, definition=rule)
    assert submission.status == ConsentSubmission.Status.SUBMITTED
    assert kiosk_client.get(home_url).status_code == 302
    assert kiosk_client.post(home_url, {"action": "quick"}).status_code == 403

    client.force_login(SuperUserFactory())
    approval = client.post(
        reverse("consent-review", args=[participant.camp_id, submission.pk]), {"decision": "approved"}
    )
    assert approval.status_code == 302
    assert kiosk_client.get(home_url).status_code == 200

    newer_rule = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        key="camp-rules",
        version=2,
        title="Verbindliche Lagerregel aktualisiert",
        text="Neuer synthetischer Regeltext.",
    )
    newer_rule.publish()
    assert kiosk_client.get(home_url).status_code == 302
    overview = client.get(reverse("consent-overview", args=[participant.camp_id]))
    assert overview.status_code == 200
    assert "Verbindliche Lagerregel aktualisiert" in overview.content.decode()


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_consent_settings_has_one_contextual_return_and_keeps_logout(kiosk_client, prefix):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "central" if prefix == "central-kiosk" else "private"
    session.save()

    response = kiosk_client.get(reverse(f"{prefix}-consent-settings"))

    assert response.status_code == 200
    content = response.content.decode()
    consent_url = reverse(f"{prefix}-consent")
    assert content.count(f'href="{consent_url}"') == 1
    assert "kiosk-consent-nav-link" not in content
    assert 'class="topbar kiosk-topbar kiosk-live-header ' in content
    header_nav = content.split('<nav class="kiosk-nav"', 1)[1].split("</nav>", 1)[0]
    assert 'type="submit" form="kiosk-logout-form"' in header_nav
    assert f'action="{reverse(f"{prefix}-logout")}"' in content


def test_disabled_consent_feature_does_not_change_existing_kiosk_access(kiosk_client):
    participant = MakeParticipant()
    CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="rules",
        version=1,
        title="Regeln",
        text="Beispiel",
        required=True,
    ).publish()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = "private"
    session.save()

    assert kiosk_client.get(reverse("kiosk-home")).status_code == 200


@pytest.mark.parametrize(
    ("route_name", "mode"),
    [("kiosk-shifts", "private"), ("central-kiosk-shared-expense-request", "central")],
)
def test_separate_write_handlers_recheck_consent_after_camp_lock(kiosk_client, monkeypatch, route_name, mode):
    participant = MakeParticipant()
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    calls = 0

    def changes_after_request_precheck(_subject):
        nonlocal calls
        calls += 1
        return calls > 1

    monkeypatch.setattr(consent_access_gate, "participant_consent_is_pending", changes_after_request_precheck)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = mode
    session.save()

    response = kiosk_client.post(reverse(route_name), {})

    assert response.status_code == 403
    assert calls == 2


def test_admin_activation_and_publication_warn_and_link_to_affected_person_overview(client):
    participant = MakeParticipant()
    admin = SuperUserFactory()
    client.force_login(admin)
    edit_page = client.get(reverse("camp-features", args=[participant.camp_id]))
    assert edit_page.status_code == 200
    before, dialog = edit_page.content.decode().split('<dialog id="camp-switch-confirm-dialog"', 1)
    assert "Auswirkungen der Aktivierung" not in before
    assert "Auswirkungen der Aktivierung" in dialog
    assert reverse("consent-overview", args=[participant.camp_id]) in dialog

    published = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="rules",
        version=1,
        title="Regeln",
        text="Beispiel",
        required=True,
    )
    published.publish()
    CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        key="rules",
        version=2,
        title="Regeln neu",
        text="Neues Beispiel",
        required=True,
    )
    CampFeatureOverride.objects.create(camp=participant.camp, feature_id="consent", enabled=True)
    publication_page = client.get(reverse("consent-rules-manage", args=[participant.camp_id]))
    assert publication_page.status_code == 200
    assert "Eine Zugangssperre kann nur Personen betreffen, für die diese Fassung verpflichtend ist." in (
        publication_page.content.decode()
    )
    assert "Auswirkung dieses Entwurfs prüfen" in publication_page.content.decode()
    assert "sie simuliert die Auswirkung dieses Entwurfs nicht" in publication_page.content.decode()
    assert reverse("consent-overview", args=[participant.camp_id]) in publication_page.content.decode()
