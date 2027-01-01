"""Camp-bound DATEV revisions, explicit operator review and legacy export equivalence."""

import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.urls import reverse

from billing.models import DatevProfileRevision
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import CampFactory, GroupFactory, ParticipantFactory, PaymentFactory, SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db
PERIOD = {"start": "2025-01-01", "end": "2025-12-31", "format": "datev"}


def sample(account="1234"):
    return {
        "header": {
            "consultant_number": "12345",
            "client_number": "007",
            "fiscal_year_start": "2025-01-01",
            "account_length": 4,
            "batch_name": "Testlager",
            "currency": "EUR",
            "chart_of_accounts": "42",
        },
        "rules": [
            {
                "kind": "payment",
                "category": "Bar",
                "account": account,
                "counter_account": "5678",
                "side": "S",
                "kost1_sphere": "1",
            }
        ],
    }


@pytest.fixture
def camp():
    return CampFactory()


@pytest.fixture
def url(camp):
    return reverse("camp-datev-profile", args=[camp.pk])


@pytest.fixture
def export(camp):
    return reverse("camp-finance-export", args=[camp.pk])


@pytest.fixture
def operator(client):
    password = secrets.token_urlsafe(20)
    user = SuperUserFactory(password=password)
    client.force_login(user)
    return user, password


def proposal(client, url, action="import", **data):
    baseline = client.get(url).context["baseline"]
    return client.post(url, {"action": action, "baseline": baseline, **data})


def confirm(preview, password):
    assert preview.status_code == 200
    assert "Vorschau" in preview.content.decode()
    return {"action": "confirm", "ticket": preview.context["ticket"], "current_password": password, "confirm": "on"}


def edit_data(account="1234"):
    profile = sample(account)
    return {
        **profile["header"],
        "rules-TOTAL_FORMS": "1",
        "rules-0-scope": "all",
        **{"rules-0-" + k: v for k, v in profile["rules"][0].items()},
    }


def test_explicit_import_export_parity_and_fallback(client, operator, camp, url, export, settings):
    user, password = operator
    other = CampFactory(name="Getrennt")
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample(), str(other.pk): sample("99886")})
    PaymentFactory(participant=ParticipantFactory(camp=camp), method="Bar")
    page = client.get(export)
    assert url in page.content.decode()
    old_stamp = page.context["datev_stamp"]
    with patch("billing.datev_validation.timezone.localtime", return_value=datetime(2025, 6, 1, tzinfo=UTC)):
        original = client.post(export, PERIOD)
        assert original.status_code == 200 and b"1234;5678" in original.content
        preview = proposal(client, url)
        assert "99886" not in preview.content.decode()
        assert not DatevProfileRevision.objects.exists()
        post = confirm(preview, password)
        assert client.post(url, post).url == url
        saved = DatevProfileRevision.objects.get()
        assert (saved.camp_id, saved.actor_id, saved.revision, saved.profile, saved.action) == (
            camp.pk,
            user.pk,
            1,
            sample(),
            "import",
        )
        assert client.post(url, post).status_code == 409
        assert client.post(export, {**PERIOD, "datev_stamp": old_stamp}).status_code == 409
        settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample("4321")})
        assert client.post(export, PERIOD).status_code == 409
        assert client.post(export, {**PERIOD, "datev_stamp": [old_stamp, old_stamp]}).status_code == 409
        assert download(client, export).content == original.content
        fallback = confirm(proposal(client, url, "fallback"), password)
        assert client.post(url, fallback).url == url
        assert b"4321;5678" in download(client, export).content
    assert list(camp.datev_profile_revisions.values_list("revision", "action")) == [(2, "fallback"), (1, "import")]
    assert not other.datev_profile_revisions.exists()
    assert client.get(url).context["history"].object_list[0].profile == {}


def download(client, export):
    stamp = client.get(export).context["datev_stamp"]
    return client.post(export, {**PERIOD, "datev_stamp": stamp})


@pytest.mark.parametrize("role", [None, ADMIN_GROUP, EDITOR_GROUP, "inactive"])
def test_only_active_superusers_can_read_or_write_profiles(client, role, camp, url, export, settings):
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample()})
    if role == "inactive":
        client.force_login(SuperUserFactory(is_active=False))
    elif role:
        user = UserFactory()
        user.groups.add(GroupFactory(name=role))
        client.force_login(user)
    for response in [client.get(url), client.post(url, {"action": "import"}), client.post(url, {"action": "confirm"})]:
        assert response.status_code == 302
        assert response.url == reverse("login") + "?next=" + url
    assert url not in client.get(export).content.decode()
    if role == ADMIN_GROUP:
        assert client.post(export, PERIOD).status_code == 200
    if role == EDITOR_GROUP:
        assert client.post(export, PERIOD).status_code == 403
    assert not DatevProfileRevision.objects.exists()


