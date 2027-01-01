"""Structured DATEV inputs. Empty categories and unassigned cost centres are distinct selectors."""

from datetime import date
from typing import Any

from django import forms
from django.http import QueryDict

from .datev_profiles import Profile
from .finance_export import FINANCE_EXPORT_CURRENCY

# Each row sends up to 11 fields. Stay within Django's standard 1000-field POST limit.
MAX_RULES = 89


class HeaderForm(forms.Form):
    consultant_number = forms.CharField(label="Beraternummer", max_length=7, strip=False)
    client_number = forms.CharField(label="Mandantennummer", max_length=5, strip=False)
    fiscal_year_start = forms.DateField(
        label="Beginn des Wirtschaftsjahres", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
    )
    account_length = forms.IntegerField(label="Sachkontenlänge", min_value=4, max_value=8)
    chart_of_accounts = forms.CharField(label="Kontenrahmen", max_length=4, strip=False)
    batch_name = forms.CharField(label="Stapelname", max_length=30, strip=False)
    currency = forms.CharField(
        label="Währung", initial=FINANCE_EXPORT_CURRENCY, widget=forms.TextInput(attrs={"readonly": True})
    )


class RuleForm(forms.Form):
    kind = forms.ChoiceField(
        label="Buchungsart",
        choices=[
            ("", "Bitte wählen"),
            ("income", "Forderung (income)"),
            ("expense", "Auslage (expense)"),
            ("payment", "Zahlung (payment)"),
            ("payout", "Auszahlung (payout)"),
            ("correction", "Korrektur (correction)"),
        ],
    )
    category = forms.CharField(label="Kategorie", required=False, strip=False, max_length=120)
    scope = forms.ChoiceField(
        label="Gilt für",
        choices=[
            ("", "Bitte wählen"),
            ("all", "Alle Kostenstellen"),
            ("empty", "Nur ohne Kostenstelle"),
            ("exact", "Eine bestimmte Kostenstelle"),
        ],
    )
    cost_center_selector = forms.CharField(
        label="Kennung der ausgewählten Kostenstelle", required=False, strip=False, max_length=50
    )
    account = forms.CharField(label="Konto", max_length=9, strip=False)
    counter_account = forms.CharField(label="Gegenkonto", max_length=9, strip=False)
    side = forms.ChoiceField(
        label="Kontoseite bei positivem Betrag", choices=[("", "Bitte wählen"), ("S", "Soll"), ("H", "Haben")]
    )
    tax_key = forms.CharField(label="BU-Schlüssel (optional)", required=False, max_length=4, strip=False)
    kost1_sphere = forms.CharField(label="KOST1 · Sphäre", required=False, max_length=36, strip=False)
    kost2_cost_center = forms.CharField(label="KOST2 · Kostenstelle", required=False, max_length=36, strip=False)
    remove = forms.BooleanField(
        label="Regel entfernen", required=False, widget=forms.CheckboxInput(attrs={"value": "yes"})
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if data.get("remove"):
            return data
        if "cost_center_selector" in data and (data.get("scope") == "exact") != bool(data["cost_center_selector"]):
            self.add_error("cost_center_selector", "Gib die Kennung nur für eine bestimmte Kostenstelle ein.")
        return data

    def mapping(self) -> dict[str, str]:
        data = self.cleaned_data
        rule = {name: data[name] for name in ("kind", "category", "account", "counter_account", "side")}
        if data["scope"] != "all":
            rule["cost_center_selector"] = data["cost_center_selector"]
        for name in ("tax_key", "kost1_sphere", "kost2_cost_center"):
            if data[name]:
                rule[name] = data[name]
        return rule


class ConfirmationForm(forms.Form):
    current_password = forms.CharField(
        label="Aktuelles lokales Passwort",
        strip=False,
        max_length=4096,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    confirm = forms.BooleanField(label="Ich habe Buchungskopf und Kontierung für dieses Lager geprüft.")

    def clean_confirm(self) -> bool:
        if self.data.get("confirm") != "on":
            raise forms.ValidationError("Bestätige die Vorschau.")
        return True


def initial_rule(rule: dict[str, str]) -> dict[str, str]:
    scope = "all" if "cost_center_selector" not in rule else ("exact" if rule["cost_center_selector"] else "empty")
    return {**rule, "scope": scope}


def rule_count(data: QueryDict) -> int:
    count = data.get("rules-TOTAL_FORMS", "")
    if not count.isascii() or not count.isdecimal() or len(count) > 2 or not 1 <= int(count) <= MAX_RULES:
        raise ValueError("Ungültige Anzahl von Kontierungsregeln.")
    return int(count)


class ProfileEditor:
    """One header and a bounded list of rules with explicit add/remove operations."""

    def __init__(self, profile: Profile | None = None, data: QueryDict | None = None):
        header = dict(profile["header"]) if profile else {}
        if header:
            header["fiscal_year_start"] = date.fromisoformat(header["fiscal_year_start"])
        initial = [initial_rule(r) for r in profile["rules"]] if profile else [{}]
        if data is not None:
            initial = [{} for _ in range(rule_count(data))]
            if data.get("action") == "add" and len(initial) < MAX_RULES:
                header = {k: data.get(k, "") for k in HeaderForm.base_fields}
                initial = [
                    {k: data.get(f"rules-{i}-{k}", "") for k in RuleForm.base_fields} for i in range(len(initial))
                ]
                initial.append({})
                data = None
        self.header = HeaderForm(data, initial=header)
        self.rules = [RuleForm(data, initial=r, prefix=f"rules-{i}") for i, r in enumerate(initial)]

    @property
    def can_add(self) -> bool:
        return len(self.rules) < MAX_RULES

    def profile(self) -> Profile | None:
        valid = self.header.is_valid()
        rules = []
        for form in self.rules:
            if form.data.get(form.add_prefix("remove")) == "yes":
                continue
            if form.is_valid():
                rules.append(form.mapping())
            else:
                valid = False
        if not valid:
            return None
        header = self.header.cleaned_data.copy()
        header["fiscal_year_start"] = header["fiscal_year_start"].isoformat()
        return {"header": header, "rules": rules}
