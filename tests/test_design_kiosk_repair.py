import pytest
from django.urls import reverse

from billing.models import CampKioskAccess
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory
from tests.kiosk_helpers import authenticate_kiosk_session


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ["impressum", "datenschutz"])
def test_unauthenticated_legal_link_explains_required_access_and_offers_login(slug, client):
    CampFactory(is_active=True)

    response = client.get(reverse("legal-page", kwargs={"page_slug": slug}))

    assert response.status_code == 403
    assert b"Zugang erforderlich" in response.content
    assert b"Melde dich zuerst an" in response.content
    assert reverse("login").encode() in response.content
    assert "Gültiger Lagerzugang erforderlich.".encode() not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize(
    "route_name",
    [
        "kiosk-access",
        "central-kiosk-access",
    ],
)
def test_kiosk_access_explains_legal_links_before_pin_challenge(client, route_name):
    camp = CampFactory(is_active=True)
    access = CampKioskAccess.objects.create(camp=camp)
    access.set_pin("864208")
    access.save()
    response = client.get(reverse(route_name))

    assert response.status_code == 200
    assert b"Impressum und Datenschutz nach dem Lagerzugang" in response.content
    assert b'class="kiosk-header-actions"' not in response.content
    assert b"/legal/impressum/" not in response.content
    assert b"/legal/datenschutz/" not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "central-"])
def test_expense_subpage_keeps_authenticated_header_and_upload(kiosk_client, prefix):
    participant = ParticipantFactory()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    response = kiosk_client.get(reverse(f"{prefix}kiosk-shared-expense-request"))
    assert response.status_code == 200
    html = response.content.decode()
    header = html.split("</header>", 1)[0]
    assert "kiosk-live-header__identity" in header
    assert participant.full_name in header
    assert reverse(f"{prefix}kiosk-home") in header
    assert 'type="submit" form="kiosk-logout-form"' in header
    assert f'action="{reverse(f"{prefix}kiosk-logout")}"' in html
    assert "data-pwa-install" not in header
    assert html.count("data-pwa-install hidden") == (0 if prefix else 1)
    assert 'enctype="multipart/form-data"' in html
    for name in response.context["form"].fields:
        assert html.count(f'name="{name}"') == 1


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "central-"])
def test_child_link_survives_matching_participant_and_family_ids(kiosk_client, prefix):
    guardian = ParticipantFactory(is_youth_group=True)
    child = ParticipantFamilyMemberFactory(pk=guardian.pk, guardian=guardian)
    session = kiosk_client.session
    authenticate_kiosk_session(session, guardian)
    session.save()
    own_url = reverse(f"{prefix}kiosk-profile", args=[guardian.pk])
    child_url = reverse(f"{prefix}kiosk-family-member-profile", args=[child.pk])

    own = kiosk_client.get(own_url)
    assert own.status_code == 200
    assert f'href="{child_url}"' in own.content.decode()
    assert b"Aktives Profil" not in own.content

    family = kiosk_client.get(child_url)
    assert family.status_code == 200
    assert f'aria-current="page">{child.full_name} ' in family.content.decode()
    assert b"Aktives Profil" in family.content
    assert f'href="{child_url}"' not in family.content.decode()