def test_signed_review_bound_to_user_session_camp_and_revision(client, operator, camp, url, settings, caplog):
    user, password = operator
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample()})
    other_url = reverse("camp-datev-profile", args=[CampFactory(name="Nebenlager").pk])
    baseline = client.get(url).context["baseline"]
    assert client.post(other_url, {"action": "edit", "baseline": baseline, **edit_data()}).status_code == 409
    page = proposal(client, url, "edit", **edit_data("2222"))
    assert "no-store" in page["Cache-Control"]
    post = confirm(page, password)
    assert client.post(other_url, post).status_code == 409
    for account in (user, SuperUserFactory()):
        another = Client()
        another.force_login(account)
        assert another.post(url, post).status_code == 409
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(user)
    assert csrf.post(url, post).status_code == 403
    for extra in (
        {"confirm": ""},
        {"confirm": "true"},
        {"current_password": ""},
        {"current_password": "wrong"},
        {"action": ["confirm", "confirm"]},
        {"ticket": [post["ticket"]] * 2},
        {"camp_id": camp.pk},
        {"profile": "{}"},
    ):
        response = client.post(url, {**post, **extra})
        assert response.status_code == 400
        assert password not in response.content.decode() + caplog.text
    assert client.post(url, dict(post, ticket=post["ticket"] + "x")).status_code == 409
    with patch("django.core.signing.time.time", return_value=4102444800):
        assert client.post(url, post).status_code == 409
    assert not DatevProfileRevision.objects.exists()
    assert client.post(url, post).status_code == 302
    assert client.post(url, {"action": "edit", "baseline": baseline, **edit_data()}).status_code == 409
    assert DatevProfileRevision.objects.get().profile == sample("2222")


def test_recheck_privileges_in_transaction(client, operator, camp, url):
    from django.core.exceptions import PermissionDenied

    from billing.datev_profiles import activate_profile

    actor, password = operator
    post = confirm(proposal(client, url, "edit", **edit_data()), password)
    User.objects.filter(pk=actor.pk).update(is_superuser=False)
    with pytest.raises(PermissionDenied):
        activate_profile(
            camp_id=camp.pk,
            actor_id=actor.pk,
            session=client.session.session_key,
            ticket=post["ticket"],
            password=password,
        )
    assert not DatevProfileRevision.objects.exists()


def test_environment_change_or_missing_fallback_never_replaces_saved_mapping(client, operator, camp, url, settings):
    _, password = operator
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample()})
    post = confirm(proposal(client, url), password)
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample("4321")})
    assert client.post(url, post).status_code == 409
    assert client.post(url, confirm(proposal(client, url), password)).status_code == 302
    post = confirm(proposal(client, url, "fallback"), password)
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample("2222")})
    assert client.post(url, post).status_code == 409
    for invalid in ["", "{", '{"1":{},"1":{}}', json.dumps({str(camp.pk): {"private": "should-not-leak"}})]:
        settings.DATEV_EXPORT_CONFIG = invalid
        assert client.post(url, post).status_code == 409
        for action in ("fallback", "import"):
            response = proposal(client, url, action)
            assert response.status_code == 400
            assert "should-not-leak" not in response.content.decode()
    assert DatevProfileRevision.objects.get().profile == sample("4321")


def test_new_profile_preview_add_remove_and_revise(client, operator, camp, url, export, settings):
    _, password = operator
    settings.DATEV_EXPORT_CONFIG = ""
    assert client.post(export, PERIOD).status_code == 400
    assert client.post(export, dict(PERIOD, format="xlsx")).status_code == 200
    assert proposal(client, url, "fallback").status_code == 400
    data = edit_data()
    for extra in [
        {"rules-0-scope": ""},
        {"rules-0-scope": "exact"},
        {"rules-0-cost_center_selector": "B"},
        {"rules-0-kost1_sphere": "7"},
        {"rules-0-side": "X"},
        {"rules-0-remove": "yes"},
        {"rules-0-remove": "no"},
        {"rules-TOTAL_FORMS": "9999"},
        {"rules-1-kind": "payment"},
        {"rules-0-account": ["1000", "1234"]},
        {"rules-0-account": "5678"},
        {"account_length": "3"},
        {"rules-0-tax_key": "12"},
        {"currency": "USD"},
    ]:
        response = proposal(client, url, "edit", **{**data, **extra})
        assert response.status_code == 400
        assert "ticket" not in response.context
    assert not DatevProfileRevision.objects.exists()
    added = proposal(client, url, "add", **data)
    assert len(added.context["editor"].rules) == 2
    assert added.context["editor"].rules[0]["account"].value() == "1234"
    data["rules-TOTAL_FORMS"] = "2"
    data.update(
        {k.replace("rules-0-", "rules-1-"): v for k, v in edit_data("2222").items() if k.startswith("rules-0-")}
    )
    assert proposal(client, url, "edit", **data).status_code == 400
    data.update(
        {
            "rules-0-scope": "empty",
            "rules-1-scope": "exact",
            "rules-1-cost_center_selector": "K1",
            "rules-1-tax_key": "0003",
        }
    )
    preview = proposal(client, url, "edit", **data)
    assert "nur ohne Kostenstelle" in preview.content.decode()
    assert "Kennung „K1“" in preview.content.decode()
    post = confirm(preview, password)
    revised = client.post(url, {"action": "revise", "ticket": post["ticket"]})
    assert revised.context["editor"].rules[0]["scope"].value() == "empty"
    assert revised.context["editor"].rules[1]["scope"].value() == "exact"
    assert not DatevProfileRevision.objects.exists()
    assert client.post(url, post).status_code == 302
    data["rules-0-remove"] = "yes"
    assert client.post(url, confirm(proposal(client, url, "edit", **data), password)).status_code == 302
    latest, previous = camp.datev_profile_revisions.all()
    assert previous.profile["rules"][0]["cost_center_selector"] == ""
    assert latest.profile["rules"] == [previous.profile["rules"][1]]
    assert latest.profile["rules"][0]["tax_key"] == "0003"
    PaymentFactory(participant=ParticipantFactory(camp=camp), method="Bar")
    failure = download(client, export)
    assert failure.status_code == 400 and "keine DATEV-Kontierung" in failure.content.decode()
    assert "Content-Disposition" not in failure


