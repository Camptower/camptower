"""Neutral day catalog and self-only consumption commands for the private PWA."""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from functools import partial
from math import ceil
from typing import Any

from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone

from .models import (
    Camp,
    MealBookingOverride,
    MealOrder,
    MealPlanEntry,
    MealSignup,
    OfflineCatalog,
    OfflineShiftOperation,
    Participant,
    PriceRule,
)
from .offline_shifts import Identity, _digest, _key, _reply, _slots, _version, logout_tag
from .services import (
    _resolve_meal_price_rule_from_rules,
    lock_camp_price_rules_for_update,
    meal_booking_state,
    resolve_quick_booking_price_rule,
)

# Ordinary product names visible to everyone. Arbitrary administration text is
# never projected onto an unlocked, disconnected phone.
_DRINK = re.compile(
    r"(?:Wasser|Mineralwasser|Apfelschorle|Apfelsaft|Orangensaft|Cola|Cola Zero|"
    r"Zitronenlimonade|Orangenlimonade|Limonade|Eistee|Schorle|Saft|Kaffee|Tee)"
    r"(?: (?:\([0-9](?:[,.][0-9]{1,2})? ?l\)|[0-9](?:[,.][0-9]{1,2})? ?l|[0-9]{2,3} ?ml))?"
)
TICKETS = 12


