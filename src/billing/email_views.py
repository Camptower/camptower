import json
import smtplib
from collections import Counter
from datetime import timedelta
from typing import Any
from uuid import uuid4

from django.contrib import messages
from django.core import signing
from django.db.models import Count, Q
from django.db.models.functions import Length
from django.http import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .email_credentials import EmailCredentialError
from .email_delivery import (
    has_valid_recipient_email,
    information_recipient_mapping,
    queue_information_notifications,
    queue_settlement_email_batch,
    requeue_failed_email_delivery,
    resolve_information_recipients,
    resolve_settlement_recipients,
    send_configuration_test_email,
    settlement_recipient_mapping,
)
from .email_forms import (
    CampAnnouncementForm,
    EmailConfigurationForm,
    InformationEmailForm,
    ManualEmailContentForm,
    SettlementEmailForm,
)
from .models import (
    Camp,
    CampAnnouncement,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
    EmailTestLog,
    ManualDispatchPreview,
    SettlementRun,
)
from .notifications import InformationPushTarget, resolve_information_push_targets
from .permissions import admin_required, editor_required, is_admin, is_huebers, meal_manager_required

EMAIL_PREVIEW_SIGNING_SALT = "billing.manual-email-preview.v2"
EMAIL_PREVIEW_HMAC_SALT = "billing.manual-email-preview.content.v2"
EMAIL_PREVIEW_MAX_AGE_SECONDS = 60 * 60
PRIVATE_SYSTEM_EMAIL_KINDS = (EmailBatch.Kind.ACCOUNT_RECOVERY, EmailBatch.Kind.EMAIL_CHANGE)


def _preview_key(request: HttpRequest, scope: str) -> str:
    """Isolate the latest decision in each session, camp or invoice run."""
    return salted_hmac(
        "billing.manual-email-preview.scope", f"{request.session.session_key}:{scope}", algorithm="sha256"
    ).hexdigest()


def _compose_form[F: ManualEmailContentForm](
    request: HttpRequest, form_type: type[F], *, selection: str, preview_key: str, **kwargs: Any
) -> tuple[F, str]:
    """Only preview and confirm validate a complete message. Draft actions never submit it."""
    actions = request.POST.getlist("action")
    action = actions[0] if len(actions) == 1 else ""
    form = form_type(request.POST if action in {"preview", "confirm"} else None, **kwargs)
    if request.method == "POST" and (action != "confirm" or form.errors):
        ManualDispatchPreview.objects.filter(pk=preview_key).delete()
        if not form.is_bound:
            form.restore_draft(request.POST, selection, action)
    return form, action