def test_invalid_local_profile_does_not_silently_fall_back(client, operator, camp, url, export, settings):
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): sample()})
    DatevProfileRevision.objects.create(
        camp=camp, revision=1, actor_id=operator[0].pk, action="edit", profile={"rules": []}
    )
    assert client.get(url).status_code == 200
    result = download(client, export)
    assert result.status_code == 400
    assert "Content-Disposition" not in result


@pytest.mark.django_db(transaction=True)
def test_concurrent_first_activations_only_one_winner(camp, url):
    contenders = []
    for account in ("1001", "1002"):
        browser = Client()
        password = secrets.token_urlsafe(18)
        user = SuperUserFactory(password=password)
        browser.force_login(user)
        contenders.append(
            (browser, confirm(proposal(browser, url, "edit", **edit_data(account)), password), user.pk, account)
        )
    barrier = Barrier(2, timeout=10)

    def write(contender):
        browser, post, user_id, account = contender
        close_old_connections()
        try:
            barrier.wait()
            return browser.post(url, post).status_code, user_id, account
        finally:
            connections.close_all()

    if connection.vendor == "postgresql":
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(write, contenders))
    else:
        # SQLite has no row locks. Submit both competing previews in sequence.
        results = [(browser.post(url, post).status_code, pk, account) for browser, post, pk, account in contenders]
    assert [status for status, _, _ in results] == [302, 409]
    saved = DatevProfileRevision.objects.get()
    assert (saved.revision, saved.actor_id, saved.profile) == (1, results[0][1], sample(results[0][2]))


def test_large_import_preserves_every_rule_and_history_is_camp_scoped(client, operator, camp, url, settings):
    from billing.datev_forms import MAX_RULES

    actor, password = operator
    other = CampFactory(name="Getrennt")
    DatevProfileRevision.objects.create(
        camp=other, actor_id=actor.pk, revision=1, action="edit", profile=sample("8855")
    )
    for revision in range(1, 6):
        DatevProfileRevision.objects.create(
            camp=camp, actor_id=actor.pk, revision=revision, action="edit", profile=sample()
        )
    profile = sample()
    rule = profile["rules"][0]
    profile["rules"] = [dict(rule, category=f"Auswahl {i}") for i in range(MAX_RULES)]
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): profile})
    assert client.post(url, confirm(proposal(client, url), password)).status_code == 302
    editor = client.get(url).context["editor"]
    assert len(editor.rules) == MAX_RULES and not editor.can_add
    profile["rules"].append(dict(rule, category=" Bar "))
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): profile})
    preview = proposal(client, url)
    assert "„ Bar “" in preview.content.decode()
    assert client.post(url, confirm(preview, password)).status_code == 302
    page = client.get(url)
    assert page.context["too_large"] == MAX_RULES
    assert "editor" not in page.context
    assert [r.revision for r in page.context["history"]] == [7, 6, 5, 4, 3]
    older = client.get(url, {"page": 2})
    assert [(r.revision, r.camp_id) for r in older.context["history"]] == [(2, camp.pk), (1, camp.pk)]
    assert proposal(client, url, "edit", **edit_data()).status_code == 400
    assert camp.datev_profile_revisions.first().profile == profile


def test_admin_download_uses_camp_revision_and_ignores_posted_accounts(client, operator, camp, url, export):
    assert client.post(url, confirm(proposal(client, url, "edit", **edit_data()), operator[1])).status_code == 302
    PaymentFactory(participant=ParticipantFactory(camp=camp), method="Bar")
    admin = UserFactory()
    admin.groups.add(GroupFactory(name=ADMIN_GROUP))
    client.force_login(admin)
    page = client.get(export)
    assert url not in page.content.decode()
    assert "Lagerprofil · Revision 1" in page.content.decode()
    other_export = reverse("camp-finance-export", args=[CampFactory(name="Zweites Lager").pk])
    assert client.post(other_export, {**PERIOD, "datev_stamp": page.context["datev_stamp"]}).status_code == 409
    file = client.post(export, {**PERIOD, "datev_stamp": page.context["datev_stamp"], "account": "9988"})
    assert file.status_code == 200 and b"1234;5678" in file.content
    assert client.get(url).status_code == 302
