"""Operator boundary for the isolated, restart-only updater policy."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import User
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from config.updater_policy import BOUNDS, DEFAULTS, ENVIRONMENTS, validate_overrides
from config.views import access_denied

from .deployment_updates import UpdateAgentError
from .permissions import superuser_required

GROUPS = (
    ("Freigabe und Prüfung", ("UPDATE_ENVIRONMENT", "UPDATE_HEALTH_TIMEOUT")),
    (
        "Diagnose und Leistung",
        (
            "LOG_LEVEL",
            "MAX_AGENT_CONCURRENT_REQUESTS",
            "AGENT_READ_TIMEOUT_SECONDS",
            "MAX_AGENT_BODY_BYTES",
            "MAX_REGISTRY_RESPONSE_BYTES",
        ),
    ),
    (
        "Portainer und Start",
        (
            "PORTAINER_REQUEST_TIMEOUT_SECONDS",
            "PORTAINER_STARTUP_TIMEOUT_SECONDS",
            "PORTAINER_STARTUP_INITIAL_BACKOFF_SECONDS",
            "PORTAINER_STARTUP_MAX_BACKOFF_SECONDS",
        ),
    ),
    (
        "Wiederaufnahme",
        (
            "RECOVERY_CONVERGENCE_TIMEOUT_SECONDS",
            "RECOVERY_CONVERGENCE_INITIAL_BACKOFF_SECONDS",
            "RECOVERY_CONVERGENCE_MAX_BACKOFF_SECONDS",
        ),
    ),
)
LABELS = {
    "UPDATE_ENVIRONMENT": (
        "Freigabekanal",
        (
            "Begrenzt die angebotenen Versionen auf freigegebene Kanäle. Das Deployment legt "
            "die Obergrenze fest. Speichern installiert keine Version."
        ),
    ),
    "UPDATE_HEALTH_TIMEOUT": (
        "Gesundheitsprüfung (Sekunden)",
        "So lange darf die App nach einem Update zum Starten brauchen. Zu wenig Zeit kann ein Zurücksetzen auslösen.",
    ),
    "LOG_LEVEL": (
        "Protokollstufe",
        (
            "INFO zeigt den normalen Betrieb, WARNING nur Warnungen und Fehler, ERROR nur "
            "Fehler. Debug-Ausgaben bleiben gesperrt."
        ),
    ),
    "MAX_AGENT_CONCURRENT_REQUESTS": (
        "Gleichzeitige Anfragen",
        "Begrenzt parallele Verbindungen zum Updater. Weitere Anfragen werden bei Auslastung abgewiesen.",
    ),
    "AGENT_READ_TIMEOUT_SECONDS": (
        "Anfrage einlesen (Sekunden)",
        "Begrenzt die Wartezeit auf Daten einer Verbindung. Kleine Werte brechen langsame Anfragen früher ab.",
    ),
    "MAX_AGENT_BODY_BYTES": (
        "Anfragegröße (Byte)",
        "Größere Anfragen werden abgelehnt. Ein höherer Wert kann mehr Arbeitsspeicher beanspruchen.",
    ),
    "MAX_REGISTRY_RESPONSE_BYTES": (
        "Registry-Antwort (Byte)",
        "Begrenzt den Speicherbedarf der Versionsabfrage. Zu kleine Werte können den Versionskatalog blockieren.",
    ),
    "PORTAINER_REQUEST_TIMEOUT_SECONDS": (
        "Portainer-Anfrage (Sekunden)",
        "Begrenzt die Wartezeit pro Anfrage. Zu kurze Fristen können die Update-Prüfung unterbrechen.",
    ),
}
for prefix, purpose in (
    ("PORTAINER_STARTUP", "beim Start des Updaters"),
    ("RECOVERY_CONVERGENCE", "nach einem unterbrochenen Update"),
):
    LABELS[prefix + "_TIMEOUT_SECONDS"] = (
        "Gesamtdauer (Sekunden)",
        f"Begrenzt die Wartezeit auf Portainer {purpose}. Danach stoppt der Vorgang.",
    )
    LABELS[prefix + "_INITIAL_BACKOFF_SECONDS"] = (
        "Erste Pause (Sekunden)",
        f"Zeit vor dem ersten erneuten Versuch {purpose}. Kurze Pausen erhöhen die Zahl der Anfragen.",
    )
    LABELS[prefix + "_MAX_BACKOFF_SECONDS"] = (
        "Längste Pause (Sekunden)",
        (
            f"Die Pausen {purpose} wachsen bis zu dieser Grenze. Sie muss zwischen der ersten "
            "Pause und der Gesamtdauer liegen."
        ),
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class AgentSettings(dict[str, Any]):
    restart_supported: bool = False


def exchange(payload: dict[str, Any] | None = None, *, restart: bool = False) -> dict[str, Any]:
    """Use only the configured service, without proxy or redirect forwarding of the bearer token."""
    if not settings.UPDATE_AGENT_URL or not settings.UPDATE_AGENT_TOKEN:
        raise UpdateAgentError("Agent fehlt")
    req = urllib.request.Request(
        settings.UPDATE_AGENT_URL + ("/settings/restart" if restart else "/settings"),
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": "Bearer " + settings.UPDATE_AGENT_TOKEN, "Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(req, timeout=5) as response:
            raw = response.read(16385)
            if len(raw) > 16384 or (restart and response.status != 202):
                raise UpdateAgentError("Agent")
            value = json.loads(raw)
            if payload is None and isinstance(value, dict):
                value = AgentSettings(value)
                value.restart_supported = response.headers.get("X-CampTower-Updater-Restart") == "1"
    except urllib.error.HTTPError as exc:
        raise UpdateAgentError("Agent", public_code="conflict" if exc.code == 409 else None) from None
    except (OSError, ValueError, RecursionError):
        raise UpdateAgentError("Agent") from None
    if not isinstance(value, dict):
        raise UpdateAgentError("Agent")
    return value


def checked(state: dict[str, Any]) -> dict[str, Any]:
    if (
        set(state) != {"revision", "values", "effective", "can_rollback", "ceiling"}
        or type(state["revision"]) is not int
        or not 0 <= state["revision"] < 2**63
        or type(state["can_rollback"]) is not bool
        or not isinstance(state["ceiling"], str)
        or state["ceiling"] not in ENVIRONMENTS
    ):
        raise UpdateAgentError("Agent")
    for field in ("values", "effective"):
        values = state[field]
        if not isinstance(values, dict) or set(values) != set(DEFAULTS):
            raise UpdateAgentError("Agent")
        try:
            validate_overrides(values, {**DEFAULTS, "UPDATE_ENVIRONMENT": state["ceiling"]})
        except ValueError:
            raise UpdateAgentError("Agent") from None
    return state


class UpdaterForm(forms.Form):
    revision = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    action = forms.ChoiceField(
        choices=[
            ("save", "Einstellungen speichern"),
            ("reset", "Startwerte übernehmen"),
            ("rollback", "Letzte Änderung zurücknehmen"),
        ],
        label="Aktion",
        initial="save",
    )
    current_password = forms.CharField(
        label="Aktuelles Passwort",
        max_length=4096,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    confirm = forms.BooleanField(
        label="Ich bestätige die gewählte Aktion. Sie gilt nach dem nächsten Updater-Neustart."
    )

    def __init__(self, request: HttpRequest, state: dict[str, Any]):
        super().__init__(
            request.POST if request.method == "POST" else None,
            initial={**state["values"], "revision": state["revision"]},
        )
        self.state = state
        self.confirmed = request.POST.get("confirm") == "on"
        self.duplicated = any(len(request.POST.getlist(key)) != 1 for key in request.POST)
        actions = [("save", "Einstellungen speichern"), ("reset", "Startwerte übernehmen")]
        if state["can_rollback"]:
            actions.append(("rollback", "Letzte Änderung zurücknehmen"))
        self.fields["action"] = forms.ChoiceField(label="Aktion", choices=actions, initial="save")
        for name, default in DEFAULTS.items():
            label, hint = LABELS[name]
            shown = str(int(default)) if isinstance(default, float) and default.is_integer() else str(default)
            unit = " Sekunden" if label.endswith("(Sekunden)") else " Byte" if label.endswith("(Byte)") else ""
            help_text = f"Standardwert: {shown}{unit}. {hint} Wirksam nach Neustart des Updaters."
            if name in ("UPDATE_ENVIRONMENT", "LOG_LEVEL"):
                choices = (
                    ENVIRONMENTS[state["ceiling"]] if name == "UPDATE_ENVIRONMENT" else ("INFO", "WARNING", "ERROR")
                )
                self.fields[name] = forms.ChoiceField(
                    label=label, help_text=help_text, choices=[(k, k) for k in choices]
                )
            else:
                low, high = BOUNDS[name]
                if isinstance(default, int):
                    self.fields[name] = forms.IntegerField(
                        label=label, help_text=help_text, min_value=int(low), max_value=int(high)
                    )
                else:
                    self.fields[name] = forms.FloatField(
                        label=label, help_text=help_text, min_value=low, max_value=high
                    )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if not self.confirmed:
            self.add_error("confirm", "Bitte bestätige die gewählte Aktion.")
        if self.duplicated or any(k not in {*self.fields, "csrfmiddlewaretoken"} for k in self.data):
            raise forms.ValidationError("Unbekannte oder doppelte Felder.")
        if data.get("action") == "save" and not self.errors:
            try:
                validate_overrides(
                    {k: data[k] for k in DEFAULTS}, {**DEFAULTS, "UPDATE_ENVIRONMENT": self.state["ceiling"]}
                )
            except ValueError:
                raise forms.ValidationError(
                    "Die erste Pause darf die längste Pause nicht überschreiten. Beide müssen innerhalb "
                    "der Gesamtdauer liegen."
                ) from None
        return data


def _locked_operator(request: HttpRequest) -> User:
    if request.user.pk is None:
        raise PermissionDenied
    actor = User.objects.select_for_update().filter(pk=request.user.pk, is_active=True, is_superuser=True).first()
    if not actor:
        raise PermissionDenied
    return actor


@transaction.atomic
def _save(request: HttpRequest, form: UpdaterForm) -> bool:
    actor = _locked_operator(request)
    data = form.cleaned_data
    if not actor.check_password(data.pop("current_password")):
        form.add_error("current_password", "Bitte bestätige mit deinem aktuellen lokalen Passwort.")
        return False
    if data["revision"] != form.state["revision"]:
        raise UpdateAgentError("Agent", public_code="conflict")
    changes = {k: data[k] for k in DEFAULTS if data[k] != form.state["values"][k]} if data["action"] == "save" else {}
    if data["action"] == "save" and not changes:
        form.add_error(None, "Es gibt keine geänderten Werte.")
        return False
    result = checked(
        exchange(dict(action=data["action"], actor_id=actor.pk, revision=data["revision"], values=changes))
    )
    if result["revision"] != data["revision"] + 1:
        raise UpdateAgentError("Agent")
    return True


_SALT = "billing.updater-restart"


def _restart_available(state: dict[str, Any]) -> bool:
    return getattr(state, "restart_supported", False) is True and state["values"] != state["effective"]


def _unavailable(request: HttpRequest, exc: UpdateAgentError) -> HttpResponse:
    conflict = exc.public_code == "conflict"
    return render(request, "billing/updater_settings.html", {"conflict": conflict}, status=409 if conflict else 503)


@never_cache
@superuser_required
@require_POST
@sensitive_post_parameters()
@transaction.atomic
def restart(request: HttpRequest) -> HttpResponse:
    """Reauthenticate for a single pending revision. The service owns exclusion and audit."""
    if (
        not request.is_secure()
        or request.FILES
        or request.GET
        or set(request.POST) - {"csrfmiddlewaretoken", "ticket", "current_password", "confirm"}
        or any(len(request.POST.getlist(k)) != 1 for k in request.POST)
        or request.POST.get("confirm") != "on"
    ):
        raise PermissionDenied
    try:
        actor_id, revision = signing.loads(request.POST.get("ticket", ""), salt=_SALT, max_age=300)
    except (signing.BadSignature, TypeError, ValueError):
        return render(request, "billing/updater_settings.html", {"reauth_failed": True}, status=403)
    actor = _locked_operator(request)
    password = request.POST.get("current_password", "")
    if actor_id != actor.pk or not 0 < len(password) <= 4096 or not actor.check_password(password):
        return render(request, "billing/updater_settings.html", {"reauth_failed": True}, status=403)
    try:
        state = checked(exchange())
        if not _restart_available(state) or state["revision"] != revision:
            raise UpdateAgentError("Agent", public_code="conflict")
        ack = exchange({"actor_id": actor.pk, "revision": revision}, restart=True)
        if (
            set(ack) != {"accepted", "revision"}
            or ack["accepted"] is not True
            or type(ack["revision"]) is not int
            or ack["revision"] != revision + 1
        ):
            raise UpdateAgentError("Agent")
    except UpdateAgentError as exc:
        return _unavailable(request, exc)
    request.session["updater_restart_requested"] = actor.pk
    return redirect("updater-advanced")


@never_cache
@superuser_required
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters()
def advanced(request: HttpRequest) -> HttpResponse:
    """Display a restart-only snapshot. The updater persists the actor and revision atomically."""
    template = "billing/updater_settings.html"
    if not request.is_secure():
        return access_denied(request, detail="Öffne die erweiterten Einstellungen über eine sichere Verbindung.")
    if request.FILES:
        raise PermissionDenied
    if request.method == "GET" and request.session.pop("updater_restart_requested", None) == request.user.pk:
        return render(request, template, {"restart_requested": True})
    try:
        state = checked(exchange())
        form = UpdaterForm(request, state)
        if request.method == "POST" and form.is_valid() and _save(request, form):
            messages.success(request, "Gespeichert. Prüfe, ob ein Neustart des Updaters aussteht.")
            return redirect("updater-advanced")
    except UpdateAgentError as exc:
        return _unavailable(request, exc)
    groups = [
        (name, [(form[key], state["effective"][key], state["effective"][key] != state["values"][key]) for key in keys])
        for name, keys in GROUPS
    ]
    return render(
        request,
        template,
        dict(
            form=form,
            groups=groups,
            pending=state["values"] != state["effective"],
            ceiling=state["ceiling"],
            restart_ticket=signing.dumps([request.user.pk, state["revision"]], salt=_SALT)
            if _restart_available(state)
            else None,
        ),
    )