def _reference(catalog: OfflineCatalog, item: list[str]) -> str:
    """Bind the claim to the exact visible fields, including amount, variant and date."""
    raw = json.dumps([catalog.pk.hex, *item], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _drink_rules(rules: dict[int, PriceRule], day: date) -> list[PriceRule]:
    drinks = [
        rule
        for rule in rules.values()
        if rule.kind == PriceRule.Kind.DRINK
        and not rule.is_archived
        and rule.meal_date is None
        and _DRINK.fullmatch(rule.name)
        and rule.unit_price >= 0
        and resolve_quick_booking_price_rule(rule, day, is_child=False, is_companion=False) is not None
    ]
    names = Counter(rule.name for rule in drinks)
    return [rule for rule in drinks if names[rule.name] == 1][:24]


def _meal_rule(rules: dict[int, PriceRule], meal: str, day: date) -> PriceRule | None:
    return _resolve_meal_price_rule_from_rules(
        (r for r in rules.values() if r.kind == PriceRule.Kind.MEAL), meal, day, is_child=False, is_companion=False
    )


def _price_version(rule: PriceRule) -> str:
    from .views import _kiosk_price_rule_state

    return _digest("price", _kiosk_price_rule_state(rule), rule.updated_at)


class _MealWindow:
    """Read the same locked camp's menu and ordering state once, independent of the number of offers."""

    def __init__(self, camp: Camp, days: tuple[date, ...]):
        self.camp = camp
        self.menus = {
            (m.meal_date, m.meal): (m.pk, m.description, m.updated_at)
            for m in MealPlanEntry.objects.filter(camp=camp, meal_date__in=days)
        }
        self.orders = {
            o.meal_date: (o.pk, o.is_sent, o.updated_at)
            for o in MealOrder.objects.filter(camp=camp, meal_date__in=days)
        }
        self.overrides = {
            (o.meal_date, o.meal): (o.pk, o.state, o.changed_at, o.updated_at)
            for o in MealBookingOverride.objects.filter(camp=camp, meal_date__in=days)
        }

    def locked(self, day: date, meal: str, now: datetime | None = None) -> bool:
        state = meal_booking_state(
            self.camp,
            day,
            meal=meal,
            now=now,
            override_states={key: row[1] for key, row in self.overrides.items()},
            sent_order_dates={key for key, row in self.orders.items() if row[1]},
        )
        return bool(state["locked"])

    def version(self, rule: PriceRule, meal: str, day: date) -> str:
        # Do not expose the menu, order metadata or actor on the mobile device.
        return _digest(
            "meal",
            _price_version(rule),
            day,
            meal,
            self.menus.get((day, meal)),
            self.orders.get(day),
            self.overrides.get((day, meal)),
            self.camp.meal_booking_cutoff_time,
        )


def _offers(identity: Identity, now: datetime):
    from .views import _variant_choices_for_booking_target

    actor = identity.actor
    today = timezone.localdate(now)
    if {"drinks", "meals"} & identity.scopes:
        camp, rules = lock_camp_price_rules_for_update(actor.camp)
        if "drinks" in identity.scopes:
            for rule in _drink_rules(rules, today):
                item = ["drink", rule.name, "1 ×", today.isoformat(), str(rule.unit_price)]
                yield {"kind": "drink", "item": item, "pk": rule.pk, "version": _price_version(rule)}, True
        if "meals" in identity.scopes:
            days = (today, today + timedelta(days=1))
            window = _MealWindow(camp, days)
            existing = set(
                MealSignup.objects.filter(participant=actor, family_member=None, meal_date__in=days).values_list(
                    "meal_date", "meal"
                )
            )
            for day in days:
                if not camp.ends_on or day > camp.ends_on:
                    continue
                for meal, label in MealSignup.Meal.choices:
                    if window.locked(day, meal, now):
                        continue
                    price = _meal_rule(rules, meal, day)
                    if not price or price.unit_price < 0:
                        continue
                    version = window.version(price, meal, day)
                    for variant, variant_label in _variant_choices_for_booking_target(False):
                        item = ["meal", label, variant_label, day.isoformat(), str(price.unit_price)]
                        yield (
                            {
                                "kind": "meal",
                                "item": item,
                                "pk": price.pk,
                                "version": version,
                                "meal": meal,
                                "variant": variant,
                            },
                            (day, meal) not in existing,
                        )
    if "shifts" in identity.scopes:
        for index, (shift, slot, available) in enumerate(_slots(actor, now)):
            if index >= 32:
                break
            item = ["shift", slot["category"], f"{slot['start']} – {slot['end']}", today.isoformat(), ""]
            yield (
                {"kind": "shift", "item": item, "pk": shift.pk, "version": _version(shift), "open": available},
                available,
            )


def issue(request: HttpRequest, identity: Identity, known: str | None) -> JsonResponse:
    """Revalidate current local offers without returning keys for any previous ticket."""
    now = timezone.now().astimezone(UTC)
    tag = logout_tag(request)
    previous = None
    if known:
        previous = OfflineCatalog.objects.filter(
            pk=known,
            camp_id=identity.actor.camp_id,
            logout_tag=tag,
            issued_at__lte=now,
            revoked_at__isnull=True,
            drinks_changed_at__isnull=True,
            meals_changed_at__isnull=True,
            expires_at__gt=now + timedelta(minutes=5),
            expires_at__lte=identity.catalog_until,
            operations__owner=identity.owner,
            operations__authorization=identity.catalog_authorization,
            operations__state=OfflineShiftOperation.State.PREPARED,
        ).first()
    offers = list(_offers(identity, now))
    if previous and previous.offers == {_reference(previous, o["item"]): o for o, _ in offers}:
        batch = previous
    else:
        batch = OfflineCatalog(
            camp_id=identity.actor.camp_id, issued_at=now, expires_at=identity.catalog_until, logout_tag=tag
        )
        batch.offers = {_reference(batch, o["item"]): o for o, _ in offers}
    available = [_reference(batch, o["item"]) for o, selectable in offers if selectable]
    tickets: list[OfflineShiftOperation] = []
    unchanged = batch is previous
    if batch.offers and not unchanged:
        window = timedelta(minutes=10)
        recent = OfflineShiftOperation.objects.filter(
            owner=identity.owner, catalog__isnull=False, created_at__gt=now - window
        )
        if recent.count() >= 10 * TICKETS:
            retry = recent.earliest("created_at").created_at + window - now
            response = _reply(error="rate_limit", status=429)
            response["Retry-After"] = str(max(1, ceil(retry.total_seconds())))
            return response
        batch.save()
        tickets = OfflineShiftOperation.objects.bulk_create(
            [
                OfflineShiftOperation(
                    catalog=batch,
                    owner=identity.owner,
                    authorization=identity.catalog_authorization,
                    expires_at=batch.expires_at,
                    kind="",
                )
                for _ in range(TICKETS)
            ]
        )
    # Expiry blocks a new charge. It cannot prove the absence of an offline request.
    # Retain issued IDs for status and abort, including after a later catalog refresh.
    return _reply(
        owner=identity.owner,
        logout_tag=logout_tag(request),
        catalog=batch.pk.hex,
        unchanged=unchanged,
        server_time=now,
        expires_at=batch.expires_at,
        # PostgreSQL JSONB does not preserve the insertion order of object keys.
        items=[entry["item"] for entry, _ in offers],
        available=available,
        tickets=[{"operation": t.pk.hex, "device_key": _key(t, "proof"), "data_key": _key(t, "data")} for t in tickets],
    )


def book_cost(op: OfflineShiftOperation, actor: Participant, offer: dict[str, Any]) -> str:
    """Called under the camp, actor and operation locks after online admission. Never pay out."""
    from .views import _book_meal_for_target, _notify_linked_booking_by_id, _save_kiosk_quick_charge

    camp, rules = lock_camp_price_rules_for_update(actor.camp)
    if op.catalog_id is None:
        return "offer_changed"
    catalog = OfflineCatalog.objects.select_for_update().get(pk=op.catalog_id, camp_id=camp.pk)
    day = date.fromisoformat(offer["item"][3])
    rule = rules.get(offer["pk"])
    if not rule or rule.is_archived or str(rule.unit_price) != offer["item"][4]:
        return "offer_changed"
    if op.kind == "drink":
        if (
            catalog.drinks_changed_at
            or day != timezone.localdate()
            or rule not in _drink_rules(rules, day)
            or _price_version(rule) != offer["version"]
        ):
            return "offer_changed"
        charge = _save_kiosk_quick_charge(actor, actor, None, rule, 1, day, op.pk)
        transaction.on_commit(
            partial(
                _notify_linked_booking_by_id, charge.pk, actor.pk, actor_display_name=actor.full_name, cancelled=False
            )
        )
        op.charge_id = charge.pk
        return ""

    meal = offer["meal"]
    window = _MealWindow(camp, (day,))
    if not camp.ends_on or day > camp.ends_on or window.locked(day, meal):
        return "meal_closed"
    if (
        catalog.meals_changed_at
        or _meal_rule(rules, meal, day) != rule
        or window.version(rule, meal, day) != offer["version"]
    ):
        return "offer_changed"
    # Never overwrite an online selection or reinstate a retracted meal on replay.
    signups = MealSignup.objects.select_for_update().filter(
        participant=actor, family_member=None, meal=meal, meal_date=day
    )
    if signups.exists():
        return "existing_meal"
    _book_meal_for_target(
        {"kind": "participant", "object": actor},
        day,
        meal,
        offer["variant"],
        rule,
        actor,
        dependencies_lock_acquired=True,
        price_rule_lock_acquired=True,
    )
    op.charge_id = signups.get().charge_id
    return ""
