"""Operator-only review and activation of a camp's DATEV accounting profile."""

from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from .datev_forms import MAX_RULES, ConfirmationForm, HeaderForm, ProfileEditor, RuleForm, rule_count
from .datev_profiles import (
    Action,
    ProfileConflict,
    ProfileState,
    activate_profile,
    external_profile,
    read_preview,
)
from .datev_validation import parse_profile
from .models import Camp
from .permissions import superuser_required


def _check_fields(request: HttpRequest, action: str) -> None:
    allowed = {"action", "csrfmiddlewaretoken"}
    if action in {"confirm", "revise"}:
        allowed |= {"ticket", *ConfirmationForm.base_fields}
    elif action in {"edit", "add"}:
        allowed |= {"baseline", "rules-TOTAL_FORMS", *HeaderForm.base_fields}
        for i in range(rule_count(request.POST)):
            allowed.update(f"rules-{i}-{field}" for field in RuleForm.base_fields)
            if request.POST.get(f"rules-{i}-remove", "yes") != "yes":
                raise ValueError("Ungültige Auswahl zum Entfernen einer Regel.")
    elif action in {Action.IMPORT, Action.FALLBACK}:
        allowed.add("baseline")
    else:
        raise ValueError("Ungültige Aktion.")
    if request.FILES or any(k not in allowed or len(v) != 1 for k, v in request.POST.lists()):
        raise ValueError("Unbekannte oder doppelte Felder.")


@never_cache
@superuser_required
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters()
def datev_profile(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Show only the selected camp. POST previews cannot modify the effective mapping."""
    camp = get_object_or_404(Camp, pk=camp_id)
    state = ProfileState.load(camp)
    actor_id = request.user.pk
    assert actor_id is not None
    session = request.session.session_key
    baseline = state.baseline(actor_id, session)
    history = Paginator(camp.datev_profile_revisions.all(), 5).get_page(request.GET.get("page"))
    context: dict[str, Any] = {"camp": camp, "state": state, "baseline": baseline, "history": history}
    template = "billing/datev_profile.html"
    try:
        current = state.profile()
        parse_profile(current)
    except ValueError as exc:
        context["source_error"] = str(exc)
        current = None
    context["current"] = current
    if state.managed and current and len(current["rules"]) > MAX_RULES:
        context["too_large"] = MAX_RULES
    else:
        context["editor"] = ProfileEditor(current if state.managed else None)
    if request.method == "GET":
        return render(request, template, context)

    action = request.POST.get("action", "")
    post = request.POST
    try:
        _check_fields(request, action)
        if action in {"confirm", "revise"}:
            ticket = post.get("ticket", "")
            operation, profile = read_preview(ticket, baseline)
            if action == "revise":
                if operation != Action.EDIT:
                    raise ValueError("Nur eigene Eingaben können bearbeitet werden.")
                context["editor"] = ProfileEditor(profile)
                return render(request, template, context)
            form = ConfirmationForm(post)
            context.update(ticket=ticket, proposal=profile, operation=operation, confirmation=form)
            if not form.is_valid():
                return render(request, template, context, status=400)
            activate_profile(
                camp_id=camp.pk,
                actor_id=actor_id,
                session=session,
                ticket=ticket,
                password=form.cleaned_data["current_password"],
            )
            messages.success(request, f"DATEV-Profil für {camp} · Revision {state.revision + 1} gespeichert.")
            return redirect("camp-datev-profile", camp.pk)

        if post.get("baseline") != baseline:
            raise ProfileConflict
        if action in {"edit", "add"}:
            if context.get("too_large"):
                raise ValueError("Dieses Profil ist für den Formular-Editor zu groß.")
            editor = ProfileEditor(data=post)
            context["editor"] = editor
            if action == "add":
                if rule_count(post) == MAX_RULES:
                    raise ValueError(f"Im Formular sind maximal {MAX_RULES} Regeln möglich.")
                return render(request, template, context)
            candidate = editor.profile()
            if candidate is None:
                raise ValueError("Prüfe die markierten Felder.")
        else:
            candidate = external_profile(camp)
        ticket = state.preview(baseline, action, candidate)
        context.update(proposal=candidate, operation=action, ticket=ticket, confirmation=ConfirmationForm())
    except ProfileConflict:
        context.pop("proposal", None)
        context["error"] = "Profil, Sitzung oder Vorschau nicht mehr aktuell. Bitte lade die Seite neu."
        return render(request, template, context, status=409)
    except ValueError as exc:
        context["error"] = str(exc)
        return render(request, template, context, status=400)
    return render(request, template, context)
