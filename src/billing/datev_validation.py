"""Parse existing DATEV profiles without guessing any missing accounting values."""

from datetime import date
from typing import get_args

from django.utils import timezone

from .datev_export import (
    DatevExportConfig,
    DatevExportError,
    DatevHeader,
    DatevPostingRule,
    validate_header,
    validate_mapping,
)
from .finance_export import FinanceRowKind


def parse_profile(profile: object, *, strict: bool = True) -> DatevExportConfig:
    """Validate all rules for managed profiles. Legacy exports validate matched rules at serialization."""
    try:
        if not isinstance(profile, dict) or set(profile) != {"header", "rules"}:
            raise TypeError
        header = profile["header"]
        rules = profile["rules"]
        if not isinstance(header, dict) or not isinstance(rules, list):
            raise TypeError
        if type(header.get("account_length")) is not int or any(
            not isinstance(value, str) for key, value in header.items() if key != "account_length"
        ):
            raise TypeError
        header = {**header, "fiscal_year_start": date.fromisoformat(header["fiscal_year_start"])}
        if any(not isinstance(rule, dict) or not all(isinstance(v, str) for v in rule.values()) for rule in rules):
            raise TypeError
        config = DatevExportConfig(
            header=DatevHeader(**header, created_at=timezone.localtime()),
            rules=tuple(DatevPostingRule(**rule) for rule in rules),
        )
    except (KeyError, TypeError, ValueError):
        raise ValueError("DATEV-Konfiguration prüfen. Kopfzeile oder Kontierungsregeln sind ungültig.") from None
    if strict:
        _validate_profile(config)
    return config


def _validate_profile(config: DatevExportConfig) -> None:
    """Check every mapping without materializing transactions or exposing rejected values."""
    errors: list[str] = []
    validate_header(config.header, None, errors)
    _check_encoding(config.header.batch_name, "Stapelname", errors)
    if not config.rules:
        errors.append("Mindestens eine Kontierungsregel ist erforderlich.")
    selectors: dict[tuple[str, str], set[str | None]] = {}
    for index, rule in enumerate(config.rules, start=1):
        location = f"Regel {index}"
        if rule.kind not in get_args(FinanceRowKind):
            errors.append(f"{location}: Unbekannte Buchungsart.")
        if len(rule.category) > 120 or not rule.category.isprintable():
            errors.append(f"{location}: Kategorie darf höchstens 120 druckbare Zeichen enthalten.")
        selector = rule.cost_center_selector
        if selector is not None and (len(selector) > 50 or not selector.isprintable()):
            errors.append(f"{location}: Kostenstelle darf höchstens 50 druckbare Zeichen enthalten.")
        # Absent selectors match every row. An explicit empty string matches only unassigned rows.
        seen = selectors.setdefault((rule.kind, rule.category), set())
        if selector in seen or None in seen or (selector is None and seen):
            errors.append(f"{location}: Die Kontierung ist mehrdeutig. Prüfe Art, Kategorie und Kostenstelle.")
        seen.add(selector)
        validate_mapping(rule, config.header, errors, location=location)
        _check_encoding(rule.kost1_sphere or "", f"{location} KOST1", errors)
        _check_encoding(rule.kost2_cost_center or "", f"{location} KOST2", errors)
    if errors:
        raise DatevExportError(errors)


def _check_encoding(value: str, label: str, errors: list[str]) -> None:
    try:
        value.encode("cp1252")
    except UnicodeEncodeError:
        errors.append(f"{label}: Zeichen lassen sich nicht in Windows-1252 darstellen.")