def _preview_digest(
    *,
    key: str,
    user_id: int,
    camp: Camp,
    form: ManualEmailContentForm,
    recipients: list[dict[str, object]],
    people: list[tuple[int, str]] | None = None,
    devices: list[InformationPushTarget] | None = None,
) -> str:
    """Bind every validated field, the displayed context and the actual destinations to this decision."""
    payload = {
        "scope": key,
        "user": user_id,
        "camp": [camp.pk, camp.name, camp.year],
        "fields": form.cleaned_data,
        "recipients": recipients,
        "people": people,
        "devices": devices,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return salted_hmac(EMAIL_PREVIEW_HMAC_SALT, encoded, algorithm="sha256").hexdigest()


def _sign_preview(key: str, digest: str) -> str:
    """Keep only a short-lived nonce. A stale session write must never resurrect a preview."""
    now = timezone.now()
    nonce = uuid4()
    ManualDispatchPreview.objects.filter(expires_at__lte=now).delete()
    ManualDispatchPreview.objects.update_or_create(
        pk=key,
        defaults={"nonce": nonce, "expires_at": now + timedelta(seconds=EMAIL_PREVIEW_MAX_AGE_SECONDS)},
    )
    return signing.dumps({"digest": digest, "nonce": nonce.hex}, salt=EMAIL_PREVIEW_SIGNING_SALT)


def _consume_preview(request: HttpRequest, key: str, digest: str) -> str:
    """Only one concurrent request can delete the matching authorization."""
    error = (
        "Auswahl oder Inhalt wurde nach der Vorschau geändert oder die Vorschau ist abgelaufen. Bitte erneut prüfen."
    )
    tokens = request.POST.getlist("preview_token")
    if len(tokens) != 1:
        raise ValueError(error)
    try:
        signed = signing.loads(tokens[0], salt=EMAIL_PREVIEW_SIGNING_SALT, max_age=EMAIL_PREVIEW_MAX_AGE_SECONDS)
    except signing.BadSignature as exc:
        raise ValueError(error) from exc
    nonce = signed["nonce"]
    consumed, _ = ManualDispatchPreview.objects.filter(pk=key, nonce=nonce, expires_at__gt=timezone.now()).delete()
    if not consumed or not constant_time_compare(signed["digest"], digest):
        raise ValueError(error)
    return nonce


@sensitive_post_parameters("cloudflare_token", "password")
@admin_required
def email_settings(request):
    """Allow administrators to manage the encrypted global mail configuration."""
    configuration = EmailConfiguration.load()
    form = EmailConfigurationForm(
        request.POST or None,
        instance=configuration,
        initial={"test_recipient": request.user.email},
    )
    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action")
        if action == "test" and not form.cleaned_data["test_recipient"]:
            form.add_error("test_recipient", "Für die Test-E-Mail ist eine Empfängeradresse erforderlich.")
        elif action in {"save", "test"}:
            configuration = form.save(updated_by=request.user)
            if action == "test":
                audit_recipient = (
                    form.cleaned_data["test_recipient"].strip().casefold()
                    if configuration.provider == EmailConfiguration.Provider.SMTP
                    else ""
                )
                try:
                    send_configuration_test_email(configuration, form.cleaned_data["test_recipient"])
                except (EmailCredentialError, smtplib.SMTPException, OSError) as error:
                    error_code = (
                        getattr(error, "smtp_code", None) or getattr(error, "code", None) or type(error).__name__
                    )
                    EmailTestLog.objects.create(
                        requested_by=request.user,
                        recipient_email=audit_recipient,
                        status=EmailTestLog.Status.FAILED,
                        error_code=str(error_code)[:40],
                    )
                    form.add_error(
                        None,
                        "Die Test-E-Mail konnte nicht gesendet werden. Bitte Verbindungseinstellungen prüfen.",
                    )
                else:
                    EmailTestLog.objects.create(
                        requested_by=request.user,
                        recipient_email=audit_recipient,
                        status=EmailTestLog.Status.SUCCESS,
                    )
                    configuration.last_tested_at = timezone.now()
                    configuration.last_tested_by = request.user
                    configuration.save(update_fields=["last_tested_at", "last_tested_by", "updated_at"])
                    messages.success(
                        request,
                        "Cloudflare hat die Test-E-Mail angenommen."
                        if configuration.provider == EmailConfiguration.Provider.CLOUDFLARE
                        else "Die Test-E-Mail wurde gesendet.",
                    )
                    return redirect("email-settings")
            else:
                messages.success(request, "E-Mail-Einstellungen wurden gespeichert.")
                return redirect("email-settings")
    return render(
        request,
        "billing/email_settings.html",
        {
            "form": form,
            "configuration": configuration,
            "recent_batches": EmailBatch.objects.exclude(kind__in=PRIVATE_SYSTEM_EMAIL_KINDS)
            .select_related("camp", "created_by")
            .annotate(delivery_count=Count("deliveries"))[:20],
            "recent_test_logs": EmailTestLog.objects.select_related("requested_by")[:10],
        },
    )


@meal_manager_required
def information_email_compose(request, camp_id):
    """Preview and manually confirm one informational notification batch (E-Mail, Push, Kiosk)."""
    camp = get_object_or_404(Camp, pk=camp_id)
    can_view_profile_pii = is_admin(request.user)
    configuration = EmailConfiguration.load()
    key = _preview_key(request, f"information:{camp.pk}")
    form, action = _compose_form(
        request,
        InformationEmailForm,
        selection="participants",
        preview_key=key,
        camp=camp,
        include_email_addresses=can_view_profile_pii,
        initial={"subject": f"Information zu {camp.name} {camp.year}"},
    )
    context = {
        "camp": camp,
        "configuration": configuration,
        "form": form,
        "targets": form["participants"],
        "missing_participants": [person for person in form.people if not has_valid_recipient_email(person.email)],
        "announcements": camp.announcements.order_by("-created_at"),
        "can_view_profile_pii": can_view_profile_pii,
        "preview_token": "",
    }
    if form.is_valid():
        data = form.cleaned_data
        channels = data["channels"]
        selected_ids = data["participants"]
        wants_email = channels in {"email", "both"}
        wants_push = channels in {"push", "both"}
        try:
            recipients = resolve_information_recipients(camp=camp, participant_ids=selected_ids) if wants_email else []
            push_targets = (
                resolve_information_push_targets(camp=camp, participant_ids=selected_ids) if wants_push else []
            )
            mapping = information_recipient_mapping(recipients)
            selected = set(selected_ids)
            people = [person for person in form.people if str(person.pk) in selected]
            digest = _preview_digest(
                key=key,
                user_id=request.user.pk,
                camp=camp,
                form=form,
                recipients=mapping,
                people=[(person.pk, person.full_name) for person in people],
                devices=push_targets,
            )
            # A refused confirmation must not become usable again when a channel recovers.
            nonce = _consume_preview(request, key, digest) if action == "confirm" else None
            if wants_email and not configuration.enabled:
                raise ValueError("Der E-Mail-Versand ist in den Einstellungen deaktiviert.")
            if wants_email and not recipients:
                raise ValueError("Für die ausgewählten Teilnehmer wurde keine gültige E-Mail-Adresse gefunden.")
            if not recipients and not push_targets and not data["show_in_kiosk"]:
                raise ValueError(
                    "Kein aktives Gerät für die Auswahl. Bitte andere Personen oder einen anderen Kanal wählen."
                )
            if nonce is not None:
                batch, push_count = queue_information_notifications(
                    dispatch_id=nonce,
                    camp=camp,
                    participant_ids=selected_ids,
                    subject=data["subject"],
                    body=data["body"],
                    created_by=request.user,
                    expected_recipient_mapping=mapping if wants_email else None,
                    expected_push_targets=push_targets if wants_push else None,
                    show_in_kiosk=data["show_in_kiosk"],
                )
                effects = []
                if batch:
                    effects.append("1 E-Mail-Adresse" if len(recipients) == 1 else f"{len(recipients)} E-Mail-Adressen")
                if push_count:
                    effects.append("1 Gerät" if push_count == 1 else f"{push_count} Geräte")
                if effects:
                    messages.success(request, f"Versand vorgemerkt für {' und '.join(effects)}.")
                if data["show_in_kiosk"]:
                    messages.success(request, "Die Ankündigung ist im Kiosk für das gesamte Lager sichtbar.")
                if is_huebers(request.user):
                    return redirect("camp-meal-overview", camp_id=camp.pk)
                if batch and can_view_profile_pii:
                    return redirect("email-batch-detail", batch_id=batch.pk)
                return redirect("camp-detail", camp_id=camp.pk)

            devices = Counter(target.participant_id for target in push_targets)
            context.update(
                preview_token=_sign_preview(key, digest),
                preview=recipients if can_view_profile_pii else [{"names": r.names} for r in recipients],
                selected_count=len(people),
                channel_label=dict(form.CHANNEL_CHOICES)[channels],
                push_rows=[(person.full_name, devices[person.pk]) for person in people] if wants_push else [],
                push_count=len(push_targets),
                missing_selected=[person.full_name for person in people if not has_valid_recipient_email(person.email)],
            )
        except ValueError as error:
            form.add_error(None, str(error))
    return render(request, "billing/information_email_compose.html", context)


@editor_required
def announcement_edit(request, camp_id, announcement_id):
    """Edit title, body, or active status of a camp announcement."""
    camp = get_object_or_404(Camp, pk=camp_id)
    announcement = get_object_or_404(CampAnnouncement, pk=announcement_id, camp=camp)
    form = CampAnnouncementForm(request.POST or None, instance=announcement)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Ankündigung »{announcement.title}« wurde aktualisiert.")
        return redirect("information-email-compose", camp_id=camp.pk)
    return render(
        request,
        "billing/announcement_edit.html",
        {
            "camp": camp,
            "announcement": announcement,
            "form": form,
        },
    )


@editor_required
@require_POST
def announcement_delete(request, camp_id, announcement_id):
    """Delete a camp announcement."""
    camp = get_object_or_404(Camp, pk=camp_id)
    announcement = get_object_or_404(CampAnnouncement, pk=announcement_id, camp=camp)
    title = announcement.title
    announcement.delete()
    messages.success(request, f"Ankündigung »{title}« wurde gelöscht.")
    return redirect("information-email-compose", camp_id=camp.pk)


@admin_required
def settlement_email_compose(request, run_id):
    """Preview and manually confirm invoice PDFs from one immutable settlement run."""
    run = get_object_or_404(SettlementRun.objects.select_related("camp"), pk=run_id)
    configuration = EmailConfiguration.load()
    key = _preview_key(request, f"settlement:{run.pk}")
    form, action = _compose_form(
        request,
        SettlementEmailForm,
        selection="settlements",
        preview_key=key,
        run=run,
        initial={
            "subject": f"Abrechnung {run.camp.name} {run.camp.year} · V{run.version}",
            "body": "Im Anhang findest du deine Abrechnung.",
        },
    )
    context = {
        "camp": run.camp,
        "run": run,
        "configuration": configuration,
        "form": form,
        "targets": form["settlements"],
        "missing_snapshots": [s for s in form.snapshots if not has_valid_recipient_email(s.participant.email)],
        "preview_token": "",
    }
    if form.is_valid():
        data = form.cleaned_data
        try:
            recipients = resolve_settlement_recipients(run=run, settlement_ids=data["settlements"])
            mapping = settlement_recipient_mapping(recipients)
            digest = _preview_digest(key=key, user_id=request.user.pk, camp=run.camp, form=form, recipients=mapping)
            previously_sent = any(recipient.previously_sent for recipient in recipients)
            already_queued = any(recipient.already_queued for recipient in recipients)
            confirm_resend = request.POST.getlist("confirm_resend") == ["yes"]
            if action == "confirm" and previously_sent and not already_queued and not confirm_resend:
                raise ValueError("Bereits versendete Rechnungen müssen erneut bestätigt werden.")
            nonce = _consume_preview(request, key, digest) if action == "confirm" else None
            if not configuration.enabled:
                raise ValueError("Der E-Mail-Versand ist in den Einstellungen deaktiviert.")
            if nonce is not None:
                if already_queued:
                    raise ValueError("Mindestens eine Rechnung ist bereits zum Versand vorgemerkt.")
                batch = queue_settlement_email_batch(
                    run=run,
                    settlement_ids=data["settlements"],
                    subject=data["subject"],
                    body=data["body"],
                    created_by=request.user,
                    expected_recipient_mapping=mapping,
                    confirm_resend=confirm_resend,
                )
                count = len(recipients)
                summary = "1 Rechnung wurde" if count == 1 else f"{count} Rechnungen wurden"
                messages.success(request, f"{summary} zum Versand vorgemerkt.")
                return redirect("email-batch-detail", batch_id=batch.pk)

            context.update(
                preview_token=_sign_preview(key, digest),
                preview=recipients,
                selected_count=len(recipients),
                address_count=len({recipient.email for recipient in recipients}),
                has_previously_sent=previously_sent,
                has_already_queued=already_queued,
            )
        except ValueError as error:
            form.add_error(None, str(error))
    return render(request, "billing/settlement_email_compose.html", context)


@admin_required
def email_batch_detail(request, batch_id):
    """Show the recipient-level status of a manually confirmed batch."""
    batch = get_object_or_404(
        EmailBatch.objects.exclude(kind__in=PRIVATE_SYSTEM_EMAIL_KINDS).select_related("camp", "created_by"),
        pk=batch_id,
    )
    deliveries = (
        batch.deliveries.select_related("settlement", "settlement__run")
        .defer("attachment_content")
        .annotate(attachment_size=Length("attachment_content"))
    )
    counts = deliveries.aggregate(
        pending=Count("pk", filter=Q(status=EmailDelivery.Status.PENDING)),
        processing=Count("pk", filter=Q(status=EmailDelivery.Status.PROCESSING)),
        sent=Count("pk", filter=Q(status=EmailDelivery.Status.SENT)),
        failed=Count("pk", filter=Q(status=EmailDelivery.Status.FAILED)),
    )
    return render(
        request,
        "billing/email_batch_detail.html",
        {
            "batch": batch,
            "camp": batch.camp,
            "deliveries": deliveries,
            "counts": counts,
        },
    )


@admin_required
@require_POST
def email_delivery_retry(request, delivery_id):
    """Requeue one failed delivery after an explicit administrator action."""
    delivery = get_object_or_404(
        EmailDelivery.objects.exclude(batch__kind__in=PRIVATE_SYSTEM_EMAIL_KINDS).select_related("batch"),
        pk=delivery_id,
    )
    try:
        requeue_failed_email_delivery(delivery)
    except ValueError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Die fehlgeschlagene E-Mail wurde erneut eingeplant.")
    return redirect("email-batch-detail", batch_id=delivery.batch_id)
