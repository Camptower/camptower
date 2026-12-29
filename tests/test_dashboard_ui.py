"""Contract of the phase dashboards at the real camp entry."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from billing.models import CampFeatureOverride, Shift, ShiftAssignment
from billing.services import create_settlement_run
from tests.factories import CampFactory, ChargeFactory, ParticipantFactory, PaymentFactory, SuperUserActorFactory

pytestmark = pytest.mark.django_db


def overview(client, camp):
    response = client.get(reverse("camp-detail", args=[camp.pk]))
    assert response.status_code == 200
    return response.content.decode().split('data-dashboard="', 1)[1]


@pytest.mark.parametrize(
    ("offset", "phase", "heading", "cards"),
    [
        (12, "pre", "Noch 12 Tage", ["registrations", "meals", "finance"]),
        (-3, "live", "Tag 4 von 10", ["sales", "shifts", "meals", "finance"]),
        (-12, "post", "Lager beendet", ["finance", "runs", "sales", "expenses"]),
    ],
)
def test_phase_drives_charts_and_detail_navigation(client, offset, phase, heading, cards):
    client.force_login(SuperUserActorFactory())
    start = timezone.localdate() + timedelta(days=offset)
    camp = CampFactory(starts_on=start, ends_on=start + timedelta(days=9))
    html = overview(client, camp)
    assert html.startswith(phase + '"')
    assert heading in html
    assert 'data-kpi="people"' in html
    assert '?bereich=teilnehmende"' in html
    assert "Handlungsbedarf" not in html
    assert "<table" not in html
    for card in cards:
        assert f'data-chart="{card}"' in html
    assert 'data-chart="consent"' not in html
    if phase == "post":
        assert "Noch kein Abrechnungslauf" in html
        assert 'data-chart="meals"' not in html


def test_open_accounts_are_not_offset_by_someone_elses_credit(client):
    user = SuperUserActorFactory()
    client.force_login(user)
    today = timezone.localdate()
    camp = CampFactory(starts_on=today - timedelta(days=6), ends_on=today - timedelta(days=1))
    first = ParticipantFactory(camp=camp)
    second = ParticipantFactory(camp=camp)
    ChargeFactory(participant=first, unit_price=Decimal("65.00"))
    PaymentFactory(participant=first, amount=Decimal("15.00"))
    PaymentFactory(participant=second, amount=Decimal("19.75"))
    create_settlement_run(camp, user)
    second_run = create_settlement_run(camp, user)
    response = client.get(reverse("camp-detail", args=[camp.pk]))
    assert response.context["finances"]["open"] == Decimal("50.00")
    assert response.context["finances"]["credit"] == Decimal("19.75")
    assert response.context["finances"]["covered"] == Decimal("15.00")
    assert response.context["finances"]["open_count"] == 1
    assert response.context["latest_run"] == second_run
    assert "Version 2" in response.content.decode()
    assert "50\u00a0€" in response.content.decode() and "19,75\u00a0€" in response.content.decode()


def test_no_false_all_clear_and_no_disabled_cards(client):
    client.force_login(SuperUserActorFactory())
    day = timezone.localdate()
    camp = CampFactory(starts_on=day, ends_on=day + timedelta(days=2))
    empty = overview(client, camp)
    assert "Voll besetzt" not in empty and "Keine Dienste" in empty
    assert "Keine Buchungen" in empty
    shift = Shift.objects.create(camp=camp, date=day + timedelta(days=1), required_slots=1, name="Küche")
    ShiftAssignment.objects.create(shift=shift, participant=ParticipantFactory(camp=camp))
    assert "Voll besetzt" in overview(client, camp)
    for feature in ["shifts", "drinks", "meals", "expenses", "self_registration"]:
        CampFeatureOverride.objects.create(camp=camp, feature_id=feature, enabled=False)
    hidden = overview(client, camp)
    for card in ["shifts", "sales", "meals", "expenses", "requests"]:
        assert f'data-chart="{card}"' not in hidden and f'data-kpi="{card}"' not in hidden
    assert 'data-chart="finance"' in hidden


def test_meal_quantity_matches_the_order_overview_for_active_bookings(client):
    from billing.models import MealSignup
    from billing.services import calculate_meal_overview

    client.force_login(SuperUserActorFactory())
    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    camp = CampFactory(starts_on=today, ends_on=tomorrow)
    for status, booking in [("active", "active"), ("cancelled", "active"), ("registered", "retracted")]:
        MealSignup.objects.create(
            participant=ParticipantFactory(camp=camp, status=status),
            meal_date=tomorrow,
            meal="breakfast",
            variant="normal",
            status=booking,
        )
    expected = calculate_meal_overview(camp)[-1].breakfast.active_total
    assert expected == 2
    response = client.get(reverse("camp-detail", args=[camp.pk]))
    assert response.context["dashboard"]["meals"]["series"][0]["breakfast_count"] == expected


def test_manual_drinks_do_not_count_as_kiosk_sales(client):
    from billing.models import Charge

    client.force_login(SuperUserActorFactory())
    today = timezone.localdate()
    camp = CampFactory(starts_on=today, ends_on=today + timedelta(days=3))
    ChargeFactory(participant=ParticipantFactory(camp=camp), kind=Charge.Kind.DRINK, occurred_on=today)

    html = overview(client, camp)
    assert "Keine Buchungen am Kiosk in diesem Zeitraum." in html
    assert 'class="revenue-plot"' not in html


def test_seven_day_chart_excludes_other_camps_reversals_and_manual_entries(client):
    from billing.models import Charge

    client.force_login(SuperUserActorFactory())
    end = timezone.localdate() - timedelta(days=5)
    camp = CampFactory(starts_on=end - timedelta(days=12), ends_on=end)
    who = ParticipantFactory(camp=camp)
    other = ParticipantFactory(camp=CampFactory(name="Nebenlager", is_active=False))
    for day, person, actor, deleted, kind in [
        (0, who, who, None, Charge.Kind.DRINK),
        (6, who, who, None, Charge.Kind.FOOD),
        (7, who, who, None, Charge.Kind.DRINK),
        (3, who, who, timezone.now(), Charge.Kind.DRINK),
        (4, who, None, None, Charge.Kind.DRINK),
        (5, who, who, None, Charge.Kind.DONATION),
        (2, other, other, None, Charge.Kind.FOOD),
    ]:
        ChargeFactory(
            participant=person,
            kiosk_booked_by=actor,
            occurred_on=end - timedelta(days=day),
            deleted_at=deleted,
            kind=kind,
            unit_price=Decimal("3.50"),
        )
    response = client.get(reverse("camp-detail", args=[camp.pk]))
    sales = response.context["dashboard"]["kiosk_sales"]
    assert sales["amount"] == Decimal("7")
    assert [row["count"] for row in sales["series"]] == [1, 0, 0, 0, 0, 0, 1]


def test_admin_only_required_checks_and_query_count(client, django_assert_max_num_queries):
    from billing.models import CampConsentDefinitionVersion
    from tests.factories import ActorFactory, GroupFactory

    day = timezone.localdate() + timedelta(days=12)
    camp = CampFactory(starts_on=day, ends_on=day + timedelta(days=4))
    camp.feature_overrides.create(feature_id="consent", enabled=True)
    CampConsentDefinitionVersion.objects.create(
        camp=camp, kind="declaration", key="rules", version=1, title="Test", text="Beispiel", required=True
    ).publish()
    ParticipantFactory.create_batch(40, camp=camp)
    client.force_login(SuperUserActorFactory())
    with django_assert_max_num_queries(35):
        assert 'data-chart="consent"' in overview(client, camp)
    editor = ActorFactory()
    editor.groups.add(GroupFactory(name="Bearbeiter"))
    client.force_login(editor)
    html = overview(client, camp)
    assert 'data-chart="consent"' not in html and 'data-kpi="consent"' not in html


def test_final_day_and_incomplete_payments_are_explicit(client):
    client.force_login(SuperUserActorFactory())
    today = timezone.localdate()
    camp = CampFactory(starts_on=today, ends_on=today)
    person = ParticipantFactory(camp=camp)
    ChargeFactory(participant=person, unit_price=Decimal("100.00"))
    PaymentFactory(participant=person, amount=Decimal("99.99"))
    shift = Shift.objects.create(camp=camp, name="Abbau", date=today, required_slots=1)
    ShiftAssignment.objects.create(shift=shift, participant=person)
    html = overview(client, camp)
    assert "Tag 1 von 1" in html
    assert "Dienste heute" in html and "Voll besetzt" in html
    assert "Verpflegung morgen" not in html
    assert "99 %" in html and "100 %" not in html
    assert "0,01\u00a0€" in html
