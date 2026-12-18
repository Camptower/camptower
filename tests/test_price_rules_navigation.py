import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from billing.models import PriceRule
from billing.permissions import EDITOR_GROUP
from tests.factories import CampFactory, SuperUserFactory, UserFactory


@pytest.mark.django_db
def test_price_rules_move_to_shared_finance_route_with_read_only_editor_access(client):
    camp = CampFactory()
    rule = PriceRule.objects.create(camp=camp, name="Apfelsaft", kind=PriceRule.Kind.DRINK, unit_price="1.50")
    prices_url = reverse("price-rules-manage", args=[camp.pk])
    overview_url = reverse("camp-detail", args=[camp.pk])
    anonymous = client.get(prices_url)
    assert anonymous.status_code == 302
    assert anonymous.url.startswith(reverse("login") + "?")
    client.force_login(UserFactory())
    assert client.get(prices_url).status_code == 302

    editor = UserFactory()
    editor.groups.add(Group.objects.create(name=EDITOR_GROUP))
    client.force_login(editor)

    overview = client.get(overview_url).content.decode()
    assert 'aria-label="Preisregeln"' not in overview
    assert overview.count(f'href="{prices_url}"') == 1
    assert ">Preisregeln ansehen</a>" in overview
    read_response = client.get(prices_url)
    assert read_response.status_code == 200
    read_html = read_response.content.decode()
    assert list(read_response.context["price_rules"]) == [rule]
    assert "Apfelsaft" in read_html
    assert "Einzelpreis anlegen" not in read_html
    assert 'id="price-rule-dialog"' not in read_html
    assert 'method="post"' not in read_html.split('class="price-rules-layout"', 1)[1]
    assert client.head(prices_url).status_code == 200
    before = list(camp.price_rules.values())
    for action in ("camp_flat", "meal_standard"):
        assert client.post(prices_url, {"action": action}).status_code == 403
    for method in (client.put, client.patch, client.delete):
        assert method(prices_url).status_code == 403
    for name, pk in (
        ("price-rule-create", camp.pk),
        ("price-rule-edit", rule.pk),
        ("price-rule-delete", rule.pk),
    ):
        response = client.post(reverse(name, args=[pk]), {"name": "Verändert", "unit_price": "2.00"})
        assert response.status_code == 302
        assert response.url.startswith(reverse("login") + "?")
    assert list(camp.price_rules.values()) == before

    client.force_login(SuperUserFactory())
    admin_overview = client.get(overview_url).content.decode()
    assert admin_overview.count(f'href="{prices_url}"') == 1
    assert ">Preise verwalten</a>" in admin_overview
    assert "Einzelpreis anlegen" in client.get(prices_url).content.decode()
