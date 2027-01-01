"""Contract for typed, camp-local DATEV profiles and the existing ENV parser."""

from copy import deepcopy
from datetime import date

import pytest

from billing.datev_export import DatevExportError
from billing.datev_validation import parse_profile


@pytest.fixture
def profile():
    return {
        "header": {
            "consultant_number": "12345",
            "client_number": "67890",
            "fiscal_year_start": "2025-01-01",
            "account_length": 4,
            "chart_of_accounts": "42",
            "batch_name": "Testlager Juni",
            "currency": "EUR",
        },
        "rules": [
            {
                "kind": "payment",
                "category": "",
                "account": "1234",
                "counter_account": "5678",
                "side": "S",
                "kost1_sphere": "1",
                "tax_key": "0003",
            }
        ],
    }


def test_profile_round_trip_keeps_original_selector_and_leading_zeroes(profile):
    rule = profile["rules"][0]
    rule["cost_center_selector"] = ""
    profile["rules"].append(dict(rule, cost_center_selector="camp-1"))
    original = deepcopy(profile)
    for strict in (True, False):
        config = parse_profile(profile, strict=strict)
        assert config.header.fiscal_year_start == date(2025, 1, 1)
        assert config.header.created_at.tzinfo
        assert [r.cost_center_selector for r in config.rules] == ["", "camp-1"]
        assert config.rules[0].category == ""
        assert config.rules[0].tax_key == "0003"
        assert config.rules[1].kost2_cost_center is None
        assert profile == original


def test_independent_selectors_do_not_add_defaults_or_normalize_matching_fields(profile):
    profile["header"]["chart_of_accounts"] = "03"
    rule = profile["rules"][0]
    del rule["kost1_sphere"], rule["tax_key"]
    profile["rules"].extend([dict(rule, kind="correction"), dict(rule, category=" Bar ")])
    config = parse_profile(profile)
    assert [r.category for r in config.rules] == ["", "", " Bar "]
    assert all(r.kost1_sphere is None and r.cost_center_selector is None and r.tax_key is None for r in config.rules)


@pytest.mark.parametrize(
    "changes",
    [
        {"consultant_number": "1000"},
        {"client_number": "0"},
        {"account_length": 9},
        {"fiscal_year_start": "2100-01-01"},
        {"batch_name": "東京"},
        {"currency": "USD"},
        {"chart_of_accounts": "ABC"},
    ],
)
def test_header_validation_precedes_any_export(profile, changes):
    profile["header"].update(changes)
    with pytest.raises(DatevExportError):
        parse_profile(profile)


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "unknown"},
        {"category": "a" * 121},
        {"category": "bad\nvalue"},
        {"cost_center_selector": "b" * 51},
        {"account": "0"},
        {"counter_account": "123456"},
        {"counter_account": "1234"},
        {"side": "D"},
        {"tax_key": "123"},
        {"kost1_sphere": "5"},
        {"kost2_cost_center": "東京"},
    ],
)
def test_invalid_unused_rules_cannot_be_adopted_but_legacy_parsing_is_unchanged(profile, changes):
    unused = dict(profile["rules"][0], category="other")
    unused.update(changes)
    profile["rules"].append(unused)
    assert len(parse_profile(profile, strict=False).rules) == 2
    with pytest.raises(DatevExportError, match="Regel 2"):
        parse_profile(profile)


def test_missing_sphere_and_empty_rules(profile):
    del profile["rules"][0]["kost1_sphere"]
    with pytest.raises(DatevExportError, match="SKR42"):
        parse_profile(profile)
    profile["rules"].clear()
    assert parse_profile(profile, strict=False).rules == ()
    with pytest.raises(DatevExportError):
        parse_profile(profile)


@pytest.mark.parametrize("first,second", [(None, None), ("A", "A"), (None, "A"), ("A", None), ("", None)])
def test_ambiguous_selectors_in_either_order(profile, first, second):
    profile["rules"] = [
        {**profile["rules"][0], **({"cost_center_selector": value} if value is not None else {})}
        for value in (first, second)
    ]
    with pytest.raises(DatevExportError, match="mehrdeutig"):
        parse_profile(profile)


@pytest.mark.parametrize(
    "part,field,value",
    [
        ("profile", "other", "untrusted-value"),
        ("profile", "header", []),
        ("profile", "rules", {}),
        ("profile", "rules", [None]),
        ("profile", "rules", [{"account": "missing-fields"}]),
        ("header", "created_at", "untrusted-value"),
        ("header", "account_length", True),
        ("header", "fiscal_year_start", "untrusted-value"),
        ("rule", "unknown", "untrusted-value"),
        ("rule", "tax_key", None),
        ("rule", "account", 1234),
    ],
)
def test_bad_schema_never_echoes_values(profile, part, field, value):
    target = {"profile": profile, "header": profile["header"], "rule": profile["rules"][0]}[part]
    target[field] = value
    for strict in (True, False):
        with pytest.raises(ValueError) as exc:
            parse_profile(profile, strict=strict)
        assert str(exc.value) == "DATEV-Konfiguration prüfen. Kopfzeile oder Kontierungsregeln sind ungültig."
