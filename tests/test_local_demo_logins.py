import pytest
from django.urls import reverse

from billing.management.commands import seed_local_test_db as demo
from tests.factories import ParticipantFamilyMemberFactory, SuperUserFactory


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("debug", "local", "host", "remote", "visible"),
    [
        (True, True, "localhost:8000", "127.0.0.1", True),
        (True, True, "127.0.0.1:8000", "127.0.0.1", True),
        (True, False, "localhost", "127.0.0.1", False),
        (False, True, "localhost", "127.0.0.1", False),
        (True, True, "demo.example.test", "127.0.0.1", False),
        (True, True, "localhost", "192.0.2.1", False),
    ],
)
def test_only_explicit_local_test_server_shows_synthetic_logins(client, settings, debug, local, host, remote, visible):
    SuperUserFactory()
    settings.DEBUG = debug
    settings.LOCAL_TEST_INSTANCE = local
    settings.ALLOWED_HOSTS = ["localhost", "127.0.0.1", "demo.example.test"]
    response = client.get(reverse("login"), HTTP_HOST=host, REMOTE_ADDR=remote)
    assert response.status_code == 200
    for value in (
        "Testzugänge",
        "local-admin",
        demo.ADMIN_PASSWORD,
        "Eva Einsatz",
        demo.EDITOR_PASSWORD,
        "local-lead",
        "local-huebers",
        "local-inactive",
        "local-visitor",
        "local-demo-logins.js",
    ):
        assert (value.encode() in response.content) is visible
    if visible:
        assert b'data-demo-login data-demo-person="Adam Admin' in response.content
        assert b'data-demo-login data-demo-person="Ivo Inaktiv' not in response.content
    assert demo.SHARED_KIOSK_PIN.encode() not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["/kiosk/", "/central/kiosk/"])
def test_local_kiosk_only_lists_the_current_demo_step(client, settings, prefix):
    from django.core.management import call_command

    settings.DEBUG = settings.LOCAL_TEST_INSTANCE = True
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.ALLOWED_HOSTS = ["localhost"]
    call_command("seed_local_test_db", "--realistic-demo", "--active-today", verbosity=0)
    client.defaults["HTTP_HOST"] = "localhost"
    access = client.get(prefix + "login/", follow=True)
    assert b"data-demo-logins" in access.content
    assert demo.SHARED_KIOSK_PIN.encode() in access.content
    assert demo.ADMIN_PASSWORD.encode() not in access.content
    assert b"Nora Nordwind" not in access.content
    login = client.post(prefix + "access/", {"pin": demo.SHARED_KIOSK_PIN}, follow=True)
    assert login.status_code == 200
    assert b"Nora Nordwind" in login.content and b"data-demo-credential>2468</code>" in login.content
    assert b"Ben Nordwind" in login.content and b"data-demo-credential>9753</code>" in login.content
    for name in (b"Mara Morgenstern", b"Nils Nebelung", b"Oona Ostwind"):
        assert name in login.content
    assert b'data-demo-login data-demo-person="Mara Morgenstern"' in login.content
    mara = demo.Participant.objects.get(camp__is_active=True, first_name="Mara")
    assert f'data-demo-person="Mara Morgenstern" data-demo-target="participant-{mara.pk}"'.encode() in login.content
    ParticipantFamilyMemberFactory(
        guardian=mara, role="companion", first_name=mara.first_name, last_name=mara.last_name
    )
    assert (
        f'data-demo-person="Mara Morgenstern" data-demo-target="participant-{mara.pk}"'.encode()
        in client.get(prefix + "login/").content
    )
    changed = demo.ParticipantPin.objects.get(participant=mara)
    companion = demo.ParticipantFamilyMemberPin.objects.get(
        family_member__guardian__camp=mara.camp, family_member__first_name="Ben"
    )
    for record in (changed, companion):
        record.set_pin("1357")
        record.failed_attempts = 2
        record.save()
    updated = client.get(prefix + "login/").content
    assert b'data-demo-person="Mara Morgenstern"' not in updated
    assert b'data-demo-person="Ben Nordwind' not in updated
    assert b"data-demo-credential>1357" not in updated
    for record in (changed, companion):
        record.refresh_from_db()
        assert record.failed_attempts == 2
    changed.set_pin("2468")
    changed.save()
    demo.LocalSeedOwnership.objects.filter(
        model_label=demo.Participant._meta.label_lower, object_id=str(mara.pk)
    ).delete()
    assert b'data-demo-person="Mara Morgenstern"' not in client.get(prefix + "login/").content
    assert b'data-demo-screen="person"' in login.content
    assert b"Mira Morgen" not in login.content
    assert demo.SHARED_KIOSK_PIN.encode() not in login.content
    settings.LOCAL_TEST_INSTANCE = False
    assert b"data-demo-logins" not in client.get(prefix + "login/").content
