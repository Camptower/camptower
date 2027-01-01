import logging
import uuid
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.contrib.messages.storage.base import Message
from django.core import signing
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, SuspiciousOperation, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Case, Count, Exists, F, IntegerField, OuterRef, Prefetch, Q, Value, When
from django.forms import BaseForm, CharField, HiddenInput
from django.forms import IntegerField as IntegerFormField
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.http.response import HttpResponseBase
from django.middleware.csrf import rotate_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.dateparse import parse_date
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST

from config.views import access_denied

from .attendance import (
    attendance_window,
    build_target_attendance_calendar,
    prepare_attendance_replacement_payload,
    target_attendance_records,
    target_stay_for,
)
from .consent_access_gate import consent_gate_transaction, participant_consent_is_pending
from .daily_settlement_backups import update_daily_backup_settings
from .deployment_updates import (
    UpdateAgentError,
    check_for_update,
    deployment_status,
    deployment_versions,
    install_update,
)
from .exporters import (
    PDF_PREVIEW_CONTENT_SECURITY_POLICY,
    camp_settlement_csv,
    camp_workbook_response,
    drink_entries_csv,
    participant_pdf_response,
    settlement_run_csv,
    settlement_run_workbook_response,
    settlement_snapshot_pdf_response,
)
from .feature_controls import (
    CAMP_FEATURE_GROUPS,
    CAMP_PREORDER_SWITCH_KEYS,
    CAMP_SWITCH_LABELS,
    FEATURE_LABELS,
    camp_switch_settings,
    feature_enabled,
    feature_states,
    suppress_disabled_camp_features,
)
from .forms import (
    CampFlatRateSettingsForm,
    CampForm,
    ChargeForm,
    CreditPayoutForm,
    CustomCostCenterForm,
    CustomTariffGroupForm,
    DailySettlementBackupSettingsForm,
    DailyShiftTemplateForm,
    ExpenseForm,
    FirstAdminSetupForm,
    KioskBookingLinkInviteForm,
    KioskFamilyMemberForm,
    KioskFamilyMemberPinForm,
    KioskLoginForm,
    KioskPinChangeForm,
    KioskSelfEnrollmentForm,
    ManualChargeForm,
    MealBookingForm,
    MealCutoffForm,
    MealPlanForm,
    MealStandardPricesForm,
    ParticipantFamilyMemberForm,
    ParticipantForm,
    ParticipantImportForm,
    ParticipantPinForm,
    ParticipantProfileForm,
    ParticipantRegistrationApprovalForm,
    PaymentForm,
    PriceRuleForm,
    QuickBookingForm,
    SharedExpenseApprovalForm,
    SharedExpenseRequestForm,
    ShiftAssignmentAddForm,
    ShiftAssignmentRemoveForm,
    ShiftForm,
    UserCreateForm,
    UserEditForm,
    UserPasswordResetForm,
)
from .importers import (
    ADMIN_ONLY_IMPORT_FIELDS,
    REQUIRED_PARTICIPANT_COLUMNS,
    ImportPreviewTokenError,
    decode_import_preview_token,
    describe_import,
    encode_import_preview_token,
    preview_participants,
    save_participants,
)
from .kiosk_access import (
    KIOSK_FAMILY_MEMBER_SESSION_KEY,
    KIOSK_MODE_SESSION_KEY,
    KIOSK_PARTICIPANT_SESSION_KEY,
    clear_kiosk_identity_session,
    kiosk_access_from_request,
)
from .kiosk_security import (
    KIOSK_PIN_FINGERPRINT_SESSION_KEY,
    clear_login_rate_limit,
    consume_kiosk_registration_attempt,
    is_login_locked_out,
    kiosk_client_key,
    kiosk_pin_fingerprint,
)
from .models import (
    AccountRecoveryToken,
    AttendanceDay,
    BookingAuditLog,
    Camp,
    CampFeatureOverride,
    Charge,
    CustomCostCenter,
    CustomTariffGroup,
    DailySettlementBackupLog,
    DailySettlementBackupSettings,
    DailyShiftTemplate,
    Expense,
    FirstAdminBootstrapLock,
    KioskActionAuditLog,
    MealBookingOverride,
    MealOrder,
    MealPlanEntry,
    MealSignup,
    Participant,
    ParticipantBookingLink,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    Payment,
    PaymentAuditLog,
    PriceRule,
    PushSubscription,
    RuntimeLimits,
    Settlement,
    SettlementRun,
    Shift,
    ShiftAssignment,
)
from .notifications import (
    notify_booking_link,
    notify_expense_submitted,
    notify_kiosk_partner_action,
    notify_linked_booking,
    notify_participant_registration_submitted,
    notify_shift_exchange,
)
from .passkey_security import finish_challenge_session
from .permissions import (
    ADMIN_GROUP,
    EDITOR_GROUP,
    HUEBERS_GROUP,
    admin_required,
    editor_required,
    is_admin,
    is_editor,
    meal_manager_required,
    superuser_required,
)
from .pwa_views import pwa_template_context
from .receipt_storage import ReceiptDecryptionError
from .recovery_tokens import has_usable_recovery_credential, revoke_owner_recovery_push_subscriptions
from .roles import (
    ROLE_ADMIN,
    ROLE_EDITOR,
    ROLE_HUEBERS,
    active_admin_count,
    bootstrap_default_roles,
    set_user_role,
    user_role,
)
from .runtime_limits import environment_limits, save_limits, validated_values
from .services import (
    ExpensePendingRequestLimitExceeded,
    ExpenseReceiptQuotaExceeded,
    ExpenseReceiptStorageError,
    ParticipantRegistrationConflict,
    add_shift_assignment,
    admin_interface_contacts,
    assign_custom_tariff_group,
    booking_restore_snapshot,
    calculate_camp_settlements,
    calculate_meal_overview,
    calculate_participant_settlement,
    calculate_position_report,
    camp_meal_dates,
    charge_audit_snapshot,
    create_booking_audit_log,
    create_booking_delete_audit_log,
    create_credit_payout,
    create_custom_cost_center,
    create_custom_tariff_group,
    create_kiosk_action_audit_log,
    create_manual_charge,
    create_participant_entry,
    create_payment_delete_audit_log,
    create_settlement_run,
    generate_shifts_from_templates,
    get_cost_center_evaluation,
    is_meal_change_locked,
    kiosk_charge_audit_snapshot,
    kiosk_meal_signup_audit_snapshot,
    lock_camp_price_rules_for_update,
    locked_pending_participant_registration,
    meal_booking_state,
    meal_change_lock_message,
    meal_order_for_date,
    next_catering_order_date,
    participant_kiosk_summaries,
    participant_kiosk_summary,
    payment_audit_snapshot,
    preload_meal_booking_state_inputs,
    remove_shift_assignment,
    replace_attendance_days,
    resolve_meal_price_rule,
    resolve_quick_booking_price_rule,
    restore_booking_from_audit_log,
    restore_payment_from_audit_log,
    save_expense,
    set_custom_cost_center_active,
    set_custom_tariff_group_active,
    set_tariff_mode,
    sync_meal_signup_charges_for_camp,
    update_shift_capacity,
)
from .templatetags.billing_format import money_eur

logger = logging.getLogger(__name__)
User = get_user_model()

RECEIPT_PREVIEW_EXTENSIONS = {
    ".pdf": "pdf",
    ".heic": "image",
    ".jpeg": "image",
    ".jpg": "image",
    ".png": "image",
}


def _annotate_receipt_preview(expenses):
    """Attach trusted preview metadata and fail closed for missing receipt files."""
    annotated_expenses = list(expenses)
    receipt_locations = {}
    for expense in annotated_expenses:
        receipt_name = expense.receipt.name if expense.receipt else ""
        if receipt_name:
            receipt_location = Path(receipt_name).parent.as_posix()
            receipt_locations.setdefault(receipt_location, set()).add(receipt_name)

    available_receipts = set()
    if receipt_locations:
        storage = next(expense.receipt.storage for expense in annotated_expenses if expense.receipt)
        for receipt_location in receipt_locations:
            try:
                _, filenames = storage.listdir(receipt_location)
            except (NotImplementedError, OSError):
                continue
            prefix = "" if receipt_location == "." else f"{receipt_location}/"
            available_receipts.update(f"{prefix}{filename}" for filename in filenames)

    for expense in annotated_expenses:
        receipt_name = expense.receipt.name if expense.receipt else ""
        expense.receipt_preview_kind = RECEIPT_PREVIEW_EXTENSIONS.get(Path(receipt_name).suffix.lower(), "")
        expense.receipt_preview_alt = expense.description or "Beleg"
        expense.receipt_storage_available = receipt_name in available_receipts
    return annotated_expenses


PRE_CAMP_KIOSK_ACTIONS = frozenset(
    {
        "family_member_create",
        "family_member_deactivate",
        "family_member_pin_set",
        "pin_change",
    }
)


def _pre_camp_meal_booking_allowed(camp: Camp, meal: str) -> bool:
    """Return whether an administrator released this meal for pre-camp booking."""
    if meal == MealSignup.Meal.BREAKFAST:
        return camp.allow_breakfast_prebooking_before_camp
    if meal == MealSignup.Meal.DINNER:
        return camp.allow_dinner_prebooking_before_camp
    return False


def _kiosk_meal_retraction_allowed(camp: Camp, meal: str) -> bool:
    """Preserve phase restrictions; permit pre-camp breakfast only if released."""
    if camp.is_post_camp():
        return False
    if camp.is_pre_camp():
        return meal == MealSignup.Meal.BREAKFAST and _pre_camp_meal_booking_allowed(camp, meal)
    return True


@admin_required
@require_GET
def preorder_settings(request: HttpRequest) -> HttpResponse:
    """Old bookmarks lead to camp selection. Never infer a write target."""
    return redirect("camp-list")


@admin_required
@require_GET
def camp_preorders(request: HttpRequest, camp_id: int) -> HttpResponse:
    camp = get_object_or_404(Camp, pk=camp_id)
    switches = camp_switch_settings(camp)
    return render(
        request,
        "billing/preorder_settings.html",
        {
            "camp": camp,
            "camp_switches": {key: switches[key] for key in CAMP_PREORDER_SWITCH_KEYS},
            "preorder_switches": [switches[key] for key in CAMP_PREORDER_SWITCH_KEYS],
        },
    )


POST_CAMP_KIOSK_ACTIONS = frozenset({"pin_change", "donate"})
GUARDIAN_ONLY_KIOSK_ACTIONS = frozenset(
    {
        "family_member_create",
        "family_member_deactivate",
        "family_member_pin_set",
        "update_attendance_dates",
    }
)
KIOSK_QUICK_BOOKING_CANCEL_WINDOW = timedelta(minutes=15)
KIOSK_QUICK_CONFIRMATION_SIGNING_SALT = "billing.kiosk-quick-confirmation.v1"
KIOSK_QUICK_CONFIRMATION_MAX_AGE_SECONDS = 10 * 60
KIOSK_QUICK_BOOKING_TOKEN_SIGNING_SALT = "billing.kiosk-quick-booking.v1"
KIOSK_QUICK_BOOKING_TOKEN_MAX_AGE_SECONDS = 10 * 60
KIOSK_MEAL_RETRACTION_SIGNING_SALT = "billing.kiosk-meal-retraction.v1"
KIOSK_MEAL_RETRACTION_MAX_AGE_SECONDS = 10 * 60
KIOSK_CHECKIN_STATE_SIGNING_SALT = "billing.kiosk-checkin-state.v1"
KIOSK_CHECKIN_STATE_MAX_AGE_SECONDS = 10 * 60
_ATTENDANCE_PREFETCH_ATTRIBUTE = "prefetched_attendance_days"
_KIOSK_FAMILY_ATTENDANCE_PREFETCH_ATTRIBUTE = "prefetched_kiosk_family_attendance_days"


def _positive_int_or_none(value: Any) -> int | None:
    """Return a positive integer for an untrusted form value, otherwise ``None``."""
    try:
        parsed_value = int(value)
    except (TypeError, ValueError):
        return None
    return parsed_value if parsed_value > 0 else None


def _kiosk_quick_confirmation_payload(
    *,
    participant: Participant,
    selected_rule: PriceRule,
    quantity: int,
    occurred_on: date,
    target_ids: list[str],
    resolved_bookings: list[
        tuple[
            Participant | ParticipantFamilyMember,
            Participant,
            ParticipantFamilyMember | None,
            PriceRule,
        ]
    ],
) -> dict[str, object]:
    """Return the exact JSON-safe charge set shown in a quick-booking preview."""
    return {
        "participant_id": participant.pk,
        "camp_id": participant.camp_id,
        "selected_price_rule_id": selected_rule.pk,
        "quantity": quantity,
        "occurred_on": occurred_on.isoformat(),
        "bookings": [
            {
                "target_token": target_id,
                "charge_participant_id": charge_participant.pk,
                "family_member_id": target_family_member.pk if target_family_member is not None else None,
                "effective_price_rule_id": effective_rule.pk,
                "effective_price_rule_name": effective_rule.name,
                "kind": effective_rule.kind,
                "unit_price": str(effective_rule.unit_price),
                "foerdersatz": str(effective_rule.foerdersatz),
            }
            for target_id, (_, charge_participant, target_family_member, effective_rule) in zip(
                target_ids,
                resolved_bookings,
                strict=True,
            )
        ],
    }


def _kiosk_price_rule_state(price_rule: PriceRule) -> tuple[object, ...]:
    """Return all mutable rule fields that can affect a kiosk booking."""
    return (
        price_rule.pk,
        price_rule.camp_id,
        price_rule.kind,
        price_rule.name,
        price_rule.unit_price,
        price_rule.foerdersatz,
        price_rule.meal_type,
        price_rule.meal_date,
        price_rule.applies_to_children,
        price_rule.applies_to_adults,
        price_rule.applies_to_companions,
        price_rule.is_default,
        price_rule.is_archived,
    )


def _lock_kiosk_price_rules(camp: Camp) -> dict[int, PriceRule]:
    """Lock every camp price rule so effective-rule resolution cannot race an edit."""
    return {
        price_rule.pk: price_rule
        for price_rule in PriceRule.objects.select_for_update(of=("self",)).filter(camp=camp).order_by("pk")
    }


def _revalidate_locked_meal_price_rule(
    *,
    locked_price_rules: dict[int, PriceRule],
    submitted_price_rule: PriceRule,
    camp: Camp,
    meal: str,
    meal_date: date,
    is_child: bool,
    is_companion: bool,
) -> PriceRule:
    """Return the locked meal rule only if it still matches the submitted snapshot."""
    current_price_rule = resolve_meal_price_rule(
        camp,
        meal,
        meal_date,
        is_child=is_child,
        is_companion=is_companion,
    )
    locked_price_rule = locked_price_rules.get(current_price_rule.pk) if current_price_rule is not None else None
    if locked_price_rule is None or _kiosk_price_rule_state(locked_price_rule) != _kiosk_price_rule_state(
        submitted_price_rule
    ):
        raise PermissionDenied("Die Preisregel wurde zwischenzeitlich geändert.")
    return locked_price_rule


def _sign_kiosk_quick_confirmation(payload: dict[str, object]) -> str:
    """Sign a timestamped quick-booking preview with a fresh one-time nonce."""
    signed_payload = {
        **payload,
        "nonce": str(uuid.uuid4()),
    }
    return signing.dumps(
        signed_payload,
        salt=KIOSK_QUICK_CONFIRMATION_SIGNING_SALT,
        compress=True,
    )


def _kiosk_quick_confirmation_nonce(token: str, payload: dict[str, object]) -> uuid.UUID | None:
    """Return the nonce when a non-expired token exactly matches the current charge set."""
    try:
        signed_payload = signing.loads(
            token,
            salt=KIOSK_QUICK_CONFIRMATION_SIGNING_SALT,
            max_age=KIOSK_QUICK_CONFIRMATION_MAX_AGE_SECONDS,
        )
    except signing.BadSignature:
        return None
    if not isinstance(signed_payload, dict):
        return None
    nonce = signed_payload.pop("nonce", None)
    if signed_payload != payload or not isinstance(nonce, str):
        return None
    try:
        return uuid.UUID(nonce)
    except ValueError:
        return None


def _sign_kiosk_quick_booking_token(participant: Participant) -> str:
    """Sign a one-time submission marker; booking fields are validated separately."""
    return signing.dumps(
        {
            "participant_id": participant.pk,
            "camp_id": participant.camp_id,
            "nonce": str(uuid.uuid4()),
        },
        salt=KIOSK_QUICK_BOOKING_TOKEN_SIGNING_SALT,
        compress=True,
    )


def _kiosk_quick_booking_nonce(token: str, participant: Participant) -> uuid.UUID | None:
    """Return a participant/camp-bound marker without trusting submitted booking fields."""
    try:
        payload = signing.loads(
            token,
            salt=KIOSK_QUICK_BOOKING_TOKEN_SIGNING_SALT,
            max_age=KIOSK_QUICK_BOOKING_TOKEN_MAX_AGE_SECONDS,
        )
    except signing.BadSignature:
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("participant_id") != participant.pk or payload.get("camp_id") != participant.camp_id:
        return None
    try:
        return uuid.UUID(payload["nonce"])
    except (KeyError, TypeError, ValueError):
        return None


def _kiosk_meal_retraction_payload(
    participant: Participant,
    signup: MealSignup,
) -> dict[str, object]:
    """Return the JSON-safe meal state covered by a partner retraction confirmation."""
    charge = signup.charge
    return {
        "participant_id": participant.pk,
        "camp_id": participant.camp_id,
        "signup_id": signup.pk,
        "target_participant_id": signup.participant_id,
        "family_member_id": signup.family_member_id,
        "meal_date": signup.meal_date.isoformat(),
        "meal": signup.meal,
        "variant": signup.variant,
        "status": signup.status,
        "retraction_version": signup.retraction_version,
        "charge": (
            None
            if charge is None
            else {
                "id": charge.pk,
                "owner_participant_id": charge.participant_id,
                "quantity": str(charge.quantity),
                "unit_price": str(charge.unit_price),
                "foerdersatz": str(charge.foerdersatz),
                "deleted_at": charge.deleted_at.isoformat() if charge.deleted_at is not None else None,
            }
        ),
    }


def _sign_kiosk_meal_retraction(participant: Participant, signup: MealSignup) -> str:
    """Sign the exact partner meal state shown in a retraction dialog."""
    return signing.dumps(
        _kiosk_meal_retraction_payload(participant, signup),
        salt=KIOSK_MEAL_RETRACTION_SIGNING_SALT,
        compress=True,
    )


def _matches_kiosk_meal_retraction(token: str, participant: Participant, signup: MealSignup) -> bool:
    """Return whether a non-expired token matches the current partner meal state."""
    try:
        signed_payload = signing.loads(
            token,
            salt=KIOSK_MEAL_RETRACTION_SIGNING_SALT,
            max_age=KIOSK_MEAL_RETRACTION_MAX_AGE_SECONDS,
        )
    except signing.BadSignature:
        return False
    return signed_payload == _kiosk_meal_retraction_payload(participant, signup)


def _kiosk_checkin_state_payload(
    participant: Participant,
    target_token: str,
    target: Participant | ParticipantFamilyMember,
) -> dict[str, object]:
    """Return the signed original attendance state rendered for one check-in row."""
    return {
        "participant_id": participant.pk,
        "camp_id": participant.camp_id,
        "target_token": target_token,
        "arrival_date": target.arrival_date.isoformat() if target.arrival_date else None,
        "departure_date": target.departure_date.isoformat() if target.departure_date else None,
        "attendance_fingerprint": _kiosk_attendance_fingerprint(target),
    }


def _kiosk_attendance_fingerprint(target: Participant | ParticipantFamilyMember) -> str:
    """HMAC the attendance state for optimistic locking without exposing comments."""
    state = [str(target.attendance_tracking_enabled)]
    for record in target_attendance_records(target):
        state.append(f"{record.date.isoformat()}:{record.is_present}:{record.comment}")
    return salted_hmac("billing.kiosk-checkin-attendance-fingerprint", "|".join(state), algorithm="sha256").hexdigest()


def _sign_kiosk_checkin_state(
    participant: Participant,
    target_token: str,
    target: Participant | ParticipantFamilyMember,
) -> str:
    """Sign a check-in row's original state for optimistic concurrency checks."""
    return signing.dumps(
        _kiosk_checkin_state_payload(participant, target_token, target),
        salt=KIOSK_CHECKIN_STATE_SIGNING_SALT,
        compress=True,
    )


def _kiosk_checkin_original_state(
    token: str,
    participant: Participant,
    target_token: str,
) -> tuple[date | None, date | None, str] | None:
    """Return signed original dates when token identity and values are valid."""
    try:
        payload = signing.loads(
            token,
            salt=KIOSK_CHECKIN_STATE_SIGNING_SALT,
            max_age=KIOSK_CHECKIN_STATE_MAX_AGE_SECONDS,
        )
    except signing.BadSignature:
        return None
    if not isinstance(payload, dict) or set(payload) != {
        "participant_id",
        "camp_id",
        "target_token",
        "arrival_date",
        "departure_date",
        "attendance_fingerprint",
    }:
        return None
    if (
        payload["participant_id"] != participant.pk
        or payload["camp_id"] != participant.camp_id
        or payload["target_token"] != target_token
    ):
        return None

    if not isinstance(payload["attendance_fingerprint"], str):
        return None
    parsed_dates: list[date | None] = []
    for field_name in ("arrival_date", "departure_date"):
        raw_value = payload[field_name]
        if raw_value is None:
            parsed_dates.append(None)
            continue
        if not isinstance(raw_value, str):
            return None
        parsed_value = parse_date(raw_value)
        if parsed_value is None:
            return None
        parsed_dates.append(parsed_value)
    return parsed_dates[0], parsed_dates[1], payload["attendance_fingerprint"]


def kiosk_root(_request: HttpRequest) -> HttpResponse:
    """Redirect the public root to the private-device kiosk."""
    return redirect("kiosk-home")


def _kiosk_route(kiosk_mode: str, page: str) -> str:
    """Return the named route for a kiosk page in the active device mode."""
    prefix = "central-kiosk" if kiosk_mode == "central" else "kiosk"
    return f"{prefix}-{page}"


def _pre_camp_kiosk_operation_redirect(
    request: HttpRequest, participant: Participant, kiosk_mode: str
) -> HttpResponse | None:
    """Redirect pre-camp participants away from operational kiosk pages."""
    if not participant.camp.is_pre_camp():
        return None
    messages.error(request, "Diese Funktion ist erst ab Lagerbeginn verfügbar.")
    return redirect(_kiosk_route(kiosk_mode, "home"))


def _post_camp_kiosk_operation_redirect(
    request: HttpRequest, participant: Participant, kiosk_mode: str
) -> HttpResponse | None:
    """Redirect post-camp participants away from mutating kiosk pages."""
    if not participant.camp.is_post_camp():
        return None
    messages.error(request, "Das Lager ist beendet. Änderungen sind nicht mehr möglich.")
    return redirect(_kiosk_route(kiosk_mode, "home"))


def _kiosk_operation_redirect(request: HttpRequest, participant: Participant, kiosk_mode: str) -> HttpResponse | None:
    """Redirect outside the camp's operational phase."""
    return _pre_camp_kiosk_operation_redirect(request, participant, kiosk_mode) or _post_camp_kiosk_operation_redirect(
        request, participant, kiosk_mode
    )


def _clear_kiosk_session(request: HttpRequest) -> None:
    """Remove every participant identity and setup value from a kiosk session."""
    clear_kiosk_identity_session(request)
    request.session.pop(KIOSK_PIN_FINGERPRINT_SESSION_KEY, None)


def _activate_kiosk_mode(request: HttpRequest, kiosk_mode: str) -> None:
    """Bind the session to a route-enforced kiosk mode and isolate identities."""
    previous_mode = request.session.get(KIOSK_MODE_SESSION_KEY)
    if previous_mode and previous_mode != kiosk_mode:
        _clear_kiosk_session(request)
    request.session[KIOSK_MODE_SESSION_KEY] = kiosk_mode
    if kiosk_mode == "central":
        request.session.set_expiry(120)


def _kiosk_context(kiosk_mode: str, *, camp: Camp | None = None) -> dict[str, Any]:
    """Return shared routing, session, and PWA context for kiosk templates."""
    central = kiosk_mode == "central"
    return {
        "kiosk_mode": kiosk_mode,
        "kiosk_features": feature_states(camp) if camp is not None else {},
        "is_pre_camp": camp is not None and camp.is_pre_camp(),
        "is_post_camp": camp is not None and camp.is_post_camp(),
        "kiosk_autologout": central,
        "kiosk_urls": {
            "home": reverse(_kiosk_route(kiosk_mode, "home")),
            "login": reverse(_kiosk_route(kiosk_mode, "login")),
            "logout": reverse(_kiosk_route(kiosk_mode, "logout")),
            "consent": reverse(_kiosk_route(kiosk_mode, "consent")),
            "consent_settings": reverse(_kiosk_route(kiosk_mode, "consent-settings")),
            "partner_activity": reverse(_kiosk_route(kiosk_mode, "partner-activity")),
            "shifts": reverse(_kiosk_route(kiosk_mode, "shifts")),
            "shared_expense_request": reverse(_kiosk_route(kiosk_mode, "shared-expense-request")),
        },
        **pwa_template_context("central" if central else "kiosk"),
    }


def kiosk_denial_context(request: HttpRequest, mode: str, *, stale_form: bool) -> dict[str, Any]:
    """Keep the kiosk return path without rearming a stale tab for a new identity."""
    context = _kiosk_context(mode)
    access = getattr(request, "kiosk_access", None) or kiosk_access_from_request(request)
    participant = (
        _kiosk_participant(request) if access and request.session.get(KIOSK_MODE_SESSION_KEY) == mode else None
    )
    signed_in = access is not None and participant is not None and participant.camp_id == access.camp_id
    context.update(
        error_base="billing/kiosk_base.html",
        kiosk_signed_in=signed_in,
        kiosk_autologout=signed_in and mode == "central" and not stale_form,
    )
    return context


def _feature_denied(camp: Camp, feature_id: str) -> str | None:
    if feature_enabled(camp, feature_id):
        return None
    return "Diese Funktion ist für dieses Lager nicht freigegeben."


def _notify_shift_exchange_by_id(
    assignment_id: int,
    event: str,
    actor_id: int,
    previous_participant_id: int | None = None,
    previous_family_member_id: int | None = None,
) -> None:
    """Load committed shift records and enqueue an exchange notification."""
    previous_participant = (
        Participant.objects.get(pk=previous_participant_id) if previous_participant_id is not None else None
    )
    previous_family_member = (
        ParticipantFamilyMember.objects.get(pk=previous_family_member_id)
        if previous_family_member_id is not None
        else None
    )
    notify_shift_exchange(
        ShiftAssignment.objects.select_related("shift", "shift__camp", "family_member").get(pk=assignment_id),
        event=event,
        actor=Participant.objects.get(pk=actor_id),
        previous_participant=previous_participant,
        previous_family_member=previous_family_member,
    )


def _notify_participant_registration_submitted_by_id(participant_id: int) -> None:
    """Load a committed kiosk registration before queuing administrative notifications."""
    notify_participant_registration_submitted(Participant.objects.select_related("camp").get(pk=participant_id))


def _kiosk_shift_redirect(request: HttpRequest, kiosk_mode: str):
    """Redirect to the shift page while retaining its active filters."""
    filters = {key: request.POST.get(key, "").strip() for key in ("date", "name") if request.POST.get(key, "").strip()}
    query = urlencode(filters)
    target = reverse(_kiosk_route(kiosk_mode, "shifts"))
    return redirect(f"{target}?{query}" if query else target)


def _lock_kiosk_shift_identity(
    participant: Participant,
    family_member: ParticipantFamilyMember | None,
) -> tuple[Participant, ParticipantFamilyMember | None] | None:
    """Lock and revalidate the camp feature and identity for one shift mutation."""
    locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(pk=participant.camp_id)
    if not feature_enabled(locked_camp, "shifts"):
        raise PermissionDenied("Diese Funktion ist für dieses Lager nicht freigegeben.")
    locked_participant = (
        Participant.objects.select_for_update()
        .select_related("camp")
        .filter(pk=participant.pk, camp=locked_camp, camp__is_active=True, archived_at__isnull=True)
        .first()
    )
    if locked_participant is None:
        return None
    if family_member is None:
        return locked_participant, None
    locked_family_member = (
        ParticipantFamilyMember.objects.select_for_update()
        .filter(
            pk=family_member.pk,
            guardian=locked_participant,
            role=ParticipantFamilyMember.Role.COMPANION,
            is_active=True,
        )
        .first()
    )
    if locked_family_member is None:
        return None
    return locked_participant, locked_family_member


def _book_open_kiosk_shifts(
    participant: Participant,
    shift_ids: list[int],
    today: date,
    family_member: ParticipantFamilyMember | None = None,
) -> tuple[list[Shift], str | None]:
    """Book several open shifts atomically after locking their capacity rows."""
    with transaction.atomic():
        locked_identity = _lock_kiosk_shift_identity(participant, family_member)
        if locked_identity is None:
            return [], "Die Begleitung ist nicht mehr für dieses Konto verfügbar."
        participant, family_member = locked_identity
        locked_shifts = list(
            Shift.objects.select_for_update().filter(pk__in=shift_ids, camp=participant.camp).order_by("pk")
        )
        if len(locked_shifts) != len(shift_ids):
            return [], "Mindestens ein ausgewählter Dienst ist nicht verfügbar. Es wurde nichts gebucht."

        assignments = list(
            ShiftAssignment.objects.filter(shift_id__in=shift_ids).values(
                "shift_id", "participant_id", "family_member_id", "offered_for_exchange"
            )
        )
        assignments_by_shift: dict[int, list[Any]] = {shift.pk: [] for shift in locked_shifts}
        for assignment in assignments:
            assignments_by_shift[assignment["shift_id"]].append(assignment)

        for shift in locked_shifts:
            shift_assignments = assignments_by_shift[shift.pk]
            if shift.date < today:
                return [], "Ein ausgewählter Dienst liegt in der Vergangenheit. Es wurde nichts gebucht."
            if any(
                item["participant_id"] == participant.pk
                and item["family_member_id"] == getattr(family_member, "pk", None)
                for item in shift_assignments
            ):
                return (
                    [],
                    "Du bist für mindestens einen ausgewählten Dienst bereits eingetragen. Es wurde nichts gebucht.",
                )
            if any(item["offered_for_exchange"] for item in shift_assignments):
                return [], "Mindestens ein ausgewählter Dienst ist aktuell ein Tauschangebot. Es wurde nichts gebucht."
            if len(shift_assignments) >= shift.required_slots:
                return [], "Mindestens ein ausgewählter Dienst ist inzwischen voll. Es wurde nichts gebucht."

        ShiftAssignment.objects.bulk_create(
            [
                ShiftAssignment(shift=shift, participant=participant, family_member=family_member)
                for shift in locked_shifts
            ]
        )
        return locked_shifts, None


@superuser_required
def deployment_update(request: HttpRequest) -> HttpResponse:
    """Show image metadata and the latest deployment-agent state."""
    status: dict[str, Any] | None = None
    version_catalog: dict[str, Any] = {"versions": []}
    changelog: Any = []
    candidate_matches_selection = False
    agent_error = ""
    try:
        status = deployment_status()
    except UpdateAgentError as error:
        agent_error = str(error)
    else:
        selected = request.GET.get("version", "")
        if not selected:
            candidate_id = status.get("candidate_id")
            persisted_selection = status.get("selected_catalog_id")
            if (
                status.get("phase") == "checked"
                and status.get("update_available")
                and isinstance(candidate_id, str)
                and candidate_id
                and isinstance(persisted_selection, str)
                and persisted_selection
                and len(persisted_selection) <= 160
            ):
                selected = persisted_selection
        if len(selected) > 160:
            selected = ""
        changelog = status.get("changelog") or []
        try:
            version_catalog = deployment_versions(selected)
        except UpdateAgentError as error:
            agent_error = str(error)
        else:
            selected_details = version_catalog.get("selected")
            selected_changelog = selected_details.get("changelog") if isinstance(selected_details, dict) else None
            changelog = selected_changelog or changelog
            selected_catalog_id = selected_details.get("catalog_id") if isinstance(selected_details, dict) else None
            candidate_matches_selection = bool(
                status.get("update_available")
                and isinstance(selected_catalog_id, str)
                and selected_catalog_id == status.get("selected_catalog_id")
            )
    current = {
        "version": settings.APP_VERSION,
        "revision": settings.APP_REVISION,
        "build_date": settings.APP_BUILD_DATE,
        "change": settings.APP_CHANGE,
    }
    backup_settings = DailySettlementBackupSettings.load()
    backup_form = DailySettlementBackupSettingsForm(instance=backup_settings)
    latest_backup_log = (
        DailySettlementBackupLog.objects.select_related("camp", "settlement_run")
        .order_by("-run_date", "-created_at")
        .first()
    )
    return render(
        request,
        "billing/deployment_update.html",
        {
            "deployment_status": status,
            "version_catalog": version_catalog,
            "changelog": changelog,
            "candidate_matches_selection": candidate_matches_selection,
            "agent_error": agent_error,
            "current": current,
            "daily_backup_form": backup_form,
            "latest_backup_log": latest_backup_log,
        },
    )


@superuser_required
@require_GET
def deployment_update_status_json(request: HttpRequest) -> JsonResponse:
    """Return live deployment status as JSON for asynchronous UI polling."""
    try:
        status = deployment_status()
    except UpdateAgentError as error:
        error_message = (
            error.args[0] if error.args and isinstance(error.args[0], str) else "Der Update-Agent ist nicht verfügbar."
        )
        status_code = 502 if error.public_code == "invalid_registry_metadata" else 503
        return JsonResponse({"active": False, "phase": "error", "error": error_message}, status=status_code)
    polling_fields = ("phase", "message", "error", "rollback_error", "backup")
    return JsonResponse({key: status[key] for key in polling_fields if key in status})


@superuser_required
@require_POST
def deployment_update_check(request: HttpRequest) -> HttpResponse:
    """Pull the configured latest image and compare it with the running image."""
    try:
        result = check_for_update(request.POST.get("catalog_id", ""))
    except UpdateAgentError as error:
        messages.error(request, str(error))
    else:
        if result.get("update_available"):
            messages.success(request, "Ein neues Container-Image ist verfügbar.")
        else:
            messages.info(request, "Die Anwendung verwendet bereits das neueste Image.")
    return redirect("deployment-update")


@superuser_required
@require_POST
def deployment_update_install(request: HttpRequest) -> HttpResponse:
    """Ask the isolated agent to install the latest image asynchronously."""
    try:
        candidate_id = request.POST.get("candidate_id", "")
        if request.POST.get("risk_acknowledged") == "on":
            install_update(candidate_id, risk_acknowledged=True)
        else:
            install_update(candidate_id)
    except UpdateAgentError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Update gestartet. Die Anwendung wird in Kürze neu gestartet.")
    return redirect("deployment-update")


@superuser_required
@require_POST
def deployment_daily_backup_settings(request: HttpRequest) -> HttpResponse:
    """Persist the daily settlement backup schedule from the Updates page."""
    backup_settings = DailySettlementBackupSettings.load()
    form = DailySettlementBackupSettingsForm(request.POST, instance=backup_settings)
    if form.is_valid():
        update_daily_backup_settings(
            enabled=form.cleaned_data["enabled"],
            run_time=form.cleaned_data["run_time"],
        )
        messages.success(request, "Tägliche Abrechnungs-Backups wurden gespeichert.")
    else:
        messages.error(request, "Die Backup-Einstellungen konnten nicht gespeichert werden.")
    return redirect("deployment-update")


class FirstLaunchLoginView(LoginView):
    def dispatch(self, request, *args, **kwargs):
        if FirstAdminSetupForm.enabled() and not _setup_complete():
            return redirect("setup")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form: AuthenticationForm) -> HttpResponse:
        """Restore the session policy after a successful password fallback."""
        response = super().form_valid(form)
        finish_challenge_session(self.request.session)
        return response


def _setup_complete() -> bool:
    """Keep enrollment closed even if the last account is subsequently removed."""
    return User.objects.exists() or RuntimeLimits.objects.exists()


@never_cache
@sensitive_post_parameters()
def setup_first_admin(request):
    if _setup_complete():
        return redirect("camp-list" if request.user.is_authenticated else "login")

    if not FirstAdminSetupForm.enabled():
        return access_denied(request, detail="Die Ersteinrichtung im Browser ist deaktiviert.")

    form = FirstAdminSetupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        allowed = {*form.fields, "csrfmiddlewaretoken"}
        if request.FILES or any(key not in allowed or len(request.POST.getlist(key)) != 1 for key in request.POST):
            form.add_error(None, "Das Formular enthält unbekannte oder doppelte Felder.")
        try:
            defaults = validated_values(environment_limits())
        except ValueError:
            form.add_error(None, "Die Betriebsgrenzen müssen vor der Einrichtung korrigiert werden.")
        if form.errors:
            return render(request, "billing/setup.html", {"form": form})
        user = None
        with transaction.atomic():
            FirstAdminBootstrapLock.objects.select_for_update().get_or_create(pk=1)
            if _setup_complete():
                form.add_error(None, "Die Ersteinrichtung wurde bereits abgeschlossen.")
            else:
                admin_group, _editor_group, _huebers_group = bootstrap_default_roles()
                user = form.save()
                user.groups.add(admin_group)
                save_limits(values=defaults, actor_id=user.pk, source="setup", expected_revision=0)
        if user is not None:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Erster Admin-Benutzer wurde angelegt.")
            return redirect("camp-list")

    return render(request, "billing/setup.html", {"form": form})


def _is_application_admin_account(user: Any) -> bool:
    return user.is_superuser or user_role(user) == ROLE_ADMIN


def _require_superuser_for_superuser_account(request: HttpRequest, managed_user: Any) -> None:
    """Reject delegated administration of an existing superuser account."""
    if managed_user.is_superuser and not request.user.is_superuser:
        raise PermissionDenied


def _would_remove_last_active_admin(
    user: Any,
    *,
    was_active: bool,
    was_admin: bool,
    new_role: str,
    is_active: bool,
) -> bool:
    if not was_active or not was_admin:
        return False
    if is_active and new_role == ROLE_ADMIN:
        return False
    return active_admin_count(User, exclude_user=user) == 0


@admin_required
def user_list(request: HttpRequest) -> HttpResponse:
    """Render the application user management overview."""
    users = User.objects.select_related("profile").prefetch_related("groups").order_by("username")
    user_rows = []
    for managed_user in users:
        group_names = {group.name for group in managed_user.groups.all()}
        if managed_user.is_superuser or ADMIN_GROUP in group_names:
            role = ROLE_ADMIN
        elif HUEBERS_GROUP in group_names:
            role = ROLE_HUEBERS
        elif EDITOR_GROUP in group_names:
            role = ROLE_EDITOR
        else:
            role = ROLE_EDITOR
        try:
            phone = managed_user.profile.phone
        except ObjectDoesNotExist:
            phone = ""
        is_locked = is_login_locked_out(managed_user.username)
        user_rows.append({"user": managed_user, "role": role, "phone": phone, "is_locked_out": is_locked})
    return render(request, "billing/user_list.html", {"user_rows": user_rows})


@admin_required
@require_POST
def user_unlock(request: HttpRequest, user_id: int) -> HttpResponse:
    """Reset failed login attempt rate limits for an application user."""
    managed_user = get_object_or_404(User, pk=user_id)
    _require_superuser_for_superuser_account(request, managed_user)
    clear_login_rate_limit(managed_user.username, request=request)
    logger.info("Admin '%s' reset login rate-limit timeout for user '%s'.", request.user, managed_user.username)
    messages.success(request, f"Timeout für '{managed_user.username}' wurde zurückgesetzt.")
    return redirect("user-list")


@admin_required
def user_create(request: HttpRequest) -> HttpResponse:
    """Create a new application user and assign the selected billing role."""
    form = UserCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            set_user_role(user, form.cleaned_data["role"])
        messages.success(request, "Benutzer wurde angelegt.")
        return redirect("user-list")
    return render(request, "billing/form.html", {"form": form, "title": "Benutzer anlegen"})


@admin_required
def user_edit(request: HttpRequest, user_id: int) -> HttpResponse:
    """Edit account status and billing role for an existing user."""
    managed_user = get_object_or_404(User.objects.prefetch_related("groups"), pk=user_id)
    _require_superuser_for_superuser_account(request, managed_user)
    was_active = managed_user.is_active
    was_admin = _is_application_admin_account(managed_user)
    form = UserEditForm(request.POST or None, instance=managed_user)
    if request.method == "POST" and form.is_valid():
        if _would_remove_last_active_admin(
            managed_user,
            was_active=was_active,
            was_admin=was_admin,
            new_role=form.cleaned_data["role"],
            is_active=form.cleaned_data["is_active"],
        ):
            form.add_error(None, "Der letzte aktive Admin kann nicht deaktiviert oder herabgestuft werden.")
        else:
            with transaction.atomic():
                user = form.save()
                set_user_role(user, form.cleaned_data["role"])
            messages.success(request, "Benutzer wurde gespeichert.")
            return redirect("user-list")
    return render(request, "billing/form.html", {"form": form, "title": "Benutzer bearbeiten"})


@admin_required
def user_password_reset(request: HttpRequest, user_id: int) -> HttpResponse:
    """Set a new password for an existing application user."""
    managed_user = get_object_or_404(User, pk=user_id)
    _require_superuser_for_superuser_account(request, managed_user)
    form = UserPasswordResetForm(managed_user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            locked_user = User.objects.select_for_update().get(pk=managed_user.pk)
            locked_user.set_password(form.cleaned_data["new_password1"])
            locked_user.save(update_fields=["password"])
            revoke_owner_recovery_push_subscriptions(kind=AccountRecoveryToken.Kind.USER_PASSWORD, owner=locked_user)
        clear_login_rate_limit(locked_user.username)
        messages.success(request, "Passwort wurde neu gesetzt.")
        return redirect("user-list")
    return render(request, "billing/form.html", {"form": form, "title": "Passwort neu setzen"})


@login_required
def camp_list(request):
    camps = Camp.objects.all()
    return render(request, "billing/camp_list.html", {"camps": camps})


@admin_required
def camp_create(request):
    form = CampForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        camp = form.save()
        messages.success(request, "Lager wurde angelegt.")
        return redirect("camp-detail", camp_id=camp.pk)
    feature_groups = [
        (title, [form[f"feature_{key}"] for key in keys if f"feature_{key}" in form.fields])
        for title, keys in CAMP_FEATURE_GROUPS
    ]
    return render(
        request,
        "billing/camp_create.html",
        {"form": form, "title": "Lager anlegen", "feature_groups": feature_groups},
    )


@admin_required
def camp_edit(request, camp_id):
    if request.method == "POST":
        with transaction.atomic():
            camp = get_object_or_404(Camp.objects.select_for_update(), pk=camp_id)
            form = CampForm(request.POST, instance=camp, exclude_quick_features=True)
            if form.is_valid():
                form.save()
                messages.success(request, "Lager wurde gespeichert.")
                return redirect("camp-detail", camp_id=camp.pk)
    else:
        camp = get_object_or_404(Camp, pk=camp_id)
        form = CampForm(instance=camp, exclude_quick_features=True)
    switches = camp_switch_settings(camp)
    return render(
        request,
        "billing/camp_edit.html",
        {
            "form": form,
            "camp": camp,
            "camp_switches": {key: switches[key] for key in ("is_active", "show_kiosk_invoices")},
            "active_switch": switches["is_active"],
            "invoice_switch": switches["show_kiosk_invoices"],
        },
    )


@admin_required
@require_GET
def camp_features(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    switches = camp_switch_settings(camp)
    return render(
        request,
        "billing/camp_features.html",
        {
            "camp": camp,
            "camp_switches": {key: switches[key] for key in FEATURE_LABELS},
            "feature_groups": [(title, [switches[key] for key in keys]) for title, keys in CAMP_FEATURE_GROUPS],
        },
    )


@admin_required
@require_POST
def camp_quick_feature(request, camp_id, feature_id):
    if feature_id not in CAMP_SWITCH_LABELS:
        raise Http404
    json_response = request.get_preferred_type(["text/html", "application/json"]) == "application/json"
    if feature_id in FEATURE_LABELS:
        edit_route = "camp-features"
    elif feature_id in CAMP_PREORDER_SWITCH_KEYS:
        edit_route = "camp-preorders"
    else:
        edit_route = "camp-edit"
    edit_url = reverse(edit_route, args=[camp_id])

    def error(message, status=400):
        if json_response:
            return JsonResponse({"error": message}, status=status)
        messages.error(request, message)
        return redirect(edit_url)

    value = request.POST.get("enabled")
    if value not in {"0", "1"}:
        return error("Ungültiger Schalterzustand.")
    enabled = value == "1"
    with transaction.atomic():
        if feature_id == "is_active" and enabled:
            # Activation also updates the previously active camp. Lock in a consistent order.
            list(Camp.objects.order_by("pk").select_for_update().values_list("pk", flat=True))
        camp = get_object_or_404(Camp.objects.select_for_update(), pk=camp_id)
        switch = camp_switch_settings(camp)[feature_id]
        changed = switch["enabled"] != enabled
        if changed:
            confirmation = switch["confirmation_on" if enabled else "confirmation_off"]
            if confirmation and request.POST.get("confirmed") != "1":
                if json_response:
                    return error("Bitte bestätige diese Änderung.", status=409)
                return render(
                    request,
                    "billing/camp_switch_confirm.html",
                    {
                        "camp": camp,
                        "switch": switch,
                        "enabled_value": value,
                        "confirmation": confirmation,
                        "return_url": edit_url,
                    },
                )

            if feature_id == "is_active":
                if not enabled:
                    return error("Aktiviere stattdessen ein anderes Lager.")
                camp.is_active = True
                camp.save(update_fields=["is_active", "updated_at"])
            elif feature_id == "show_kiosk_invoices":
                Camp.objects.filter(pk=camp.pk).update(show_kiosk_invoices=enabled, updated_at=timezone.now())
            elif feature_id in CAMP_PREORDER_SWITCH_KEYS:
                Camp.objects.filter(pk=camp.pk).update(**{feature_id: enabled, "updated_at": timezone.now()})
            else:
                CampFeatureOverride.objects.update_or_create(
                    camp=camp, feature_id=feature_id, defaults={"enabled": enabled}
                )
                if not enabled:
                    suppress_disabled_camp_features(camp, {feature_id})

    if json_response:
        return JsonResponse({"enabled": enabled, "changed": changed})
    if changed:
        messages.success(request, "Gespeichert.")
    return redirect(edit_url)


@editor_required
def camp_participant_settlements(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    return render(
        request,
        "billing/camp_participant_settlements.html",
        {"camp": camp, "settlements": calculate_camp_settlements(camp)},
    )


@editor_required
def camp_finance_details(request: HttpRequest, camp_id: int) -> HttpResponse:
    return _render_finance_details(request, get_object_or_404(Camp, pk=camp_id))


@admin_required
@require_POST
def camp_cost_centers(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Create or change availability without rewriting previous expense assignments."""
    camp = get_object_or_404(Camp, pk=camp_id)
    action = request.POST.get("action")
    if action == "create":
        form = CustomCostCenterForm(request.POST)
        if form.is_valid():
            try:
                create_custom_cost_center(camp=camp, name=form.cleaned_data["name"], created_by=request.user)
            except ValidationError as error:
                form.add_error("name", error.messages)
        if form.errors:
            return _render_finance_details(request, camp, form)
        messages.success(request, "Kostenstelle angelegt.")
    elif action in {"activate", "deactivate"}:
        try:
            center_id = IntegerFormField(min_value=1, max_value=2**63 - 1).clean(request.POST.get("cost_center_id"))
        except ValidationError:
            return HttpResponse(status=400)
        active = action == "activate"
        try:
            set_custom_cost_center_active(
                camp=camp, cost_center_id=center_id, is_active=active, changed_by=request.user
            )
        except CustomCostCenter.DoesNotExist as error:
            raise Http404 from error
        messages.success(request, "Kostenstelle aktiviert." if active else "Kostenstelle deaktiviert.")
    else:
        return HttpResponse(status=400)
    return redirect(f"{reverse('camp-finance-details', args=[camp.pk])}#custom-cost-centers")


@admin_required
@require_POST
def camp_tariff_groups(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Manage camp tariffs and explicitly assign them to individual accounts."""
    camp = get_object_or_404(Camp, pk=camp_id)
    action = request.POST.get("action")
    if action == "mode":
        mode = request.POST.get("mode")
        expected = request.POST.get("expected_mode")
        if mode not in Camp.TariffMode.values or expected not in Camp.TariffMode.values:
            return HttpResponse(status=400)
        try:
            updated = set_tariff_mode(camp=camp, mode=mode, expected_mode=expected, changed_by=request.user)
        except ValidationError:
            camp.refresh_from_db()
            response = _render_finance_details(
                request,
                camp,
                mode_error="Die Förderberechnung wurde zwischenzeitlich geändert. Bitte prüfe die aktuelle Auswahl.",
            )
            response.status_code = 409
            return response
        messages.success(
            request, f"Förderberechnung für {camp.name} gespeichert – {updated.get_tariff_mode_display()}."
        )
    elif action == "create":
        form = CustomTariffGroupForm(request.POST, auto_id="tariff_%s")
        if form.is_valid():
            try:
                create_custom_tariff_group(camp=camp, created_by=request.user, **form.cleaned_data)
            except ValidationError as error:
                form.add_error("name", error.messages)
        if form.errors:
            return _render_finance_details(request, camp, tariff_form=form)
        messages.success(request, "Tarifgruppe angelegt.")
    elif action in {"assign", "activate", "deactivate"}:
        identifier = IntegerFormField(min_value=1, max_value=2**63 - 1)
        raw_group = request.POST.get("tariff_group_id")
        try:
            if action == "assign":
                expected = request.POST.get("expected_mode")
                if expected not in Camp.TariffMode.values:
                    return HttpResponse(status=400)
                participant_id = identifier.clean(request.POST.get("participant_id"))
                group_id = None if raw_group == "personal" else identifier.clean(raw_group)
            else:
                status_group_id = identifier.clean(raw_group)
        except ValidationError:
            return HttpResponse(status=400)
        if action == "assign":
            try:
                assign_custom_tariff_group(
                    camp=camp,
                    participant_id=participant_id,
                    tariff_group_id=group_id,
                    changed_by=request.user,
                    expected_mode=expected,
                )
            except ValidationError as error:
                if error.code == "stale_mode":
                    camp.refresh_from_db()
                    response = _render_finance_details(request, camp, mode_error=" ".join(error.messages))
                    response.status_code = 409
                    return response
                return _render_finance_details(request, camp, assignment_error=" ".join(error.messages))
            messages.success(request, "Tarifzuordnung gespeichert.")
        else:
            active = action == "activate"
            try:
                set_custom_tariff_group_active(
                    camp=camp, tariff_group_id=status_group_id, is_active=active, changed_by=request.user
                )
            except CustomTariffGroup.DoesNotExist as error:
                raise Http404 from error
            messages.success(request, "Tarifgruppe aktiviert." if active else "Tarifgruppe deaktiviert.")
    else:
        return HttpResponse(status=400)
    return redirect(f"{reverse('camp-finance-details', args=[camp.pk])}#tariff-groups")


def _render_finance_details(
    request: HttpRequest,
    camp: Camp,
    form: CustomCostCenterForm | None = None,
    *,
    tariff_form: CustomTariffGroupForm | None = None,
    assignment_error: str = "",
    mode_error: str = "",
) -> HttpResponse:
    settlements = calculate_camp_settlements(camp)
    totals = {
        "gross": sum(result.total_gross for result in settlements),
        "subsidy": sum(result.total_subsidy for result in settlements),
        "due": sum(result.total_due for result in settlements),
        "paid": sum(result.total_paid for result in settlements),
        "advanced": sum(result.total_advanced for result in settlements),
        "balance": sum(result.balance for result in settlements),
    }
    can_manage = is_admin(request.user)

    return render(
        request,
        "billing/camp_finance_details.html",
        {
            "camp": camp,
            "totals": totals,
            "settlement_runs": camp.settlement_runs.select_related("calculated_by").all(),
            "cost_centers": get_cost_center_evaluation(camp),
            "can_manage_cost_centers": can_manage,
            "tariff_form": (tariff_form or CustomTariffGroupForm(auto_id="tariff_%s")) if can_manage else None,
            "tariff_groups": camp.custom_tariff_groups.all() if can_manage else (),
            "tariff_participants": [
                result.participant
                for result in settlements
                if result.participant.is_youth_group or result.participant.tariff_group_id
            ]
            if can_manage
            else (),
            "assignment_error": assignment_error,
            "mode_error": mode_error,
            "custom_cost_centers": camp.custom_cost_centers.all() if can_manage else (),
            "cost_center_form": (form or CustomCostCenterForm()) if can_manage else None,
        },
    )


@editor_required
def camp_detail(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    settlements = calculate_camp_settlements(camp)
    archived_participants = camp.participants.filter(archived_at__isnull=False).order_by("last_name", "first_name")
    if request.GET.get("bereich") == "teilnehmende":
        from .camp_dashboard import ENROLLED_STATUSES

        active = [result for result in settlements if result.participant.status in ENROLLED_STATUSES]
        cancelled = [result for result in settlements if result.participant.status == Participant.Status.CANCELLED]
        open_balances = [result for result in settlements if result.balance > 0]
        current_filter = request.GET.get("status", "")
        if current_filter not in {"offen", "archiv", "storniert"}:
            current_filter = ""
        if current_filter == "archiv":
            rows = []
        elif current_filter == "offen":
            rows = open_balances
        elif current_filter == "storniert":
            rows = cancelled
        else:
            rows = active
        can_view_pin_status = is_admin(request.user)
        active_pin_ids = (
            set(
                ParticipantPin.objects.filter(participant__camp=camp, must_set_pin=False)
                .exclude(pin_hash="")
                .values_list("participant_id", flat=True)
            )
            if can_view_pin_status
            else set()
        )
        return render(
            request,
            "billing/camp_participants.html",
            {
                "camp": camp,
                "rows": rows,
                "active_count": len(active),
                "open_count": len(open_balances),
                "pending_count": sum(
                    result.participant.status == Participant.Status.PENDING_APPROVAL for result in settlements
                ),
                "cancelled_count": len(cancelled),
                "archived_participants": archived_participants,
                "current_filter": current_filter,
                "can_view_pin_status": can_view_pin_status,
                "active_pin_ids": active_pin_ids,
            },
        )
    from .camp_dashboard import dashboard_data
    from .dashboard_finance import dashboard_finances

    dashboard = dashboard_data(camp, is_admin=is_admin(request.user))
    shifts = dashboard["shifts"]
    meal_days = dashboard["meals"]["series"] if dashboard["meals"] else []
    phase = dashboard["phase"]
    return render(
        request,
        "billing/camp_detail.html",
        {
            "camp": camp,
            "dashboard": dashboard,
            "finances": dashboard_finances(settlements),
            "latest_run": camp.settlement_runs.first() if phase["key"] == "post" else None,
            "pending_registration_count": _pending_registrations(camp).count(),
            "shift_focus": shifts["today" if camp.ends_on == phase["date"] else "tomorrow"] if shifts else None,
            "meal_scale": max(
                1,
                dashboard["participants"]["count"],
                *(max(row["breakfast_count"], row["dinner_count"]) for row in meal_days),
            ),
        },
    )


def _focus_first_error(form: BaseForm) -> None:
    """Make the first correction reachable on HTML responses without JavaScript."""
    for field in form.visible_fields():
        if field.errors:
            field.field.widget.attrs["autofocus"] = True
            break


def _pending_registrations(camp):
    return camp.participants.filter(status=Participant.Status.PENDING_APPROVAL, archived_at__isnull=True)


@editor_required
@require_GET
def camp_registrations(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    return _render_registrations(request, camp)


def _render_registrations(request, camp, invalid_form=None):
    if invalid_form is not None:
        _focus_first_error(invalid_form)
    pending_registrations = _pending_registrations(camp).select_related("pin").order_by("created_at", "pk")
    pending_registration_rows = [
        {
            "participant": pending_participant,
            "approval_form": (
                invalid_form
                if invalid_form is not None and invalid_form.instance.pk == pending_participant.pk
                else ParticipantRegistrationApprovalForm(
                    instance=pending_participant,
                    auto_id=f"approval-{pending_participant.pk}-%s",
                )
            ),
        }
        for pending_participant in pending_registrations
    ]
    return render(
        request,
        "billing/camp_registrations.html",
        {
            "camp": camp,
            "pending_registration_rows": pending_registration_rows,
            "can_view_profile_pii": is_admin(request.user),
        },
        status=422 if invalid_form is not None else 200,
    )


@editor_required
@require_POST
def approve_participant_registration(request, camp_id, participant_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    get_object_or_404(
        Participant,
        pk=participant_id,
        camp=camp,
        status=Participant.Status.PENDING_APPROVAL,
        archived_at__isnull=True,
    )
    try:
        with locked_pending_participant_registration(camp_id=camp.pk, participant_id=participant_id) as participant:
            pin_record = getattr(participant, "pin", None)
            if pin_record is None or pin_record.must_set_pin or not pin_record.pin_hash:
                messages.error(
                    request,
                    "Vor der Freigabe muss für den Teilnehmer eine PIN gesetzt sein.",
                )
                return redirect("camp-registrations", camp_id=camp.pk)

            form = ParticipantRegistrationApprovalForm(
                request.POST, instance=participant, auto_id=f"approval-{participant.pk}-%s"
            )
            if form.is_valid():
                participant = form.save(commit=False)
                participant.status = Participant.Status.REGISTERED
                participant.save(
                    update_fields=[
                        "is_child",
                        "is_youth_group",
                        "is_companion",
                        "hilfssatz",
                        "berufssatz",
                        "status",
                        "updated_at",
                    ]
                )
    except ParticipantRegistrationConflict:
        messages.error(
            request,
            "Die Registrierungsanfrage wurde zwischenzeitlich bearbeitet. Bitte lade die Seite neu.",
        )
        return redirect("camp-registrations", camp_id=camp.pk)
    if form.errors:
        return _render_registrations(request, camp, form)
    messages.success(
        request,
        f"Die Registrierung von {participant.full_name} wurde erfolgreich freigegeben. "
        "Der Teilnehmer kann sich nun im Kiosk anmelden.",
    )
    return redirect("camp-registrations", camp_id=camp.pk)


@editor_required
@require_POST
def reject_participant_registration(request, camp_id, participant_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    participant = get_object_or_404(
        Participant,
        pk=participant_id,
        camp=camp,
        status=Participant.Status.PENDING_APPROVAL,
        archived_at__isnull=True,
    )
    name = participant.full_name
    from .consent_retention import delete_participant_with_consent_data

    try:
        delete_participant_with_consent_data(
            participant,
            camp_id=camp.pk,
            require_pending_registration=True,
        )
    except ParticipantRegistrationConflict:
        messages.error(
            request,
            "Die Registrierungsanfrage wurde zwischenzeitlich bearbeitet. Bitte lade die Seite neu.",
        )
        return redirect("camp-registrations", camp_id=camp.pk)
    messages.info(request, f"Die Registrierungsanfrage von {name} wurde abgelehnt und entfernt.")
    return redirect("camp-registrations", camp_id=camp.pk)


@editor_required
def participant_create(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    form = ParticipantForm(request.POST or None, include_admin_fields=is_admin(request.user))
    if not feature_enabled(camp, "kjfp"):
        form.fields.pop("kjfp_role", None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            participant = form.save(commit=False)
            participant.camp = camp
            participant.save()
        messages.success(request, "Teilnehmer wurde gespeichert.")
        return redirect("participant-detail", participant_id=participant.pk)
    return render(request, "billing/form.html", {"form": form, "title": "Teilnehmer anlegen", "camp": camp})


def _participant_sections(user):
    participant_sections = {
        "overview",
        "bookings",
        "payments",
        "payment-log",
        "automatic",
        "payouts",
        "family",
        "snapshots",
        "audit",
    }
    if is_admin(user):
        participant_sections.update({"profile", "attendance"})
    return participant_sections


def _participant_return_url(request, participant_id):
    """Use only the original section and the server-side person's ID."""
    section = request.GET.get("section")
    if section and section != "overview":
        for allowed_section in _participant_sections(request.user):
            if allowed_section == section:
                return reverse(
                    "participant-detail",
                    kwargs={"participant_id": participant_id},
                    query={"section": allowed_section},
                )
    return reverse("participant-detail", kwargs={"participant_id": participant_id})


@editor_required
def participant_edit(request, participant_id):
    participant = get_object_or_404(Participant.objects.select_related("camp"), pk=participant_id)
    form = ParticipantForm(request.POST or None, instance=participant, include_admin_fields=is_admin(request.user))
    if not feature_enabled(participant.camp, "kjfp"):
        form.fields.pop("kjfp_role", None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Teilnehmer wurde gespeichert.")
        return redirect(_participant_return_url(request, participant.pk))
    return render(
        request,
        "billing/form.html",
        {
            "form": form,
            "participant_return": _participant_return_url(request, participant.pk),
            "title": "Teilnehmer bearbeiten",
            "camp": participant.camp,
        },
    )


@admin_required
@require_POST
def participant_archive(request, participant_id):
    with transaction.atomic():
        participant = get_object_or_404(
            Participant.objects.select_for_update(),
            pk=participant_id,
            archived_at__isnull=True,
        )
        participant.archived_at = timezone.now()
        participant.archived_by = request.user
        participant.save(update_fields=["archived_at", "archived_by", "updated_at"])
        PushSubscription.objects.filter(Q(participant=participant) | Q(family_member__guardian=participant)).delete()
    messages.success(request, "Teilnehmer wurde archiviert.")
    archive_url = reverse("camp-detail", kwargs={"camp_id": participant.camp_id})
    return redirect(f"{archive_url}?bereich=teilnehmende&status=archiv")


@admin_required
@require_POST
def participant_restore(request, participant_id):
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=False)
    participant.archived_at = None
    participant.archived_by = None
    participant.save(update_fields=["archived_at", "archived_by", "updated_at"])
    messages.success(request, "Teilnehmer wurde wiederhergestellt.")
    return redirect(_participant_return_url(request, participant.pk))


@editor_required
def participant_detail(request, participant_id):
    can_view_profile_pii = is_admin(request.user)
    participant_queryset = Participant.objects.select_related("camp")
    if can_view_profile_pii:
        participant_queryset = participant_queryset.prefetch_related(
            Prefetch(
                "attendance_days",
                queryset=AttendanceDay.objects.filter(family_member__isnull=True).order_by("date", "pk"),
                to_attr=_ATTENDANCE_PREFETCH_ATTRIBUTE,
            )
        )
    participant = get_object_or_404(
        participant_queryset,
        pk=participant_id,
    )
    participant_section = request.GET.get("section", "overview")
    if participant_section not in _participant_sections(request.user):
        raise Http404
    manual_charge_form = ManualChargeForm(camp=participant.camp)
    profile_editing = participant_section == "profile" and request.GET.get("edit") == "1"
    show_kjfp = can_view_profile_pii and feature_enabled(participant.camp, "kjfp")
    profile_form = None
    if participant_section == "profile":
        is_profile_post = request.method == "POST" and request.POST.get("action") == "update_profile"
        profile_form = ParticipantProfileForm(
            request.POST if is_profile_post else None,
            instance=participant,
            include_admin_fields=can_view_profile_pii,
        )
        if not show_kjfp:
            profile_form.fields.pop("kjfp_role", None)
        if is_profile_post:
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "Teilnehmer wurde gespeichert.")
                return redirect(_participant_return_url(request, participant.pk))
            profile_editing = True
            # ModelForm validation mutates its instance; keep the page's read view
            # based on the saved database values while the form retains submitted data.
            participant = get_object_or_404(participant_queryset, pk=participant_id)

    if request.method == "POST" and request.POST.get("action") == "add_manual_charge":
        if participant.archived_at is not None:
            raise Http404
        manual_charge_form = ManualChargeForm(request.POST, camp=participant.camp)
        if manual_charge_form.is_valid():
            rule = manual_charge_form.cleaned_data["price_rule_id"]
            try:
                create_manual_charge(
                    participant=participant,
                    price_rule=rule,
                    quantity=manual_charge_form.cleaned_data["quantity"],
                    description=manual_charge_form.cleaned_data["description"],
                    occurred_on=manual_charge_form.cleaned_data["occurred_on"],
                )
            except ValidationError as error:
                participant_error_codes = {
                    "manual_charge_participant_archived",
                    "manual_charge_participant_unavailable",
                }
                if error.code in participant_error_codes or error.code == "manual_charge_invalid_camp_period":
                    error_field = None
                elif error.code == "manual_charge_date_outside_camp":
                    error_field = "occurred_on"
                else:
                    error_field = "price_rule_id"
                manual_charge_form.add_error(error_field, error)
            else:
                messages.success(request, f"Buchung '{rule.name}' hinzugefügt.")
                return redirect(_participant_return_url(request, participant.pk))

    settlement = calculate_participant_settlement(participant)
    charges = (
        participant.charges.filter(deleted_at__isnull=True)
        .select_related("family_member")
        .order_by("-created_at", "-id")
    )
    family_members_queryset = participant.family_members
    if can_view_profile_pii:
        family_members_queryset = family_members_queryset.prefetch_related(
            Prefetch(
                "attendance_days",
                queryset=AttendanceDay.objects.order_by("date", "pk"),
                to_attr=_ATTENDANCE_PREFETCH_ATTRIBUTE,
            )
        )
    family_members = list(family_members_queryset.order_by("-is_active", "last_name", "first_name", "pk"))
    family_meal_signups = (
        MealSignup.objects.filter(participant=participant, family_member__isnull=False)
        .select_related("family_member", "charge")
        .order_by("-meal_date", "meal")
    )
    payments = participant.payments.filter(deleted_at__isnull=True).order_by("-paid_on", "-id")
    audit_logs = BookingAuditLog.objects.filter(
        Q(participant=participant) | Q(charge__participant=participant)
    ).select_related("changed_by", "charge")
    payment_audit_logs = PaymentAuditLog.objects.filter(
        Q(participant=participant) | Q(payment__participant=participant)
    ).select_related("changed_by", "payment")
    credit_payouts = participant.credit_payouts.select_related("created_by").order_by("-created_at", "-id")
    can_view_payout_metadata = is_admin(request.user)
    available_credit = max(-settlement.balance, Decimal("0.00"))
    credit_payout_form = (
        CreditPayoutForm(initial={"idempotency_key": uuid.uuid4()})
        if is_admin(request.user) and available_credit > Decimal("0.00")
        else None
    )
    settlement_snapshots = participant.settlements.filter(run__isnull=False).select_related("run", "run__camp")
    family_audit_logs = (
        KioskActionAuditLog.objects.filter(target_participant=participant, target_family_member__isnull=False)
        .select_related("target_family_member", "charge", "actor_participant", "actor_family_member")
        .order_by("-created_at", "-id")
    )

    def age_at_camp_start(person):
        if participant.camp.starts_on is None:
            return None
        try:
            return person.age_on(participant.camp.starts_on)
        except ValidationError:
            return None

    for member in family_members:
        member.age_at_camp_start = age_at_camp_start(member)
    attendance_people = []
    if can_view_profile_pii:
        attendance_people = [
            {
                "name": person.full_name,
                "calendar": build_target_attendance_calendar(person, participant.camp, include_comments=True),
            }
            for person in [participant, *family_members]
        ]
        if participant_section == "attendance":
            for person in attendance_people:
                person["comments"] = [day for day in person["calendar"] if day["comment"]]
                person["present_count"] = sum(day["status"] == "present" for day in person["calendar"])
                person["absent_count"] = sum(day["status"] == "absent" for day in person["calendar"])

    return render(
        request,
        "billing/participant_detail.html",
        {
            "participant": participant,
            "participant_section": participant_section,
            "settlement": settlement,
            "charges": charges,
            "payments": payments,
            "credit_payouts": credit_payouts,
            "can_view_payout_metadata": can_view_payout_metadata,
            "available_credit": available_credit,
            "credit_payout_form": credit_payout_form,
            "family_members": family_members,
            "show_kjfp": show_kjfp,
            "family_meal_signups": family_meal_signups,
            "family_audit_logs": family_audit_logs,
            "participant_age": age_at_camp_start(participant),
            "can_view_profile_pii": can_view_profile_pii,
            "attendance_people": attendance_people,
            "audit_logs": audit_logs,
            "payment_audit_logs": payment_audit_logs,
            "settlement_snapshots": settlement_snapshots,
            "manual_charge_form": manual_charge_form,
            "profile_form": profile_form,
            "profile_editing": profile_editing,
        },
    )


@admin_required
@require_POST
def credit_payout_create(request, participant_id):
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=True)
    form = CreditPayoutForm(request.POST)
    if form.is_valid():
        try:
            payout = create_credit_payout(
                participant=participant,
                amount=form.cleaned_data["amount"],
                method=form.cleaned_data["method"],
                created_by=request.user,
                idempotency_key=form.cleaned_data["idempotency_key"],
                external_reference=form.cleaned_data["external_reference"],
                note=form.cleaned_data["note"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f"Auszahlung über {payout.amount} EUR wurde protokolliert.")
            return redirect(_participant_return_url(request, participant.pk))
    return render(
        request,
        "billing/form.html",
        {
            "form": form,
            "participant_return": _participant_return_url(request, participant.pk),
            "title": "Guthaben auszahlen",
        },
    )


def _family_settlement_value(value: str | date | bool | None) -> str:
    """Format the family role, stay dates and flags shown before saving."""
    if isinstance(value, bool):
        return "Ja" if value else "Nein"
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    return ParticipantFamilyMember.Role(value).label if value else "Nicht angegeben"


@admin_required
def participant_family_member_edit(request, participant_id, family_member_id):
    """Edit a family member only through its guardian's administrative profile route."""
    member = get_object_or_404(
        ParticipantFamilyMember.objects.select_related("guardian", "guardian__camp"),
        pk=family_member_id,
        guardian_id=participant_id,
    )
    form = ParticipantFamilyMemberForm(request.POST or None, instance=member)
    if not feature_enabled(member.guardian.camp, "kjfp"):
        form.fields.pop("kjfp_role", None)
    context = {
        "form": form,
        "participant_return": _participant_return_url(request, participant_id),
        "title": "Familienmitglied bearbeiten",
        "camp": member.guardian.camp,
        "member_name": member.full_name,
        "payment_account": member.guardian.full_name,
    }
    if request.method == "POST" and request.POST.get("back_to_edit") != "1" and form.is_valid():
        settlement_fields = {"arrival_date", "departure_date", "is_active", "role", "is_youth_group"}
        changed = [name for name in form.changed_data if name in settlement_fields]
        if not changed or request.POST.get("confirm_settlement_change") == "1":
            form.save()
            messages.success(request, "Familienmitglied wurde gespeichert.")
            return redirect(context["participant_return"])
        # ModelForm validation has already applied the submitted values to member.
        context["settlement_changes"] = [
            (
                form.fields[name].label,
                _family_settlement_value(form.initial[name]),
                _family_settlement_value(form.cleaned_data[name]),
            )
            for name in changed
        ]
    return render(request, "billing/participant_family_member_edit.html", context)


@admin_required
@require_POST
def settlement_run_create(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    run = create_settlement_run(camp, request.user)
    messages.success(request, f"Abrechnungslauf V{run.version} wurde gespeichert.")
    return redirect("settlement-run-detail", run_id=run.pk)


@editor_required
def settlement_run_detail(request, run_id):
    run = get_object_or_404(SettlementRun.objects.select_related("camp", "calculated_by"), pk=run_id)
    snapshots = run.settlements.select_related("participant").all()
    return render(request, "billing/settlement_run_detail.html", {"run": run, "camp": run.camp, "snapshots": snapshots})


@editor_required
def settlement_run_export_csv(request, run_id):
    run = get_object_or_404(SettlementRun.objects.select_related("camp"), pk=run_id)
    return settlement_run_csv(run)


@editor_required
def settlement_run_export_workbook(request, run_id):
    run = get_object_or_404(SettlementRun.objects.select_related("camp"), pk=run_id)
    return settlement_run_workbook_response(run)


@editor_required
def settlement_snapshot_export_pdf(request, settlement_id):
    snapshot = get_object_or_404(
        Settlement.objects.select_related("run", "run__camp").filter(run__isnull=False), pk=settlement_id
    )
    return settlement_snapshot_pdf_response(snapshot)


def _billing_return_url(request: HttpRequest, owner: Participant | Camp) -> str:
    if isinstance(owner, Participant):
        return _participant_return_url(request, owner.pk)
    return reverse("camp-expenses", args=[owner.pk])


def _billing_saved(request: HttpRequest, owner: Participant | Camp) -> HttpResponse:
    if request.get_preferred_type(["text/html", "application/json"]) == "application/json":
        return JsonResponse({"saved": True})
    return redirect(_billing_return_url(request, owner))


def _billing_form(
    request: HttpRequest,
    owner: Participant | Camp,
    form: BaseForm,
    title: str,
    *,
    show_participant: bool = True,
    entry_name: str = "",
    entry_error: str = "",
) -> HttpResponse:
    if request.method == "POST" and request.get_preferred_type(["text/html", "application/json"]) == "application/json":
        data = {"fields": str(form.as_p())}
        if entry_error:
            data["entry_error"] = entry_error
        return JsonResponse(data, status=422)

    context: dict[str, Any] = {"contextual_form": True, "form": form, "title": title}
    return_url = _billing_return_url(request, owner)
    if isinstance(owner, Participant):
        context.update(camp=owner.camp, participant_return=return_url)
        if entry_name:
            if form.errors:
                _focus_first_error(form)
            section = "payments" if isinstance(form, PaymentForm) else "bookings"
            context.update(
                entry_name=entry_name,
                entry_error=entry_error,
                entry_check=reverse("participant-detail", args=[owner.pk], query={"section": section}),
            )
        if show_participant:
            context["participant"] = owner
    else:
        context.update(camp=owner, cancel_url=return_url)
    return render(request, "billing/form.html", context)


def _entry_nonce(request: HttpRequest, signer: signing.TimestampSigner) -> uuid.UUID:
    """Accept exactly one signed intent for the current user, session, account and entry type."""
    try:
        (token,) = request.POST.getlist("entry_token")
        return uuid.UUID(signer.unsign(token, max_age=timedelta(hours=1)))
    except (signing.BadSignature, ValueError) as exc:
        raise ValidationError(
            "Dieses Formular ist ungültig oder abgelaufen. Bitte prüfe die bisherigen Einträge."
        ) from exc


def _participant_entry(request: HttpRequest, participant: Participant, form: PaymentForm | ChargeForm) -> HttpResponse:
    """Issue a fresh, scoped intent on GET and keep it across validation and transport retries."""
    model = form.Meta.model
    name = "Zahlung" if model is Payment else "Kostenposition"
    signer = signing.TimestampSigner(
        salt=f"billing.entry:{model.__name__}:{participant.camp_id}:{participant.pk}:"
        f"{request.user.pk}:{request.session.session_key}"
    )
    form.fields["entry_token"] = CharField(
        widget=HiddenInput, required=False, initial=lambda: signer.sign(uuid.uuid4().hex)
    )
    entry_error = ""
    if request.method == "POST" and form.is_valid():
        try:
            entry, created = create_participant_entry(
                participant=participant,
                actor_id=request.user.pk,
                model=model,
                values={field: form.cleaned_data[field] for field in form.Meta.fields},
                nonce=_entry_nonce(request, signer),
            )
        except ValidationError as error:
            entry_error = error.messages[0]
            form.add_error(None, entry_error)
        else:
            reference = entry.payment_reference if isinstance(entry, Payment) else entry.booking_reference
            confirmation = f"{name} wurde gespeichert. {reference}"
            replay = f"{name} {reference} ist bereits gespeichert. Kein weiterer Eintrag."
            pending = messages.get_messages(request)
            if created:
                messages.success(request, confirmation)
            elif (
                Message(messages.SUCCESS, confirmation) not in pending and Message(messages.INFO, replay) not in pending
            ):
                messages.info(request, replay)
            return _billing_saved(request, participant)
    return _billing_form(request, participant, form, f"{name} erfassen", entry_name=name, entry_error=entry_error)


@editor_required
@never_cache
def charge_create(request: HttpRequest, participant_id: int) -> HttpResponse:
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=True)
    form = ChargeForm(request.POST if request.method == "POST" else None, guardian=participant)
    form.instance.participant = participant
    return _participant_entry(request, participant, form)


@admin_required
def charge_edit(request, charge_id):
    charge = get_object_or_404(
        Charge.objects.select_related("participant", "participant__camp").filter(deleted_at__isnull=True),
        pk=charge_id,
    )
    before = charge_audit_snapshot(charge)
    form = ChargeForm(request.POST or None, instance=charge, guardian=charge.participant)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            updated_charge = form.save(commit=False)
            if "description" in form.changed_data:
                updated_charge.position_report_description = None
            updated_charge.save()
            audit_log = create_booking_audit_log(updated_charge, before, request.user)
        if audit_log is None:
            messages.success(request, "Buchung wurde gespeichert.")
        else:
            messages.success(request, "Buchung wurde gespeichert und protokolliert.")
        return _billing_saved(request, charge.participant)
    return _billing_form(request, charge.participant, form, "Buchung bearbeiten", show_participant=False)


@admin_required
@require_POST
def charge_delete(request: HttpRequest, charge_id: int) -> HttpResponse:
    """Mark a booking charge as deleted and keep an audit snapshot for later review."""
    with transaction.atomic():
        charge = get_object_or_404(
            Charge.objects.select_for_update(of=("self",)).filter(deleted_at__isnull=True), pk=charge_id
        )
        participant_id = charge.participant_id
        before = charge_audit_snapshot(charge)
        create_booking_delete_audit_log(charge, before, request.user)
        charge.deleted_at = timezone.now()
        charge.deleted_by_id = request.user.pk
        charge.save(update_fields=["deleted_at", "deleted_by"])
    messages.success(request, "Buchung wurde gelöscht und protokolliert.")
    return redirect(_participant_return_url(request, participant_id))


@admin_required
@require_POST
def charge_batch_delete(request: HttpRequest, participant_id: int) -> HttpResponse:
    """Soft-delete multiple charges for a participant atomically."""
    participant = get_object_or_404(Participant, pk=participant_id)
    raw_ids = request.POST.getlist("selected_charges")
    selected_ids: list[int] = []
    for raw in raw_ids:
        try:
            selected_ids.append(int(raw))
        except (ValueError, TypeError):
            continue

    if not selected_ids:
        messages.warning(request, "Keine Buchungen zum Löschen ausgewählt.")
        return redirect(_participant_return_url(request, participant.pk))

    with transaction.atomic():
        charges = list(
            Charge.objects.select_for_update(of=("self",))
            .filter(participant=participant, pk__in=selected_ids, deleted_at__isnull=True)
            .order_by("pk")
        )
        if not charges:
            messages.warning(request, "Keine gültigen Buchungen zum Löschen gefunden.")
            return redirect(_participant_return_url(request, participant.pk))
        now = timezone.now()
        for charge in charges:
            before = charge_audit_snapshot(charge)
            create_booking_delete_audit_log(charge, before, request.user)
            charge.deleted_at = now
            charge.deleted_by_id = request.user.pk
            charge.save(update_fields=["deleted_at", "deleted_by"])

    messages.success(request, f"{len(charges)} Buchung(en) wurden gelöscht und protokolliert.")
    return redirect(_participant_return_url(request, participant.pk))


@admin_required
@require_POST
def booking_audit_restore(request: HttpRequest, audit_log_id: int) -> HttpResponse:
    """Restore a deleted booking from a deletion audit entry."""
    audit_log = get_object_or_404(
        BookingAuditLog.objects.select_related("participant", "charge"),
        pk=audit_log_id,
    )
    participant_id = audit_log.participant_id
    try:
        with transaction.atomic():
            restored_charge = restore_booking_from_audit_log(audit_log, request.user)
    except ValidationError as error:
        messages.error(request, error.message)
        if participant_id is None:
            return redirect("camp-list")
        return redirect(_participant_return_url(request, participant_id))

    messages.success(request, f"Buchung „{restored_charge.description}“ wurde wiederhergestellt.")
    return redirect(_participant_return_url(request, restored_charge.participant_id))


@admin_required
@require_POST
def booking_audit_batch_restore(request: HttpRequest, participant_id: int) -> HttpResponse:
    """Restore multiple deleted charges from audit logs for a participant atomically."""
    participant = get_object_or_404(Participant, pk=participant_id)
    raw_ids = request.POST.getlist("selected_audit_logs")
    selected_ids: list[int] = []
    for raw in raw_ids:
        try:
            selected_ids.append(int(raw))
        except (ValueError, TypeError):
            continue

    if not selected_ids:
        messages.warning(request, "Keine Protokolleinträge zur Wiederherstellung ausgewählt.")
        return redirect(_participant_return_url(request, participant.pk))

    audit_logs = list(
        BookingAuditLog.objects.select_related("participant", "charge").filter(
            participant=participant,
            pk__in=selected_ids,
            action=BookingAuditLog.Action.DELETED,
        )
    )

    restored_count = 0
    with transaction.atomic():
        for log in audit_logs:
            if log.charge and log.charge.deleted_at is not None:
                try:
                    restore_booking_from_audit_log(log, request.user)
                    restored_count += 1
                except ValidationError:
                    continue

    if restored_count > 0:
        messages.success(request, f"{restored_count} Buchung(en) wurden wiederhergestellt.")
    else:
        messages.warning(request, "Keine Buchungen konnten wiederhergestellt werden.")

    return redirect(_participant_return_url(request, participant.pk))


@editor_required
@never_cache
def payment_create(request: HttpRequest, participant_id: int) -> HttpResponse:
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=True)
    form = PaymentForm(request.POST if request.method == "POST" else None)
    return _participant_entry(request, participant, form)


@admin_required
@require_POST
def payment_delete(request: HttpRequest, payment_id: int) -> HttpResponse:
    """Mark a recorded payment as deleted and keep an audit snapshot for later review."""
    with transaction.atomic():
        payment = get_object_or_404(
            Payment.objects.select_for_update(of=("self",)).filter(deleted_at__isnull=True), pk=payment_id
        )
        participant_id = payment.participant_id
        before = payment_audit_snapshot(payment)
        create_payment_delete_audit_log(payment, before, request.user)
        payment.deleted_at = timezone.now()
        payment.deleted_by_id = request.user.pk
        payment.save(update_fields=["deleted_at", "deleted_by"])
    messages.success(request, "Zahlung wurde gelöscht und protokolliert.")
    return redirect(_participant_return_url(request, participant_id))


@admin_required
@require_POST
def payment_audit_restore(request: HttpRequest, audit_log_id: int) -> HttpResponse:
    """Restore a deleted payment from a deletion audit entry."""
    audit_log = get_object_or_404(
        PaymentAuditLog.objects.select_related("participant", "payment"),
        pk=audit_log_id,
    )
    participant_id = audit_log.participant_id
    try:
        with transaction.atomic():
            restored_payment = restore_payment_from_audit_log(audit_log, request.user)
    except ValidationError as error:
        messages.error(request, error.message)
        if participant_id is None:
            return redirect("camp-list")
        return redirect(_participant_return_url(request, participant_id))

    messages.success(request, f"Zahlung „{restored_payment.payment_reference}“ wurde wiederhergestellt.")
    return redirect(_participant_return_url(request, restored_payment.participant_id))


@admin_required
def pin_reset(request, participant_id):
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=True)
    if request.method == "POST":
        with transaction.atomic():
            locked_participant = Participant.objects.select_for_update().get(pk=participant.pk)
            pin = ParticipantPin.objects.select_for_update().get(participant=locked_participant)
            pin.reset_pin(changed_by=request.user)
            pin.save()
            revoke_owner_recovery_push_subscriptions(
                kind=AccountRecoveryToken.Kind.PARTICIPANT_PIN, owner=locked_participant
            )
        messages.success(
            request,
            "Teilnehmer-PIN wurde gesperrt. Vor der nächsten Anmeldung muss eine neue PIN gesetzt werden.",
        )
    return redirect(_participant_return_url(request, participant.pk))


@admin_required
@require_POST
def pin_unlock(request, participant_id):
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=True)
    with transaction.atomic():
        pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
        pin.unlock_pin(changed_by=request.user)
        pin.save()
    logger.info(
        "Admin '%s' reset PIN timeout for participant '%s' (ID %s).",
        request.user,
        participant.full_name,
        participant.pk,
    )
    messages.success(request, "Timeout wurde zurückgesetzt.")
    return redirect(_participant_return_url(request, participant.pk))


@admin_required
def pin_set(request, participant_id):
    participant = get_object_or_404(Participant, pk=participant_id, archived_at__isnull=True)
    form = ParticipantPinForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            locked_participant = Participant.objects.select_for_update().get(pk=participant.pk)
            pin = ParticipantPin.objects.select_for_update().get(participant=locked_participant)
            established = has_usable_recovery_credential(AccountRecoveryToken.Kind.PARTICIPANT_PIN, locked_participant)
            pin.set_pin(form.cleaned_data["pin"], changed_by=request.user)
            pin.save()
            if established:
                revoke_owner_recovery_push_subscriptions(
                    kind=AccountRecoveryToken.Kind.PARTICIPANT_PIN, owner=locked_participant
                )
        messages.success(request, "Teilnehmer-PIN wurde gesetzt.")
        return _billing_saved(request, participant)
    return _billing_form(request, participant, form, "Teilnehmer-PIN setzen")


@admin_required
def price_rule_create(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    form = PriceRuleForm(request.POST or None)
    saved = False
    if request.method == "POST":
        with transaction.atomic():
            locked_camp, _locked_rules = lock_camp_price_rules_for_update(camp)
            form = PriceRuleForm(request.POST)
            if form.is_valid():
                rule = form.save(commit=False)
                rule.camp = locked_camp
                rule.save()
                if rule.kind == PriceRule.Kind.MEAL:
                    sync_meal_signup_charges_for_camp(locked_camp)
                saved = True
    if saved:
        messages.success(request, "Preisregel wurde gespeichert.")
        return redirect("price-rules-manage", camp_id=camp.pk)
    return render(request, "billing/form.html", {"form": form, "title": "Preisregel anlegen"})


@editor_required
def price_rules_manage(request, camp_id):
    can_manage = is_admin(request.user)
    if not can_manage and request.method not in {"GET", "HEAD"}:
        return access_denied(request, detail="Preisregeln dürfen nur von Admins geändert werden.")
    camp = get_object_or_404(Camp, pk=camp_id)
    if not can_manage:
        return render(
            request,
            "billing/price_rules_manage.html",
            {"camp": camp, "price_rules": camp.price_rules.all()},
        )
    form = CampFlatRateSettingsForm(request.POST or None, camp=camp)
    meal_form = MealStandardPricesForm(request.POST or None, camp=camp, prefix="meal")

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "camp_flat" and form.is_valid():
            with transaction.atomic():
                form.save()
            messages.success(request, "Lagerpauschalen wurden gespeichert.")
            return redirect("price-rules-manage", camp_id=camp.pk)
        elif action == "meal_standard" and meal_form.is_valid():
            with transaction.atomic():
                meal_form.save()
            messages.success(request, "Standardpreise für Verpflegung wurden gespeichert.")
            return redirect("price-rules-manage", camp_id=camp.pk)

    grouped_rules = {
        "drinks": camp.price_rules.filter(kind=PriceRule.Kind.DRINK, is_archived=False),
        "meals": camp.price_rules.filter(kind=PriceRule.Kind.MEAL, is_default=False, is_archived=False),
        "other": camp.price_rules.filter(kind__in=[PriceRule.Kind.NIGHT, PriceRule.Kind.OTHER], is_archived=False),
    }
    return render(
        request,
        "billing/price_rules_manage.html",
        {"camp": camp, "form": form, "meal_form": meal_form, "grouped_rules": grouped_rules},
    )


@admin_required
def price_rule_edit(request, price_rule_id):
    rule = get_object_or_404(PriceRule.objects.select_related("camp"), pk=price_rule_id)
    form = PriceRuleForm(request.POST or None, instance=rule)
    saved = False
    if request.method == "POST":
        with transaction.atomic():
            locked_camp, locked_rules = lock_camp_price_rules_for_update(rule.camp_id)
            locked_rule = locked_rules.get(rule.pk)
            if locked_rule is None:
                raise Http404
            form = PriceRuleForm(request.POST, instance=locked_rule)
            if form.is_valid():
                rule = form.save()
                saved = True
    if saved:
        messages.success(request, "Preisregel wurde gespeichert.")
        return redirect("price-rules-manage", camp_id=locked_camp.pk)
    return render(request, "billing/form.html", {"form": form, "title": "Preisregel bearbeiten", "camp": rule.camp})


@admin_required
@require_POST
def price_rule_delete(request, price_rule_id):
    rule = get_object_or_404(PriceRule.objects.select_related("camp"), pk=price_rule_id)
    camp_id = rule.camp_id
    archived_rule_name = ""
    with transaction.atomic():
        locked_camp, locked_rules = lock_camp_price_rules_for_update(camp_id)
        locked_rule = locked_rules.get(rule.pk)
        if locked_rule is None:
            raise Http404
        if not locked_rule.is_default:
            locked_rule.is_archived = True
            locked_rule.save(update_fields=["is_archived", "updated_at"])
            if locked_rule.kind == PriceRule.Kind.MEAL:
                sync_meal_signup_charges_for_camp(locked_camp)
            archived_rule_name = locked_rule.name
    if archived_rule_name:
        messages.success(request, f"Preisregel '{archived_rule_name}' archiviert.")
    else:
        messages.error(request, "Standardpreise können nicht gelöscht werden.")
    return redirect("price-rules-manage", camp_id=camp_id)


@editor_required
def shift_manage(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    shifts = camp.shifts.prefetch_related("assignments__participant", "assignments__family_member").order_by(
        "date", "start_time", "name"
    )
    today = timezone.localdate()
    today_meals = next((day for day in calculate_meal_overview(camp) if day.meal_date == today), None)
    today_open_shifts = 0

    # Only add a number when the name and the displayed date/time still tie.
    def row_identity(shift):
        return (
            shift.name,
            shift.date,
            shift.start_time.strftime("%H:%M") if shift.start_time else None,
            shift.end_time.strftime("%H:%M") if shift.end_time else None,
        )

    identities = Counter(row_identity(shift) for shift in shifts)
    for shift in shifts:
        shift.show_number = identities[row_identity(shift)] > 1
        assignments = list(shift.assignments.all())
        shift.open_slots = max(shift.required_slots - len(assignments), 0)
        if shift.date == today:
            today_open_shifts += int(shift.open_slots > 0)
        for assignment in assignments:
            assignment.display_name = assignment.operational_display_name
    return render(
        request,
        "billing/shift_manage.html",
        {
            "camp": camp,
            "shifts": shifts,
            "today": today,
            "today_meals": today_meals,
            "today_open_shifts": today_open_shifts,
        },
    )


@editor_required
def shift_report(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    participant_assignments = Count(
        "shift_assignments",
        filter=Q(shift_assignments__family_member__isnull=True),
    )
    participants = list(
        camp.participants.filter(archived_at__isnull=True, is_child=False)
        .select_related("camp")
        .annotate(_completed_shifts_count=participant_assignments)
        .prefetch_related(
            Prefetch(
                "attendance_days",
                queryset=AttendanceDay.objects.filter(family_member__isnull=True).order_by("date", "pk"),
                to_attr="prefetched_attendance_days",
            )
        )
    )
    participants.extend(
        ParticipantFamilyMember.objects.filter(
            guardian__camp=camp,
            guardian__archived_at__isnull=True,
            is_active=True,
            role=ParticipantFamilyMember.Role.COMPANION,
        )
        .select_related("guardian", "guardian__camp")
        .annotate(_completed_shifts_count=Count("shift_assignments"))
        .prefetch_related(
            Prefetch(
                "attendance_days",
                queryset=AttendanceDay.objects.order_by("date", "pk"),
                to_attr="prefetched_attendance_days",
            )
        )
    )
    # Sort by completed / target ratio
    participants.sort(
        key=lambda p: (p.completed_shifts / p.target_shifts if p.target_shifts > 0 else 0, p.completed_shifts),
        reverse=True,
    )

    total_target = sum(p.target_shifts for p in participants)
    total_completed = sum(p.completed_shifts for p in participants)
    total_percent = int(total_completed / total_target * 100) if total_target > 0 else 0

    return render(
        request,
        "billing/shift_report.html",
        {
            "camp": camp,
            "participants": participants,
            "total_target": total_target,
            "total_completed": total_completed,
            "total_percent": total_percent,
        },
    )


@editor_required
def shift_templates_manage(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    return _render_shift_templates(request, camp, DailyShiftTemplateForm())


def _render_shift_templates(request, camp, form):
    if form.errors:
        _focus_first_error(form)
    return render(
        request,
        "billing/shift_templates_manage.html",
        {"camp": camp, "templates": camp.daily_shift_templates.all(), "form": form},
        status=422 if form.errors else 200,
    )


@editor_required
def shift_template_create(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    if request.method == "POST":
        form = DailyShiftTemplateForm(request.POST)
        if not form.is_valid():
            return _render_shift_templates(request, camp, form)
        template = form.save(commit=False)
        template.camp = camp
        template.save()
        messages.success(request, "Dienstvorlage angelegt.")
    return redirect("shift-templates-manage", camp_id=camp.pk)


@editor_required
def shift_template_edit(request, template_id):
    template = get_object_or_404(DailyShiftTemplate, pk=template_id)
    if request.method == "POST":
        form = DailyShiftTemplateForm(request.POST, instance=template)
        if not form.is_valid():
            return _render_shift_templates(request, template.camp, form)
        form.save()
        messages.success(request, "Dienstvorlage aktualisiert.")
    return redirect("shift-templates-manage", camp_id=template.camp_id)


@editor_required
@require_POST
def shift_templates_generate(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)

    if not camp.starts_on or not camp.ends_on:
        messages.error(
            request,
            "Das Lager hat kein Start- oder Enddatum. Bitte setze diese zuerst in den Lagereinstellungen, "
            "bevor du Dienste generierst.",
        )
        return redirect("shift-templates-manage", camp_id=camp.pk)

    generated_count, skipped_count = generate_shifts_from_templates(camp.daily_shift_templates.all())
    messages.success(request, f"{generated_count} Dienste generiert, {skipped_count} übersprungen.")
    return redirect("shift-templates-manage", camp_id=camp.pk)


@editor_required
def shift_create(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    form = ShiftForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            shift = form.save(commit=False)
            shift.camp = camp
            shift.save()
        messages.success(request, "Dienst wurde angelegt.")
        return redirect("shift-manage", camp_id=camp.pk)
    return render(request, "billing/form.html", {"form": form, "title": "Dienst anlegen", "camp": camp})


def _shift_edit_context(request: HttpRequest, shift: Shift, form: ShiftForm) -> dict[str, Any]:
    """Build bounded, camp-scoped staffing data for the shift edit page."""
    assignments = list(
        shift.assignments.select_related("participant", "family_member").order_by(
            "participant__last_name",
            "participant__first_name",
            "family_member__last_name",
            "family_member__first_name",
            "pk",
        )
    )
    shift_is_historical = shift.date < timezone.localdate()
    for assignment in assignments:
        assignment.requires_historical_confirmation = (  # type: ignore[attr-defined]
            shift_is_historical or assignment.participant.status == Participant.Status.SETTLED
        )

    query = request.GET.get("q", "").strip()[:120]
    candidates: list[dict[str, Any]] = []
    can_manage_assignments = is_admin(request.user)
    if can_manage_assignments and query:
        name_filter = Q(first_name__icontains=query) | Q(last_name__icontains=query)
        assigned_tokens = {
            f"family-{assignment.family_member_id}"
            if assignment.family_member_id is not None
            else f"participant-{assignment.participant_id}"
            for assignment in assignments
        }
        participants = Participant.objects.filter(
            name_filter,
            camp=shift.camp,
            archived_at__isnull=True,
            status__in=[Participant.Status.ACTIVE, Participant.Status.REGISTERED],
            is_child=False,
        ).order_by("last_name", "first_name", "pk")[:50]
        family_members = (
            ParticipantFamilyMember.objects.filter(
                name_filter,
                guardian__camp=shift.camp,
                guardian__archived_at__isnull=True,
                guardian__status__in=[Participant.Status.ACTIVE, Participant.Status.REGISTERED],
                is_active=True,
                role=ParticipantFamilyMember.Role.COMPANION,
            )
            .select_related("guardian")
            .order_by("last_name", "first_name", "pk")[:50]
        )
        candidates.extend(
            {"token": f"participant-{participant.pk}", "name": participant.full_name, "kind": "Teilnehmer"}
            for participant in participants
            if f"participant-{participant.pk}" not in assigned_tokens
        )
        candidates.extend(
            {"token": f"family-{family_member.pk}", "name": family_member.full_name, "kind": "Begleitperson"}
            for family_member in family_members
            if f"family-{family_member.pk}" not in assigned_tokens
        )
        candidates.sort(key=lambda candidate: (candidate["name"].casefold(), candidate["token"]))
        candidates = candidates[:50]

    return {
        "form": form,
        "title": "Dienst bearbeiten",
        "camp": shift.camp,
        "shift": shift,
        "assignments": assignments,
        "assigned_count": len(assignments),
        "assignment_candidates": candidates,
        "assignment_query": query,
        "can_manage_assignments": can_manage_assignments,
        "shift_is_historical": shift_is_historical,
    }


@editor_required
def shift_edit(request, shift_id):
    shift = get_object_or_404(Shift.objects.select_related("camp"), pk=shift_id)
    form = ShiftForm(request.POST or None, instance=shift)
    if request.method == "POST":
        with transaction.atomic():
            locked_shift = Shift.objects.select_for_update().select_related("camp").get(pk=shift.pk)
            locked_shift._allow_capacity_override = True
            form = ShiftForm(request.POST, instance=locked_shift)
            if form.is_valid():
                new_required_slots = form.cleaned_data["required_slots"]
                try:
                    updated_shift = update_shift_capacity(
                        shift_id=locked_shift.pk,
                        required_slots=new_required_slots,
                        expected_revision=form.cleaned_data.get("assignment_revision"),
                        allow_over_capacity=form.cleaned_data["confirm_over_capacity"],
                        confirm_historical=form.cleaned_data["confirm_historical"],
                        changed_by=request.user,
                        effective_date=form.cleaned_data["date"],
                        audit_shift=form.instance,
                    )
                except ValidationError as error:
                    form.add_error(None, error)
                else:
                    form.instance.required_slots = updated_shift.required_slots
                    form.instance.assignment_revision = updated_shift.assignment_revision
                    form.save()
                    messages.success(request, "Dienst wurde gespeichert.")
                    return redirect("shift-manage", camp_id=locked_shift.camp.pk)
        shift = Shift.objects.select_related("camp").get(pk=shift_id)
    return render(request, "billing/shift_edit.html", _shift_edit_context(request, shift, form))


@admin_required
@require_POST
def shift_assignment_add(request, shift_id):
    """Add one explicitly selected identity to a shift."""
    shift = get_object_or_404(Shift, pk=shift_id)
    form = ShiftAssignmentAddForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Die Besetzungsanfrage ist ungültig.")
        return redirect("shift-edit", shift_id=shift.pk)
    try:
        add_shift_assignment(
            shift_id=shift.pk,
            identity_token=form.cleaned_data["identity_token"],
            expected_revision=form.cleaned_data["expected_revision"],
            allow_over_capacity=form.cleaned_data["allow_over_capacity"],
            confirm_historical=form.cleaned_data["confirm_historical"],
            changed_by=request.user,
        )
    except (ObjectDoesNotExist, ValidationError) as error:
        messages.error(
            request, "; ".join(error.messages) if isinstance(error, ValidationError) else "Ungültiger Dienst."
        )
    else:
        messages.success(request, "Ausführende Person wurde eingetragen.")
    target = reverse("shift-edit", args=[shift.pk])
    query = form.cleaned_data["q"].strip()
    return redirect(f"{target}?{urlencode({'q': query})}" if query else target)


@admin_required
@require_POST
def shift_assignment_remove(request, shift_id, assignment_id):
    """Remove one exact assignment from a shift."""
    shift = get_object_or_404(Shift, pk=shift_id)
    form = ShiftAssignmentRemoveForm(request.POST)
    if not form.is_valid():
        if "confirm_removal" in form.errors:
            messages.error(request, "Bitte die Entfernung ausdrücklich bestätigen.")
        else:
            messages.error(request, "Die Besetzungsanfrage ist ungültig.")
        return redirect("shift-edit", shift_id=shift.pk)
    try:
        remove_shift_assignment(
            shift_id=shift.pk,
            assignment_id=assignment_id,
            expected_revision=form.cleaned_data["expected_revision"],
            confirm_historical=form.cleaned_data["confirm_historical"],
            changed_by=request.user,
        )
    except (ObjectDoesNotExist, ValidationError) as error:
        messages.error(
            request, "; ".join(error.messages) if isinstance(error, ValidationError) else "Ungültige Zuordnung."
        )
    else:
        messages.success(request, "Ausführende Person wurde ausgetragen.")
    return redirect("shift-edit", shift_id=shift.pk)


@editor_required
@require_POST
def shift_delete(request, shift_id):
    shift = get_object_or_404(Shift.objects.select_related("camp"), pk=shift_id)
    camp_id = shift.camp_id
    with transaction.atomic():
        shift.delete()
    messages.success(request, "Dienst wurde gelöscht.")
    return redirect("shift-manage", camp_id=camp_id)


@editor_required
@require_POST
def shift_bulk_delete(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    raw_shift_ids = request.POST.getlist("shift_ids")
    if not raw_shift_ids:
        messages.warning(request, "Es wurden keine Dienste zum Löschen ausgewählt.")
        return redirect("shift-manage", camp_id=camp.pk)
    parsed_shift_ids = [_positive_int_or_none(raw_shift_id) for raw_shift_id in raw_shift_ids]
    if any(shift_id is None for shift_id in parsed_shift_ids):
        messages.error(request, "Die Dienstauswahl enthält einen ungültigen Eintrag.")
        return redirect("shift-manage", camp_id=camp.pk)
    shift_ids = [shift_id for shift_id in parsed_shift_ids if shift_id is not None]

    with transaction.atomic():
        deleted_count, _ = Shift.objects.filter(camp=camp, pk__in=shift_ids).delete()

    if deleted_count > 0:
        messages.success(request, f"{deleted_count} Dienst(e) wurde(n) gelöscht.")
    else:
        messages.warning(request, "Es wurden keine passenden Dienste gefunden.")

    return redirect("shift-manage", camp_id=camp.pk)


@editor_required
def camp_expenses(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    return _render_camp_expenses(request, camp)


def _render_camp_expenses(request, camp, *, rejection=None, reason_error=""):
    expenses = camp.expenses.select_related("participant", "approved_by")
    pending_expenses = _annotate_receipt_preview(expenses.filter(status=Expense.Status.PENDING))
    approved_expenses = _annotate_receipt_preview(
        expenses.filter(status=Expense.Status.APPROVED).order_by(F("approved_at").desc(nulls_last=True), "-pk")
    )
    return render(
        request,
        "billing/camp_expenses.html",
        {
            "camp": camp,
            "pending_expenses": pending_expenses,
            "approved_expenses": approved_expenses,
            "rejection": rejection,
            "reason_error": reason_error,
        },
        status=422 if reason_error else 200,
    )


@editor_required
def expense_create(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    form = ExpenseForm(request.POST or None, request.FILES or None)
    form.fields["participant"].queryset = Participant.objects.filter(camp=camp, archived_at__isnull=True)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                expense = form.save(commit=False)
                expense.camp = camp
                save_expense(expense)
        except ExpenseReceiptStorageError:
            form.add_error("receipt", "Der Rechnungsbeleg konnte nicht gespeichert werden.")
        else:
            messages.success(request, "Auslage wurde gespeichert.")
            return _billing_saved(request, camp)
    return _billing_form(request, camp, form, "Auslage erfassen")


def expense_receipt_download(request: HttpRequest, expense_id: int) -> HttpResponseBase:
    """Return an uploaded expense receipt when the requester may inspect it.

    Editors may inspect receipts in the administrative expenses view.
    Kiosk participants may only download receipts attached to their own expense
    requests, keeping uploaded billing files out of unauthenticated public URLs.
    """
    expense = get_object_or_404(Expense.objects.select_related("participant"), pk=expense_id)
    participant = _kiosk_participant(request)
    active_family_member = _kiosk_family_member(request, participant) if participant is not None else None
    can_view_own_receipt = (
        participant is not None and active_family_member is None and expense.participant_id == participant.pk
    )
    if not can_view_own_receipt and not is_editor(request.user):
        raise Http404("Rechnungsbeleg wurde nicht gefunden.")
    if not expense.receipt:
        raise Http404("Kein Rechnungsbeleg vorhanden.")

    receipt_name = expense.receipt.name
    if not receipt_name:
        raise Http404("Kein Rechnungsbeleg vorhanden.")

    if not expense.receipt.storage.exists(receipt_name):
        logger.warning(
            "expense_receipt_file_missing",
            extra={"expense_id": expense.pk},
        )
        raise Http404("Rechnungsbeleg wurde nicht gefunden.")

    receipt_filename = receipt_name.rsplit("/", 1)[-1]
    preview_content_types = {
        ".pdf": "application/pdf",
        ".jpeg": "image/jpeg",
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".heic": "image/heic",
    }
    content_type = preview_content_types.get(
        "." + receipt_filename.rsplit(".", 1)[-1].lower() if "." in receipt_filename else "",
        "application/octet-stream",
    )
    as_attachment = content_type == "application/octet-stream"

    try:
        receipt_file = expense.receipt.open("rb")
    except ReceiptDecryptionError:
        logger.error(
            "expense_receipt_decryption_failed",
            extra={"expense_id": expense.pk},
        )
        return HttpResponse(
            "Der gespeicherte Rechnungsbeleg konnte nicht entschlüsselt werden.",
            status=500,
            content_type="text/plain; charset=utf-8",
        )
    except (OSError, SuspiciousOperation):
        logger.warning(
            "expense_receipt_file_missing",
            extra={"expense_id": expense.pk},
        )
        raise Http404("Rechnungsbeleg wurde nicht gefunden.") from None

    response = FileResponse(
        receipt_file,
        as_attachment=as_attachment,
        content_type=content_type,
        filename=receipt_filename,
    )
    response["Cache-Control"] = "private, no-store"
    if content_type == "application/pdf":
        response["X-Frame-Options"] = "SAMEORIGIN"
        response["Content-Security-Policy"] = PDF_PREVIEW_CONTENT_SECURITY_POLICY
    return response


@editor_required
def shared_expense_approve(request, expense_id):
    expense = get_object_or_404(Expense, pk=expense_id, status=Expense.Status.PENDING)
    camp = expense.camp

    form = SharedExpenseApprovalForm(request.POST or None, camp=camp)
    if request.method == "POST" and form.is_valid():
        from .services import approve_shared_expense

        allocation_method = form.cleaned_data["allocation_method"]
        participant_ids = [int(pid) for pid in form.cleaned_data.get("participant_ids", [])]
        cost_center = form.cleaned_data.get("cost_center", "")

        try:
            approve_shared_expense(
                expense,
                approved_by=request.user,
                participant_ids=participant_ids,
                allocation_method=allocation_method,
                cost_center=cost_center,
            )
            messages.success(request, "Gemeinschaftsausgabe genehmigt.")
        except ValidationError as e:
            messages.error(request, e.message)
            return redirect("shared-expense-approve", expense_id=expense.pk)

        return redirect("camp-expenses", camp_id=camp.pk)

    return render(
        request,
        "billing/shared_expense_approve.html",
        {
            "form": form,
            "title": f"Umlage genehmigen: {expense.description}",
            "expense": _annotate_receipt_preview([expense])[0],
            "camp": camp,
            "cancel_url": reverse("camp-expenses", args=[camp.pk]),
        },
    )


@editor_required
@require_POST
def shared_expense_reject(request, expense_id):
    expense = get_object_or_404(Expense, pk=expense_id, status=Expense.Status.PENDING)
    rejection_reason = request.POST.get("rejection_reason", "")
    from .services import reject_shared_expense

    try:
        reject_shared_expense(expense, rejected_by=request.user, rejection_reason=rejection_reason)
    except (ValidationError, Expense.DoesNotExist) as error:
        if isinstance(error, ValidationError) and error.code == "missing_reason":
            return _render_camp_expenses(request, expense.camp, rejection=expense, reason_error=error.message)
        messages.error(request, "Die Ausgabe wurde zwischenzeitlich bearbeitet. Bitte prüfe den aktuellen Stand.")
    else:
        messages.success(request, f"Antrag abgelehnt: {expense.description}")
    return redirect("camp-expenses", camp_id=expense.camp.pk)


@editor_required
def participant_import_template_view(request, camp_id):
    from .exporters import participant_import_template_response

    return participant_import_template_response()


@editor_required
def participant_import(request, camp_id):
    camp = get_object_or_404(Camp, pk=camp_id)
    form = ParticipantImportForm()
    rows = None
    confirm = request.method == "POST" and bool(request.POST.get("confirm"))

    if confirm:
        try:
            rows = decode_import_preview_token(
                request.POST.get("rows", ""),
                camp_id=camp.pk,
                user_id=request.user.pk,
            )
        except ImportPreviewTokenError:
            messages.error(
                request,
                "Die Importvorschau ist abgelaufen oder ungültig. Bitte lade die Datei erneut hoch.",
            )
            return redirect("participant-import", camp_id=camp.pk)
    elif request.method == "POST":
        form = ParticipantImportForm(request.POST, request.FILES)
        if form.is_valid():
            upload = form.cleaned_data["file"]
            try:
                rows = preview_participants(upload.file, upload.name)
            except ValidationError as error:
                messages.error(request, "; ".join(error.messages))
                return redirect("participant-import", camp_id=camp.pk)

    # Older previews can still contain invalid rows. Never import an empty selection.
    valid_rows = [row for row in rows or [] if row.valid]
    if confirm and valid_rows:
        try:
            saved = save_participants(camp, valid_rows, allow_admin_fields=is_admin(request.user))
        except ValidationError as error:
            messages.error(request, "; ".join(error.messages))
            return redirect("participant-import", camp_id=camp.pk)
        count = len({participant.pk for participant in saved})
        messages.success(
            request, "1 Teilnehmer wurde importiert." if count == 1 else f"{count} Teilnehmer wurden importiert."
        )
        return redirect("camp-detail", camp_id=camp.pk)

    preview = describe_import(camp, rows or [])
    has_admin_fields = any(not ADMIN_ONLY_IMPORT_FIELDS.isdisjoint(row.provided_fields) for row in valid_rows)
    signed_rows = None
    if valid_rows and not preview.has_archived:
        signed_rows = encode_import_preview_token(valid_rows, camp_id=camp.pk, user_id=request.user.pk)
    return render(
        request,
        "billing/import_preview.html",
        {
            "camp": camp,
            "form": form,
            "required_columns": REQUIRED_PARTICIPANT_COLUMNS.values(),
            "rows": rows,
            "preview": preview,
            "has_duplicates": preview.person_count < len(valid_rows),
            "skips_admin_fields": has_admin_fields and not is_admin(request.user),
            "valid_count": len(valid_rows),
            "invalid_count": len(rows or []) - len(valid_rows),
            "signed_rows": signed_rows,
        },
        status=400 if confirm else 200,
    )


@editor_required
@require_GET
def camp_downloads(request: HttpRequest, camp_id: int) -> HttpResponse:
    """List available downloads for a single camp without generating files."""
    camp = get_object_or_404(Camp, pk=camp_id)
    return render(request, "billing/camp_downloads.html", {"camp": camp})


@editor_required
def export_settlements_csv(request, camp_id):
    return camp_settlement_csv(get_object_or_404(Camp, pk=camp_id))


@editor_required
def export_drinks_csv(request, camp_id):
    return drink_entries_csv(get_object_or_404(Camp, pk=camp_id))


@editor_required
def export_workbook(request, camp_id):
    return camp_workbook_response(
        get_object_or_404(Camp, pk=camp_id),
        use_product_filename=request.GET.get("filename") == "camptower",
        include_contact_pii=is_admin(request.user),
    )


@editor_required
def export_participant_pdf(request, participant_id):
    return participant_pdf_response(get_object_or_404(Participant, pk=participant_id))


def _kiosk_participant_from_session(request, session_key):
    participant_id = request.session.get(session_key)
    if not participant_id:
        return None
    participant = (
        Participant.objects.select_related("camp", "pin")
        .prefetch_related(
            Prefetch(
                "attendance_days",
                queryset=AttendanceDay.objects.order_by("date", "pk"),
                to_attr="prefetched_attendance_days",
            )
        )
        .filter(pk=participant_id, camp__is_active=True, archived_at__isnull=True)
        .first()
    )
    if participant is not None:
        family_member_id = request.session.get(KIOSK_FAMILY_MEMBER_SESSION_KEY)
        if family_member_id and _kiosk_family_member_from_session(request, participant) is None:
            _clear_kiosk_session(request)
            return None
        fingerprint = request.session.get(KIOSK_PIN_FINGERPRINT_SESSION_KEY)
        if not family_member_id and (not fingerprint or fingerprint != kiosk_pin_fingerprint(participant.pin.pin_hash)):
            _clear_kiosk_session(request)
            return None
    return participant


def _kiosk_family_member_from_session(request, participant):
    family_member_id = request.session.get(KIOSK_FAMILY_MEMBER_SESSION_KEY)
    if not family_member_id or participant is None:
        return None
    family_member = (
        ParticipantFamilyMember.objects.select_related("guardian", "guardian__camp", "pin")
        .filter(
            pk=family_member_id,
            guardian=participant,
            guardian__camp__is_active=True,
            guardian__archived_at__isnull=True,
            role=ParticipantFamilyMember.Role.COMPANION,
            is_active=True,
        )
        .first()
    )
    if family_member is None:
        request.session.pop(KIOSK_FAMILY_MEMBER_SESSION_KEY, None)
    else:
        fingerprint = request.session.get(KIOSK_PIN_FINGERPRINT_SESSION_KEY)
        if not fingerprint or fingerprint != kiosk_pin_fingerprint(family_member.pin.pin_hash):
            _clear_kiosk_session(request)
            return None
    return family_member


def _participant_historic_settlements(participant: Participant):
    """Retrieve finalized settlements owned by this participant in the current camp."""
    return (
        Settlement.objects.filter(
            participant=participant,
            run__camp_id=participant.camp_id,
        )
        .select_related("run", "run__camp", "participant", "participant__camp")
        .order_by("-created_at")
    )


def kiosk_settlement_pdf(request, settlement_id, kiosk_mode="private"):
    """Download a finalized current-camp invoice owned by the actor or an accepted partner."""
    _activate_kiosk_mode(request, kiosk_mode)
    participant = _kiosk_participant(request)
    if participant is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    if _kiosk_family_member(request, participant) is not None:
        return HttpResponseForbidden("Begleitpersonen dürfen keine Abrechnungen herunterladen.")

    if not participant.camp.show_kiosk_invoices:
        return HttpResponseForbidden("Rechnungen sind im Kiosk deaktiviert.")

    snapshot = get_object_or_404(
        Settlement.objects.select_related("run", "run__camp", "participant"),
        pk=settlement_id,
        run__isnull=False,
    )

    if snapshot.run.camp_id != participant.camp_id:
        return HttpResponseForbidden("Zugriff verweigert.")
    if (
        snapshot.participant_id != participant.pk
        and _accepted_booking_link_between(
            participant,
            snapshot.participant,
        )
        is None
    ):
        return HttpResponseForbidden("Zugriff verweigert.")

    return settlement_snapshot_pdf_response(snapshot)


def kiosk_current_settlement_pdf(request, kiosk_mode="private"):
    """Allow logged-in kiosk participants to download their live current settlement PDF."""
    _activate_kiosk_mode(request, kiosk_mode)
    participant = _kiosk_participant(request)
    if participant is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    if _kiosk_family_member(request, participant) is not None:
        return HttpResponseForbidden("Begleitpersonen dürfen keine Abrechnungen herunterladen.")

    if not participant.camp.show_kiosk_invoices:
        return HttpResponseForbidden("Rechnungen sind im Kiosk deaktiviert.")

    return participant_pdf_response(participant)


def kiosk_participant_current_settlement_pdf(
    request,
    participant_id,
    kiosk_mode="private",
):
    """Download a live invoice for the actor or one accepted same-camp partner."""
    _activate_kiosk_mode(request, kiosk_mode)
    actor = _kiosk_participant(request)
    if actor is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    if _kiosk_family_member(request, actor) is not None:
        return HttpResponseForbidden("Begleitpersonen dürfen keine Abrechnungen herunterladen.")
    if not actor.camp.show_kiosk_invoices:
        return HttpResponseForbidden("Rechnungen sind im Kiosk deaktiviert.")

    target = (
        Participant.objects.select_related("camp")
        .filter(
            pk=participant_id,
            camp=actor.camp,
            camp__is_active=True,
            archived_at__isnull=True,
        )
        .first()
    )
    if target is None:
        return HttpResponseForbidden("Zugriff verweigert.")
    if target.pk != actor.pk and _accepted_booking_link_between(actor, target) is None:
        return HttpResponseForbidden("Zugriff verweigert.")
    return participant_pdf_response(target)


def _render_kiosk_login(
    request: HttpRequest,
    kiosk_mode: str,
    *,
    form: KioskLoginForm | None = None,
    enrollment_form: KioskSelfEnrollmentForm | None = None,
    status: int = 200,
) -> HttpResponse:
    """Render one kiosk login page with optional bound forms."""
    camp = Camp.objects.filter(is_active=True).first()
    is_pre_camp = camp.is_pre_camp() if camp else False
    is_post_camp = camp.is_post_camp() if camp else False
    days_until_start = camp.days_until_start() if camp else None

    return render(
        request,
        "billing/kiosk_login.html",
        {
            "form": form or KioskLoginForm(),
            "enrollment_form": enrollment_form or KioskSelfEnrollmentForm(camp=camp, auto_id="id_enrollment_%s"),
            "camp": camp,
            "is_pre_camp": is_pre_camp,
            "is_post_camp": is_post_camp,
            "days_until_start": days_until_start,
            **_kiosk_context(kiosk_mode, camp=camp),
            "kiosk_autologout": False,
        },
        status=status,
    )


def kiosk_login(request, kiosk_mode="private"):
    """Authenticate a participant in a private or central kiosk session."""
    _activate_kiosk_mode(request, kiosk_mode)
    if request.session.get(KIOSK_PARTICIPANT_SESSION_KEY):
        if _kiosk_participant(request) is not None:
            return redirect(_kiosk_route(kiosk_mode, "home"))
        request.session.pop(KIOSK_PARTICIPANT_SESSION_KEY, None)
        request.session.pop(KIOSK_FAMILY_MEMBER_SESSION_KEY, None)

    form = KioskLoginForm(
        request.POST or None,
        kiosk_client_key=kiosk_client_key(request),
        kiosk_grant_key=getattr(request, "kiosk_grant_key", ""),
    )
    if request.method == "POST" and form.is_valid():
        request.session.cycle_key()
        # An older tab (including the central kiosk timer) must not act as the new identity.
        rotate_token(request)
        request.session[KIOSK_PARTICIPANT_SESSION_KEY] = form.cleaned_data["participant"].pk
        family_member = form.cleaned_data.get("family_member")
        if family_member is not None:
            request.session[KIOSK_FAMILY_MEMBER_SESSION_KEY] = family_member.pk
            request.session[KIOSK_PIN_FINGERPRINT_SESSION_KEY] = kiosk_pin_fingerprint(family_member.pin.pin_hash)
        else:
            request.session.pop(KIOSK_FAMILY_MEMBER_SESSION_KEY, None)
            request.session[KIOSK_PIN_FINGERPRINT_SESSION_KEY] = kiosk_pin_fingerprint(
                form.cleaned_data["participant"].pin.pin_hash
            )
        if kiosk_mode == "private":
            request.session.set_expiry(None)
        messages.success(request, "Du bist im Kiosk angemeldet.")
        return redirect(_kiosk_route(kiosk_mode, "home"))

    return _render_kiosk_login(request, kiosk_mode, form=form)


@require_POST
def kiosk_self_register(request, kiosk_mode="private"):
    """Handle self-registration submission from Kiosk login page."""
    _activate_kiosk_mode(request, kiosk_mode)
    camp = Camp.objects.filter(is_active=True).first()
    if not camp:
        messages.error(request, "Derzeit ist kein aktives Fliegerlager konfiguriert.")
        return redirect(_kiosk_route(kiosk_mode, "login"))
    if denied := _feature_denied(camp, "self_registration"):
        return access_denied(request, detail=denied)
    if camp.is_post_camp():
        messages.error(request, "Das Lager ist beendet. Eine Registrierung ist nicht mehr möglich.")
        return redirect(_kiosk_route(kiosk_mode, "login"))

    form = KioskSelfEnrollmentForm(request.POST, camp=camp, auto_id="id_enrollment_%s")
    access = getattr(request, "kiosk_access", None)
    if access is None:
        return access_denied(request, detail="Gültiger Lagerzugang erforderlich.")
    if not consume_kiosk_registration_attempt(request, access):
        logger.warning("kiosk_self_registration_rate_limited", extra={"camp_id": camp.pk})
        form.add_error(None, "Zu viele Registrierungsversuche. Bitte versuche es später erneut.")
        response = _render_kiosk_login(
            request,
            kiosk_mode,
            enrollment_form=form,
            status=429,
        )
        response["Retry-After"] = str(settings.KIOSK_REGISTRATION_ATTEMPT_WINDOW)
        return response

    if form.is_valid():
        first_name = form.cleaned_data["first_name"].strip()
        last_name = form.cleaned_data["last_name"].strip()

        if Participant.objects.filter(camp=camp, first_name__iexact=first_name, last_name__iexact=last_name).exists():
            messages.error(
                request,
                f"Ein Teilnehmer mit dem Namen '{first_name} {last_name}' existiert bereits in diesem Fliegerlager.",
            )
            return redirect(_kiosk_route(kiosk_mode, "login"))

        with transaction.atomic():
            locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(pk=camp.pk)
            if not feature_enabled(locked_camp, "self_registration"):
                return access_denied(request, detail="Diese Funktion ist für dieses Lager nicht freigegeben.")
            if Participant.objects.filter(
                camp=locked_camp, first_name__iexact=first_name, last_name__iexact=last_name
            ).exists():
                messages.error(
                    request,
                    f"Ein Teilnehmer mit dem Namen '{first_name} {last_name}' "
                    "existiert bereits in diesem Fliegerlager.",
                )
                return redirect(_kiosk_route(kiosk_mode, "login"))
            participant = form.save(commit=False)
            participant.camp = locked_camp
            participant.status = Participant.Status.PENDING_APPROVAL
            participant.save()
            participant.pin.set_pin(form.cleaned_data["pin"])
            participant.pin.save()
            transaction.on_commit(partial(_notify_participant_registration_submitted_by_id, participant.pk))

        messages.success(
            request,
            f"Vielen Dank, {first_name}! Deine Registrierung wurde eingereicht. "
            "Die Lagerleitung muss deine Registrierung noch freigeben, bevor du dich anmelden kannst.",
        )
        return redirect(_kiosk_route(kiosk_mode, "login"))

    # Show the validation summary once, inside the open registration form.
    return _render_kiosk_login(
        request,
        kiosk_mode,
        enrollment_form=form,
        status=400,
    )


@require_POST
def kiosk_logout(request, kiosk_mode="private"):
    """Clear the active kiosk identity while preserving the selected device mode."""
    _activate_kiosk_mode(request, kiosk_mode)
    from .offline_shifts import revoke_catalogs

    if kiosk_mode == "private" and request.session.get(KIOSK_PARTICIPANT_SESSION_KEY):
        with transaction.atomic():
            revoke_catalogs(request)
            _clear_kiosk_session(request)
            request.session.save()
    else:
        _clear_kiosk_session(request)
    messages.success(request, "Du wurdest vom Kiosk abgemeldet.")
    return redirect(_kiosk_route(kiosk_mode, "login"))


def _kiosk_participant(request):
    return _kiosk_participant_from_session(request, KIOSK_PARTICIPANT_SESSION_KEY)


def _kiosk_family_member(request, participant):
    return _kiosk_family_member_from_session(request, participant)


def _accepted_booking_links(participant):
    if not feature_enabled(participant.camp, "partners"):
        return ParticipantBookingLink.objects.none()
    return ParticipantBookingLink.objects.select_related("inviter", "invitee").filter(
        Q(inviter=participant, invitee__camp_id=participant.camp_id)
        | Q(invitee=participant, inviter__camp_id=participant.camp_id),
        status=ParticipantBookingLink.Status.ACCEPTED,
        inviter__camp__is_active=True,
        invitee__camp__is_active=True,
        inviter__archived_at__isnull=True,
        invitee__archived_at__isnull=True,
    )


def _accepted_booking_link_between(
    participant: Participant,
    target: Participant,
) -> ParticipantBookingLink | None:
    """Return the current same-camp partner authorization between two accounts."""
    if not feature_enabled(participant.camp, "partners"):
        return None
    if participant.pk == target.pk or participant.camp_id != target.camp_id:
        return None
    links = ParticipantBookingLink.objects.select_related("inviter", "invitee").filter(
        Q(inviter=participant, invitee=target) | Q(inviter=target, invitee=participant),
        status=ParticipantBookingLink.Status.ACCEPTED,
        inviter__camp=participant.camp,
        invitee__camp=participant.camp,
        inviter__camp__is_active=True,
        invitee__camp__is_active=True,
        inviter__archived_at__isnull=True,
        invitee__archived_at__isnull=True,
    )
    return links.order_by("pk").first()


def _lock_booking_authorization_dependencies(
    participants: Iterable[Participant],
    family_members: Iterable[ParticipantFamilyMember | None] = (),
    *,
    camp: Camp,
) -> tuple[Camp, dict[int, Participant], dict[int, ParticipantFamilyMember]]:
    """Lock the camp, then revalidate every submitted identity snapshot."""
    participant_snapshots_by_id: dict[int, list[Participant]] = {}
    for participant in participants:
        participant_snapshots_by_id.setdefault(participant.pk, []).append(participant)
    participant_ids = sorted(participant_snapshots_by_id)
    family_member_snapshots_by_id: dict[int, list[ParticipantFamilyMember]] = {}
    for family_member in family_members:
        if family_member is not None:
            family_member_snapshots_by_id.setdefault(family_member.pk, []).append(family_member)
    family_member_ids = sorted(family_member_snapshots_by_id)
    locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(pk=camp.pk)
    locked_participants = {
        participant.pk: participant
        for participant in Participant.objects.select_for_update(of=("self",), no_key=True)
        .filter(pk__in=participant_ids)
        .order_by("pk")
    }
    for participant_id, submitted_snapshots in participant_snapshots_by_id.items():
        locked_participant = locked_participants.get(participant_id)
        if locked_participant is None:
            continue
        if (
            locked_participant.camp_id != locked_camp.pk
            or locked_participant.archived_at is not None
            or any(
                locked_participant.is_child != submitted_participant.is_child
                or locked_participant.is_companion != submitted_participant.is_companion
                for submitted_participant in submitted_snapshots
            )
        ):
            locked_participants.pop(participant_id)
    locked_family_members = {}
    if family_member_ids:
        locked_family_members = {
            family_member.pk: family_member
            for family_member in ParticipantFamilyMember.objects.select_for_update(of=("self",), no_key=True)
            .select_related("guardian")
            .filter(pk__in=family_member_ids)
            .order_by("pk")
        }
    for family_member_id, submitted_family_member_snapshots in family_member_snapshots_by_id.items():
        locked_family_member = locked_family_members.get(family_member_id)
        if locked_family_member is None:
            continue
        if (
            not locked_family_member.is_active
            or any(
                locked_family_member.guardian_id != submitted_family_member.guardian_id
                or locked_family_member.role != submitted_family_member.role
                for submitted_family_member in submitted_family_member_snapshots
            )
            or locked_family_member.guardian_id not in locked_participants
        ):
            raise PermissionDenied("Das Familienmitglied ist nicht mehr verfügbar.")
    if not locked_camp.is_active:
        return locked_camp, {}, {}
    return locked_camp, locked_participants, locked_family_members


def _lock_booking_link_participant_pair(
    participant: Participant,
    target: Participant,
) -> tuple[Camp, dict[int, Participant]]:
    """Lock the camp and an unordered participant pair before changing its links."""
    expected_participant_ids = {participant.pk, target.pk}
    locked_camp, locked_participants, _locked_family_members = _lock_booking_authorization_dependencies(
        [participant, target],
        camp=participant.camp,
    )
    if len(expected_participant_ids) != 2 or set(locked_participants) != expected_participant_ids:
        return locked_camp, {}
    return locked_camp, locked_participants


def _lock_accepted_booking_links(
    participant: Participant,
    targets: Iterable[Participant],
    *,
    family_members: Iterable[ParticipantFamilyMember | None] = (),
    dependencies_locked: bool = False,
) -> dict[int, ParticipantBookingLink]:
    """Lock required FK targets, then partner authorizations, in stable order."""
    targets_by_id = {target.pk: target for target in targets if target.pk != participant.pk}
    target_ids = sorted(targets_by_id)
    family_members_by_id = {
        family_member.pk: family_member for family_member in family_members if family_member is not None
    }
    if not dependencies_locked:
        expected_participant_ids = {participant.pk, *target_ids}
        locked_camp, locked_participants, locked_family_members = _lock_booking_authorization_dependencies(
            [participant, *targets_by_id.values()],
            family_members_by_id.values(),
            camp=participant.camp,
        )
        if set(locked_participants) != expected_participant_ids or set(locked_family_members) != set(
            family_members_by_id
        ):
            raise PermissionDenied("Die Partner-Vollmacht ist nicht mehr aktiv.")
    else:
        locked_camp = participant.camp
    if target_ids and not feature_enabled(locked_camp, "partners"):
        raise PermissionDenied("Diese Funktion ist für dieses Lager nicht freigegeben.")
    if not target_ids:
        return {}
    booking_links = list(
        ParticipantBookingLink.objects.select_for_update(of=("self",))
        .select_related("inviter", "invitee")
        .filter(
            Q(inviter=participant, invitee_id__in=target_ids) | Q(invitee=participant, inviter_id__in=target_ids),
            status=ParticipantBookingLink.Status.ACCEPTED,
            inviter__camp_id=participant.camp_id,
            invitee__camp_id=participant.camp_id,
            inviter__camp__is_active=True,
            invitee__camp__is_active=True,
            inviter__archived_at__isnull=True,
            invitee__archived_at__isnull=True,
        )
        .order_by("pk")
    )
    booking_links_by_target_id: dict[int, ParticipantBookingLink] = {}
    for booking_link in booking_links:
        target_id = booking_link.invitee_id if booking_link.inviter_id == participant.pk else booking_link.inviter_id
        booking_links_by_target_id.setdefault(target_id, booking_link)
    if set(booking_links_by_target_id) != set(target_ids):
        raise PermissionDenied("Die Partner-Vollmacht ist nicht mehr aktiv.")
    return booking_links_by_target_id


def _linked_booking_participants(participant):
    attendance_prefetch = Prefetch(
        "attendance_days",
        queryset=AttendanceDay.objects.order_by("date", "pk"),
        to_attr="prefetched_attendance_days",
    )
    active_family_members = (
        ParticipantFamilyMember.objects.select_related("guardian")
        .filter(is_active=True)
        .order_by("last_name", "first_name")
    )
    linked_participants = list(
        Participant.objects.filter(
            Q(
                received_booking_links__inviter=participant,
                received_booking_links__status=ParticipantBookingLink.Status.ACCEPTED,
            )
            | Q(
                sent_booking_links__invitee=participant,
                sent_booking_links__status=ParticipantBookingLink.Status.ACCEPTED,
            ),
            camp=participant.camp,
            camp__is_active=True,
            archived_at__isnull=True,
        )
        .exclude(pk=participant.pk)
        .filter(
            ~Exists(
                CampFeatureOverride.objects.filter(
                    camp_id=OuterRef("camp_id"),
                    feature_id="partners",
                    enabled=False,
                )
            )
        )
        .select_related("camp")
        .distinct()
        .prefetch_related(
            attendance_prefetch,
            Prefetch(
                "family_members",
                queryset=active_family_members,
                to_attr="active_kiosk_family_members",
            ),
        )
        .order_by("last_name", "first_name", "pk")
    )
    _split_kiosk_attendance_records(participant)
    for linked_participant in linked_participants:
        _split_kiosk_attendance_records(
            linked_participant,
            getattr(linked_participant, "active_kiosk_family_members", ()),
        )
    return linked_participants


def _split_kiosk_attendance_records(
    participant: Participant,
    family_members: Iterable[ParticipantFamilyMember] = (),
) -> None:
    """Assign preloaded attendance records to their exact kiosk target objects."""
    records_by_family_member_id = getattr(participant, _KIOSK_FAMILY_ATTENDANCE_PREFETCH_ATTRIBUTE, None)
    if records_by_family_member_id is None:
        records = getattr(participant, _ATTENDANCE_PREFETCH_ATTRIBUTE, None)
        if records is None:
            records = list(AttendanceDay.objects.filter(participant=participant).order_by("date", "pk"))
        setattr(
            participant,
            _ATTENDANCE_PREFETCH_ATTRIBUTE,
            [record for record in records if record.family_member_id is None],
        )
        records_by_family_member_id = {}
        for record in records:
            if record.family_member_id is not None:
                records_by_family_member_id.setdefault(record.family_member_id, []).append(record)
        setattr(participant, _KIOSK_FAMILY_ATTENDANCE_PREFETCH_ATTRIBUTE, records_by_family_member_id)
    for member in family_members:
        setattr(member, _ATTENDANCE_PREFETCH_ATTRIBUTE, records_by_family_member_id.get(member.pk, []))


def _attach_kiosk_family_attendance(
    participant: Participant,
    family_members: Iterable[ParticipantFamilyMember],
) -> None:
    """Reuse the account-level attendance prefetch for independently loaded family rows."""
    _split_kiosk_attendance_records(participant)
    records_by_family_member_id = getattr(participant, _KIOSK_FAMILY_ATTENDANCE_PREFETCH_ATTRIBUTE)
    for member in family_members:
        setattr(member, _ATTENDANCE_PREFETCH_ATTRIBUTE, records_by_family_member_id.get(member.pk, []))


def _deduplicate_kiosk_targets(targets):
    seen_tokens = set()
    unique_targets = []
    for target in targets:
        if target["token"] in seen_tokens:
            continue
        seen_tokens.add(target["token"])
        unique_targets.append(target)
    return unique_targets


def _notify_booking_link_by_id(
    link_id: int,
    event: str,
    actor_id: int,
    actor_display_name: str,
) -> None:
    """Load committed link state before queuing its participant notification."""
    notify_booking_link(
        ParticipantBookingLink.objects.select_related("inviter", "invitee").get(pk=link_id),
        event=event,
        actor_id=actor_id,
        actor_display_name=actor_display_name,
    )


def _notify_kiosk_partner_action_by_id(audit_log_id: int) -> None:
    """Load one committed audit row before queuing its participant notification."""
    notify_kiosk_partner_action(
        KioskActionAuditLog.objects.select_related(
            "actor_participant",
            "actor_family_member",
            "target_participant",
            "target_family_member",
        ).get(pk=audit_log_id)
    )


@consent_gate_transaction
def kiosk_partner_activity(request, kiosk_mode="private"):
    """Show current-camp partner permissions and the shared activity trail."""
    _activate_kiosk_mode(request, kiosk_mode)
    participant = _kiosk_participant(request)
    if participant is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))

    actor_family_member = _kiosk_family_member(request, participant)
    booking_link_form = KioskBookingLinkInviteForm(inviter=participant, prefix="link")
    if request.method == "POST":
        if actor_family_member is not None:
            return access_denied(request, detail="Nur Hauptteilnehmer dürfen Partner-Vollmachten verwalten.")

        action = request.POST.get("action")
        if action in {"booking_link_invite", "booking_link_accept"}:
            if denied := _feature_denied(participant.camp, "partners"):
                return access_denied(request, detail=denied)
        if participant.camp.is_post_camp() and action != "booking_link_revoke":
            messages.error(request, "Das Lager ist beendet. Neue Partner-Vollmachten sind nicht mehr möglich.")
            return redirect(_kiosk_route(kiosk_mode, "partner-activity"))

        if action == "booking_link_invite":
            booking_link_form = KioskBookingLinkInviteForm(request.POST, inviter=participant, prefix="link")
            if booking_link_form.is_valid():
                invitee = booking_link_form.cleaned_data["participant"]
                booking_link = None
                with transaction.atomic():
                    locked_camp, locked_pair_participants = _lock_booking_link_participant_pair(participant, invitee)
                    if denied := _feature_denied(locked_camp, "partners"):
                        return access_denied(request, detail=denied)
                    locked_inviter = locked_pair_participants.get(participant.pk)
                    locked_invitee = locked_pair_participants.get(invitee.pk)
                    pair_is_active = (
                        locked_camp.is_active
                        and not locked_camp.is_post_camp()
                        and locked_inviter is not None
                        and locked_invitee is not None
                        and locked_inviter.archived_at is None
                        and locked_invitee.archived_at is None
                        and locked_inviter.camp_id == participant.camp_id
                        and locked_invitee.camp_id == participant.camp_id
                    )
                    pair_filter = Q(inviter_id=participant.pk, invitee_id=invitee.pk) | Q(
                        inviter_id=invitee.pk,
                        invitee_id=participant.pk,
                    )
                    active_link_exists = (
                        pair_is_active
                        and ParticipantBookingLink.objects.filter(
                            pair_filter,
                            status__in=[
                                ParticipantBookingLink.Status.PENDING,
                                ParticipantBookingLink.Status.ACCEPTED,
                            ],
                        ).exists()
                    )
                    if not pair_is_active:
                        booking_link_form.add_error(
                            "participant",
                            "Der Teilnehmer ist nicht mehr verfügbar.",
                        )
                    elif active_link_exists:
                        booking_link_form.add_error(
                            "participant",
                            "Zwischen diesen Teilnehmern besteht bereits eine offene Verknüpfung.",
                        )
                    else:
                        booking_link = ParticipantBookingLink.objects.create(
                            inviter=locked_inviter,
                            invitee=locked_invitee,
                        )
                        create_kiosk_action_audit_log(
                            camp=locked_camp,
                            actor_participant=locked_inviter,
                            target_participant=locked_invitee,
                            booking_link=booking_link,
                            action=KioskActionAuditLog.Action.LINK_INVITED,
                            description="Partner-Vollmacht angefragt.",
                            before={},
                            after={"status": booking_link.status},
                        )
                        transaction.on_commit(
                            partial(
                                _notify_booking_link_by_id,
                                booking_link.pk,
                                "invited",
                                locked_inviter.pk,
                                locked_inviter.full_name,
                            )
                        )
                if booking_link is not None:
                    messages.success(request, "Einladung zur Partner-Vollmacht wurde gesendet.")
                    return redirect(_kiosk_route(kiosk_mode, "partner-activity"))
        elif action in {"booking_link_accept", "booking_link_decline", "booking_link_revoke"}:
            link_id = _positive_int_or_none(request.POST.get("booking_link_id"))
            new_status_by_action = {
                "booking_link_accept": ParticipantBookingLink.Status.ACCEPTED,
                "booking_link_decline": ParticipantBookingLink.Status.DECLINED,
                "booking_link_revoke": ParticipantBookingLink.Status.REVOKED,
            }
            event_by_action = {
                "booking_link_accept": "accepted",
                "booking_link_decline": "declined",
                "booking_link_revoke": "revoked",
            }
            audit_action_by_action = {
                "booking_link_accept": KioskActionAuditLog.Action.LINK_ACCEPTED,
                "booking_link_decline": KioskActionAuditLog.Action.LINK_DECLINED,
                "booking_link_revoke": KioskActionAuditLog.Action.LINK_REVOKED,
            }
            success_message_by_action = {
                "booking_link_accept": "Partner-Vollmacht wurde angenommen.",
                "booking_link_decline": "Partner-Vollmacht wurde abgelehnt.",
                "booking_link_revoke": "Partner-Vollmacht wurde widerrufen.",
            }
            booking_link = None
            feature_denial: str | None = None
            candidate_link = (
                ParticipantBookingLink.objects.select_related("inviter", "invitee").filter(pk=link_id).first()
                if link_id is not None
                else None
            )
            candidate_other_participant = None
            if candidate_link is not None:
                if candidate_link.inviter_id == participant.pk:
                    candidate_other_participant = candidate_link.invitee
                elif candidate_link.invitee_id == participant.pk:
                    candidate_other_participant = candidate_link.inviter
            if candidate_other_participant is not None and candidate_other_participant.camp_id == participant.camp_id:
                with transaction.atomic():
                    locked_camp, locked_pair_participants = _lock_booking_link_participant_pair(
                        participant,
                        candidate_other_participant,
                    )
                    if action == "booking_link_accept":
                        feature_denial = _feature_denied(locked_camp, "partners")
                    if locked_pair_participants:
                        locked_participant = locked_pair_participants[participant.pk]
                        locked_other_participant = locked_pair_participants[candidate_other_participant.pk]
                        pair_filter = Q(
                            inviter_id=participant.pk,
                            invitee_id=candidate_other_participant.pk,
                        ) | Q(
                            inviter_id=candidate_other_participant.pk,
                            invitee_id=participant.pk,
                        )
                        active_pair_links = list(
                            ParticipantBookingLink.objects.select_for_update(of=("self",))
                            .select_related("inviter", "invitee")
                            .filter(
                                pair_filter,
                                status__in=[
                                    ParticipantBookingLink.Status.PENDING,
                                    ParticipantBookingLink.Status.ACCEPTED,
                                ],
                            )
                            .order_by("pk")
                        )
                        selected_link = next(
                            (pair_link for pair_link in active_pair_links if pair_link.pk == link_id),
                            None,
                        )
                        if selected_link is not None:
                            selected_other_participant = locked_other_participant
                            revoke_allowed = (
                                action == "booking_link_revoke"
                                and selected_link.status == ParticipantBookingLink.Status.ACCEPTED
                            )
                            response_allowed = (
                                action != "booking_link_revoke"
                                and selected_link.invitee_id == participant.pk
                                and selected_link.status == ParticipantBookingLink.Status.PENDING
                                and selected_link.inviter.camp_id == participant.camp_id
                                and locked_camp.is_active
                                and not locked_camp.is_post_camp()
                                and (action != "booking_link_accept" or feature_denial is None)
                                and locked_participant.archived_at is None
                                and locked_other_participant.archived_at is None
                            )
                            if selected_other_participant.camp_id == participant.camp_id and (
                                revoke_allowed or response_allowed
                            ):
                                booking_link = selected_link
                                before_status = booking_link.status
                                for pair_link in active_pair_links:
                                    next_status = None
                                    if action == "booking_link_revoke":
                                        next_status = ParticipantBookingLink.Status.REVOKED
                                    elif pair_link.pk == booking_link.pk:
                                        next_status = new_status_by_action[action]
                                    elif (
                                        action == "booking_link_accept"
                                        or pair_link.status == ParticipantBookingLink.Status.PENDING
                                    ):
                                        next_status = ParticipantBookingLink.Status.REVOKED
                                    if next_status is not None and pair_link.status != next_status:
                                        pair_link.status = next_status
                                        pair_link.save(update_fields=["status", "updated_at"])
                                booking_link.status = new_status_by_action[action]
                                create_kiosk_action_audit_log(
                                    camp=locked_camp,
                                    actor_participant=locked_participant,
                                    target_participant=selected_other_participant,
                                    booking_link=booking_link,
                                    action=audit_action_by_action[action],
                                    description=success_message_by_action[action],
                                    before={"status": before_status},
                                    after={"status": booking_link.status},
                                )
                                transaction.on_commit(
                                    partial(
                                        _notify_booking_link_by_id,
                                        booking_link.pk,
                                        event_by_action[action],
                                        locked_participant.pk,
                                        locked_participant.full_name,
                                    )
                                )
            if booking_link is not None:
                messages.success(request, success_message_by_action[action])
                return redirect(_kiosk_route(kiosk_mode, "partner-activity"))
            if feature_denial is not None:
                return access_denied(request, detail=feature_denial)
            messages.error(request, "Partner-Vollmacht wurde nicht gefunden.")

    pending_invites = participant.received_booking_links.select_related("inviter").filter(
        status=ParticipantBookingLink.Status.PENDING,
        inviter__camp=participant.camp,
        inviter__camp__is_active=True,
        inviter__archived_at__isnull=True,
    )
    sent_invites = participant.sent_booking_links.select_related("invitee").filter(
        status=ParticipantBookingLink.Status.PENDING,
        invitee__camp=participant.camp,
        invitee__camp__is_active=True,
        invitee__archived_at__isnull=True,
    )
    accepted_links = list(_accepted_booking_links(participant))
    partner_invoice_accounts = []
    if participant.camp.show_kiosk_invoices and actor_family_member is None:
        partners_by_id = {}
        for booking_link in accepted_links:
            partner = booking_link.invitee if booking_link.inviter_id == participant.pk else booking_link.inviter
            partners_by_id.setdefault(partner.pk, partner)
        partner_summaries = participant_kiosk_summaries(partners_by_id.values())
        settlements_by_participant = {partner_id: [] for partner_id in partners_by_id}
        for settlement in (
            Settlement.objects.filter(
                participant_id__in=partners_by_id,
                run__camp_id=participant.camp_id,
            )
            .select_related("run", "run__camp", "participant", "participant__camp")
            .order_by("-created_at")
        ):
            settlements_by_participant[settlement.participant_id].append(settlement)
        for partner in partners_by_id.values():
            settlements = [
                {
                    "snapshot": settlement,
                    "pdf_url": reverse(
                        _kiosk_route(kiosk_mode, "settlement-pdf"),
                        args=[settlement.pk],
                    ),
                }
                for settlement in settlements_by_participant[partner.pk]
            ]
            partner_invoice_accounts.append(
                {
                    "participant": partner,
                    "summary": partner_summaries[partner.pk],
                    "live_pdf_url": reverse(
                        _kiosk_route(kiosk_mode, "participant-current-settlement-pdf"),
                        args=[partner.pk],
                    ),
                    "settlements": settlements,
                }
            )
    activity_logs = (
        KioskActionAuditLog.objects.select_related(
            "actor_participant",
            "actor_family_member",
            "target_participant",
            "target_family_member",
        )
        .filter(
            Q(actor_participant=participant)
            | Q(target_participant=participant)
            | Q(booking_link__inviter=participant)
            | Q(booking_link__invitee=participant),
            camp=participant.camp,
        )
        .distinct()
        .order_by("-created_at", "-pk")[:100]
    )
    return render(
        request,
        "billing/kiosk_partner_activity.html",
        {
            "participant": participant,
            "kiosk_actor_is_family_member": actor_family_member is not None,
            "kiosk_actor": actor_family_member or participant,
            "booking_link_form": booking_link_form,
            "pending_invites": pending_invites,
            "sent_invites": sent_invites,
            "accepted_links": accepted_links,
            "partner_invoice_accounts": partner_invoice_accounts,
            "activity_logs": activity_logs,
            "is_pre_camp": participant.camp.is_pre_camp(),
            "is_post_camp": participant.camp.is_post_camp(),
            **_kiosk_context(kiosk_mode, camp=participant.camp),
        },
    )


def _kiosk_checkin_participants(
    participant,
    *,
    family_members=None,
    linked_participants=None,
):
    if family_members is None:
        family_members = participant.family_members.filter(is_active=True).order_by("last_name", "first_name")
    if linked_participants is None:
        linked_participants = _linked_booking_participants(participant)
    _attach_kiosk_family_attendance(participant, family_members)
    targets = [
        {
            "token": f"participant-{participant.pk}",
            "object": participant,
            "name": participant.full_name,
            "role": "Ich",
            "camp": participant.camp,
        }
    ]
    for member in family_members:
        targets.append(
            {
                "token": f"family-{member.pk}",
                "object": member,
                "name": member.full_name,
                "role": member.get_role_display(),
                "camp": participant.camp,
            }
        )
    for linked_participant in linked_participants:
        targets.append(
            {
                "token": f"participant-{linked_participant.pk}",
                "object": linked_participant,
                "name": linked_participant.full_name,
                "role": "Partnerkonto",
                "camp": linked_participant.camp,
            }
        )
        for member in linked_participant.active_kiosk_family_members:
            targets.append(
                {
                    "token": f"family-{member.pk}",
                    "object": member,
                    "name": member.full_name,
                    "role": f"Partnerkonto · {member.get_role_display()}",
                    "camp": linked_participant.camp,
                }
            )
    targets = _deduplicate_kiosk_targets(targets)
    for target in targets:
        target["can_manage_comments"] = False
        target["attendance_window"] = attendance_window(target["camp"])
        target["calendar"] = build_target_attendance_calendar(
            target["object"],
            target["camp"],
            include_comments=target["can_manage_comments"],
        )
        target["state_token"] = _sign_kiosk_checkin_state(
            participant,
            target["token"],
            target["object"],
        )
    return targets


def _parse_kiosk_checkin_date(value, field_label, participant_name, errors):
    stripped_value = (value or "").strip()
    if not stripped_value:
        return None
    parsed = parse_date(stripped_value)
    if parsed is None:
        import re
        from datetime import datetime

        match = re.match(r"^(\d{2})[\. ](\d{2})[\. ](\d{4})$", stripped_value)
        if match:
            try:
                parsed = datetime(int(match.group(3)), int(match.group(2)), int(match.group(1))).date()
            except ValueError:
                # Das Datum ist ungültig (z.B. 31.02.), parsed bleibt None und der Error wird unten gefangen
                pass
    if parsed is None:
        errors.append(f"{field_label} für {participant_name} ist kein gültiges Datum.")
    return parsed


def _validate_kiosk_checkin_dates(target, camp, arrival_date, departure_date, errors):
    if arrival_date and departure_date and departure_date <= arrival_date:
        errors.append(f"Die Abreise für {target.full_name} muss nach der Anreise liegen.")
    if camp.starts_on:
        earliest = camp.starts_on - timedelta(days=4)
        starts_formatted = camp.starts_on.strftime("%d.%m.%Y")
        if arrival_date and arrival_date < earliest:
            errors.append(
                f"Die Anreise für {target.full_name} liegt mehr als 4 Tage vor Lagerbeginn ({starts_formatted})."
            )
        if departure_date and departure_date < earliest:
            errors.append(
                f"Die Abreise für {target.full_name} liegt mehr als 4 Tage vor Lagerbeginn ({starts_formatted})."
            )
    if camp.ends_on:
        latest = camp.ends_on + timedelta(days=4)
        ends_formatted = camp.ends_on.strftime("%d.%m.%Y")
        if arrival_date and arrival_date > latest:
            errors.append(
                f"Die Anreise für {target.full_name} liegt mehr als 4 Tage nach Lagerende ({ends_formatted})."
            )
        if departure_date and departure_date > latest:
            errors.append(
                f"Die Abreise für {target.full_name} liegt mehr als 4 Tage nach Lagerende ({ends_formatted})."
            )


def _kiosk_attendance_audit_snapshot(target: Participant | ParticipantFamilyMember) -> dict[str, object]:
    """Return a safe attendance audit projection without free-text comments."""
    return {
        "attendance_tracking_enabled": target.attendance_tracking_enabled,
        "attendance_present_nights": sum(record.is_present for record in target_attendance_records(target)),
    }


def _update_kiosk_checkin_dates(request, participant, checkin_participants):
    targets_by_token = {target["token"]: target for target in checkin_participants}
    submitted_tokens = list(dict.fromkeys(request.POST.getlist("checkin_target")))
    updates = []
    errors = []

    for token in submitted_tokens:
        target = targets_by_token.get(token)
        if target is None:
            errors.append("Ein Teilnehmer darf über diesen Kiosk nicht bearbeitet werden.")
            continue
        original_state = _kiosk_checkin_original_state(
            request.POST.get(f"checkin_state_{token}", ""), participant, token
        )
        if original_state is None:
            errors.append("Die Check-in-Daten konnten nicht bestätigt werden. Bitte lade die Seite neu.")
            continue
        arrival_date = _parse_kiosk_checkin_date(
            request.POST.get(f"arrival_date_{token}"), "Anreise", target["name"], errors
        )
        departure_date = _parse_kiosk_checkin_date(
            request.POST.get(f"departure_date_{token}"), "Abreise", target["name"], errors
        )
        _validate_kiosk_checkin_dates(target["object"], target["camp"], arrival_date, departure_date, errors)
        attendance_submitted = request.POST.get(f"attendance-submitted_{token}") == "1"
        attendance_payload = None
        submitted_stay = target_stay_for(
            target["object"],
            target["camp"],
            arrival_date=arrival_date,
            departure_date=departure_date,
            use_submitted_stay=True,
        )
        target_has_own_stay = target["object"].arrival_date is not None or target["object"].departure_date is not None
        submitted_stay_is_complete = arrival_date is not None and departure_date is not None
        attendance_replacement_allowed = submitted_stay is not None and (
            submitted_stay_is_complete
            or isinstance(target["object"], ParticipantFamilyMember)
            and not target_has_own_stay
        )
        if attendance_submitted and attendance_replacement_allowed:
            try:
                attendance_payload = prepare_attendance_replacement_payload(
                    request.POST,
                    target=target["object"],
                    camp=target["camp"],
                    token=token,
                    include_comments=target["can_manage_comments"],
                    arrival_date=arrival_date,
                    departure_date=departure_date,
                    use_submitted_stay=True,
                )
            except ValidationError as validation_error:
                errors.extend(validation_error.messages)
        if (arrival_date, departure_date) != original_state[:2] or attendance_payload is not None:
            updates.append(
                {
                    "target": target["object"],
                    "arrival_date": arrival_date,
                    "departure_date": departure_date,
                    "original_state": original_state,
                    "attendance_payload": attendance_payload,
                }
            )

    if errors:
        for error_message in errors:
            messages.error(request, error_message, extra_tags="kiosk-checkin-error")
        return False
    if not updates:
        return True

    actor_family_member = _kiosk_family_member(request, participant)
    with transaction.atomic():
        dependency_participants = [participant]
        dependency_family_members = [actor_family_member]
        for update in updates:
            submitted_target = update["target"]
            if isinstance(submitted_target, Participant):
                dependency_participants.append(submitted_target)
            else:
                dependency_participants.append(submitted_target.guardian)
                dependency_family_members.append(submitted_target)
        expected_participant_ids = {target.pk for target in dependency_participants}
        expected_family_member_ids = {target.pk for target in dependency_family_members if target is not None}
        locked_camp, locked_participants, locked_family_members = _lock_booking_authorization_dependencies(
            dependency_participants,
            dependency_family_members,
            camp=participant.camp,
        )
        if (
            set(locked_participants) != expected_participant_ids
            or set(locked_family_members) != expected_family_member_ids
        ):
            raise PermissionDenied("Der Check-in-Eintrag ist nicht mehr verfügbar.")
        if not feature_enabled(locked_camp, "attendance"):
            raise PermissionDenied("Diese Funktion ist für dieses Lager nicht freigegeben.")

        partner_participants = {}
        for update in updates:
            submitted_target = update["target"]
            target = (
                locked_participants.get(submitted_target.pk)
                if isinstance(submitted_target, Participant)
                else locked_family_members.get(submitted_target.pk)
            )
            if target is None:
                raise PermissionDenied("Der Check-in-Eintrag ist nicht mehr verfügbar.")
            update["locked_target"] = target
            current_state = (target.arrival_date, target.departure_date, _kiosk_attendance_fingerprint(target))
            if current_state != update["original_state"]:
                messages.error(
                    request,
                    "Die Check-in-Daten wurden zwischenzeitlich geändert. Bitte lade die Seite neu.",
                    extra_tags="kiosk-checkin-error",
                )
                return False
            target_participant = target if isinstance(target, Participant) else target.guardian
            if target_participant.pk != participant.pk:
                partner_participants[target_participant.pk] = target_participant

        booking_links = _lock_accepted_booking_links(
            participant,
            partner_participants.values(),
            family_members=locked_family_members.values(),
            dependencies_locked=True,
        )

        for update in updates:
            target = update["locked_target"]
            target_participant = target if isinstance(target, Participant) else target.guardian
            target_family_member = target if isinstance(target, ParticipantFamilyMember) else None
            before = {
                "arrival_date": target.arrival_date.isoformat() if target.arrival_date else None,
                "departure_date": target.departure_date.isoformat() if target.departure_date else None,
                **_kiosk_attendance_audit_snapshot(target),
            }
            target.arrival_date = update["arrival_date"]
            target.departure_date = update["departure_date"]
            update_fields = ["arrival_date", "departure_date", "updated_at"]
            if isinstance(target, Participant):
                before["booked_nights"] = target.booked_nights
                target.booked_nights = (
                    max((target.departure_date - target.arrival_date).days, 0)
                    if target.arrival_date and target.departure_date
                    else 0
                )
                update_fields.append("booked_nights")
            target.save(update_fields=update_fields)
            attendance_payload = update["attendance_payload"]
            if attendance_payload is not None:
                try:
                    replace_attendance_days(
                        target_participant,
                        start_date=attendance_payload.start_date,
                        end_date=attendance_payload.end_date,
                        days=attendance_payload.days,
                        family_member=target_family_member,
                        may_remove_comments=False,
                    )
                except ValidationError as error:
                    transaction.set_rollback(True)
                    for message in error.messages:
                        messages.error(request, message)
                    return False
                target.refresh_from_db()
            after = {
                "arrival_date": target.arrival_date.isoformat() if target.arrival_date else None,
                "departure_date": target.departure_date.isoformat() if target.departure_date else None,
                **_kiosk_attendance_audit_snapshot(target),
            }
            if isinstance(target, Participant):
                after["booked_nights"] = target.booked_nights
            if before != after:
                booking_link = booking_links.get(target_participant.pk)
                audit_log = create_kiosk_action_audit_log(
                    camp=locked_camp,
                    actor_participant=participant,
                    actor_family_member=actor_family_member,
                    target_participant=target_participant,
                    target_family_member=target_family_member,
                    booking_link=booking_link,
                    action=KioskActionAuditLog.Action.CHECKIN_UPDATED,
                    description="Anwesenheit geändert.",
                    before=before,
                    after=after,
                )
                if booking_link is not None:
                    transaction.on_commit(partial(_notify_kiosk_partner_action_by_id, audit_log.pk))
    messages.success(request, "Check-in-Daten wurden gespeichert.")
    return True


def _variant_choices_for_booking_target(is_child):
    if is_child:
        return [
            (MealSignup.Variant.NORMAL_CHILD, "Mit Fleisch (Kind)"),
            (MealSignup.Variant.VEGAN_CHILD, "Vegan/Vegetarisch (Kind)"),
        ]
    return [
        (MealSignup.Variant.NORMAL, "Mit Fleisch"),
        (MealSignup.Variant.VEGAN, "Vegan/Vegetarisch"),
    ]


def _kiosk_meal_targets(
    participant,
    *,
    family_members=None,
    linked_participants=None,
):
    if family_members is None:
        family_members = participant.family_members.filter(is_active=True).order_by("last_name", "first_name")
    if linked_participants is None:
        linked_participants = _linked_booking_participants(participant)
    targets = [
        {
            "token": f"participant-{participant.pk}",
            "kind": "participant",
            "object": participant,
            "name": participant.full_name,
            "role": "Ich",
            "is_child": participant.is_child,
            "is_companion": participant.is_companion,
            "variant_choices": _variant_choices_for_booking_target(participant.is_child),
        }
    ]
    for member in family_members:
        targets.append(
            {
                "token": f"family-{member.pk}",
                "kind": "family",
                "object": member,
                "name": member.full_name,
                "role": member.get_role_display(),
                "is_child": member.is_child,
                "is_companion": member.role == member.Role.COMPANION,
                "variant_choices": _variant_choices_for_booking_target(member.is_child),
            }
        )
    for linked_participant in linked_participants:
        targets.append(
            {
                "token": f"participant-{linked_participant.pk}",
                "kind": "participant",
                "object": linked_participant,
                "name": linked_participant.full_name,
                "role": "Verknüpft",
                "is_child": linked_participant.is_child,
                "is_companion": linked_participant.is_companion,
                "variant_choices": _variant_choices_for_booking_target(linked_participant.is_child),
            }
        )
        for member in linked_participant.active_kiosk_family_members:
            targets.append(
                {
                    "token": f"family-{member.pk}",
                    "kind": "family",
                    "object": member,
                    "name": member.full_name,
                    "role": f"Partnerkonto · {member.get_role_display()}",
                    "is_child": member.is_child,
                    "is_companion": member.role == member.Role.COMPANION,
                    "variant_choices": _variant_choices_for_booking_target(member.is_child),
                }
            )
    return _deduplicate_kiosk_targets(targets)


def _target_lookup(meal_targets):
    return {target["token"]: target for target in meal_targets}


def _target_token_for_signup(signup):
    if signup.family_member_id is not None:
        return f"family-{signup.family_member_id}"
    return f"participant-{signup.participant_id}"


def _meal_signup_key(
    target: dict[str, Any],
    meal_date: date,
    meal: str,
) -> tuple[int, int | None, date, str]:
    """Return the unique database identity of a target's meal signup."""
    target_object = target["object"]
    participant = target_object if target["kind"] == "participant" else target_object.guardian
    family_member_id = target_object.pk if target["kind"] == "family" else None
    return participant.pk, family_member_id, meal_date, meal


def _lock_meal_signups_for_bookings(
    bookings: list[tuple[dict[str, Any], date, str, PriceRule]],
    meal: str,
) -> tuple[
    dict[tuple[int, int | None, date, str], MealSignup],
    set[tuple[int, int | None, date, str]],
]:
    """Ensure and lock every batch signup in stable order before authorization rows."""
    bookings_by_key = {
        _meal_signup_key(target, meal_date, meal): (variant, price_rule)
        for target, meal_date, variant, price_rule in bookings
    }
    if not bookings_by_key:
        return {}, set()

    created_keys = set()
    signup_ids = []
    for signup_key in sorted(
        bookings_by_key,
        key=lambda key: (key[0], key[1] or 0, key[2], key[3]),
    ):
        participant_id, family_member_id, meal_date, meal_name = signup_key
        variant, price_rule = bookings_by_key[signup_key]
        signup, created = MealSignup.objects.get_or_create(
            participant_id=participant_id,
            family_member_id=family_member_id,
            meal_date=meal_date,
            meal=meal_name,
            defaults={
                "variant": variant,
                "status": MealSignup.Status.ACTIVE,
                "foerdersatz": price_rule.foerdersatz,
                "retracted_at": None,
            },
        )
        signup_ids.append(signup.pk)
        if created:
            created_keys.add(signup_key)

    locked_signups = list(
        MealSignup.objects.select_for_update(of=("self",))
        .select_related("charge")
        .filter(pk__in=signup_ids)
        .order_by("pk")
    )
    if len(locked_signups) != len(signup_ids):
        raise MealSignup.DoesNotExist("Eine Essensanmeldung wurde während der Buchung entfernt.")
    signups_by_key = {
        (
            signup.participant_id,
            signup.family_member_id,
            signup.meal_date,
            signup.meal,
        ): signup
        for signup in locked_signups
    }
    return signups_by_key, created_keys


def _save_kiosk_quick_charge(
    locked_actor: Participant,
    charge_participant: Participant,
    target_family_member: ParticipantFamilyMember | None,
    effective_rule: PriceRule,
    quantity: int,
    occurred_on: date,
    booking_nonce: uuid.UUID | None,
    *,
    target: Participant | ParticipantFamilyMember | None = None,
) -> Charge:
    """Save an already authorized and locked kiosk item in the caller's transaction."""
    target = target or locked_actor
    position_report_description = f"{effective_rule.name} (Kiosk)"
    charge_desc = position_report_description
    if target != locked_actor:
        charge_desc = f"{position_report_description} für {target.full_name}"

    charge = Charge(
        participant=charge_participant,
        kind=(Charge.Kind.DRINK if effective_rule.kind == PriceRule.Kind.DRINK else Charge.Kind.FOOD),
        description=charge_desc,
        position_report_description=position_report_description,
        quantity=quantity,
        unit_price=effective_rule.unit_price,
        foerdersatz=effective_rule.foerdersatz,
        occurred_on=occurred_on,
        family_member=target_family_member,
        kiosk_booked_by=locked_actor,
        kiosk_confirmation_nonce=booking_nonce,
    )
    charge.save()
    return charge


def _notify_linked_booking_by_id(
    charge_id: int,
    actor_id: int,
    *,
    actor_display_name: str,
    cancelled: bool,
) -> None:
    charge = Charge.objects.select_related("participant", "kiosk_booked_by").get(pk=charge_id)
    notify_linked_booking(
        charge,
        actor_id=actor_id,
        actor_display_name=actor_display_name,
        cancelled=cancelled,
    )


def _book_meal_for_target(
    target,
    meal_date,
    meal,
    variant,
    price_rule,
    booked_by,
    actor_family_member=None,
    *,
    prelocked_signup: MealSignup | None = None,
    signup_lock_acquired: bool = False,
    signup_was_created: bool = False,
    prelocked_booking_link: ParticipantBookingLink | None = None,
    booking_link_lock_acquired: bool = False,
    dependencies_lock_acquired: bool = False,
    price_rule_lock_acquired: bool = False,
):
    """Book one meal after acquiring dependencies in the global lock order."""
    meal_display = dict(MealSignup.Meal.choices).get(meal, meal)
    target_object = target["object"]
    participant = target_object if target["kind"] == "participant" else target_object.guardian
    family_member = target_object if target["kind"] == "family" else None
    if (signup_lock_acquired or booking_link_lock_acquired) and (
        not dependencies_lock_acquired or not price_rule_lock_acquired
    ):
        raise ValueError(
            "Vorbereitete MealSignup- oder Vollmachts-Locks benötigen gesperrte Identitäten und Preisregeln."
        )
    if dependencies_lock_acquired and not price_rule_lock_acquired:
        raise ValueError("Gesperrte Identitäten benötigen eine bereits gesperrte Preisregel.")
    if not dependencies_lock_acquired:
        expected_participant_ids = {booked_by.pk, participant.pk}
        expected_family_member_ids = {
            member.pk for member in (actor_family_member, family_member) if member is not None
        }
        _locked_camp, locked_participants, locked_family_members = _lock_booking_authorization_dependencies(
            [booked_by, participant],
            [actor_family_member, family_member],
            camp=booked_by.camp,
        )
        if (
            set(locked_participants) != expected_participant_ids
            or set(locked_family_members) != expected_family_member_ids
        ):
            raise PermissionDenied("Das Buchungsziel ist nicht mehr verfügbar.")
        booked_by = locked_participants[booked_by.pk]
        participant = locked_participants[participant.pk]
        actor_family_member = locked_family_members[actor_family_member.pk] if actor_family_member is not None else None
        family_member = locked_family_members[family_member.pk] if family_member is not None else None
        dependencies_lock_acquired = True
        locked_price_rules = _lock_kiosk_price_rules(_locked_camp)
        price_rule = _revalidate_locked_meal_price_rule(
            locked_price_rules=locked_price_rules,
            submitted_price_rule=price_rule,
            camp=_locked_camp,
            meal=meal,
            meal_date=meal_date,
            is_child=family_member.is_child if family_member is not None else participant.is_child,
            is_companion=(
                family_member.role == ParticipantFamilyMember.Role.COMPANION
                if family_member is not None
                else participant.is_companion
            ),
        )
        price_rule_lock_acquired = True
    existing_signup: MealSignup | None
    if signup_lock_acquired:
        if prelocked_signup is None:
            raise MealSignup.DoesNotExist("Die vorbereitete Essensanmeldung fehlt.")
        existing_signup = prelocked_signup
    else:
        existing_signup = (
            MealSignup.objects.select_for_update(of=("self",))
            .select_related("charge")
            .filter(
                participant=participant,
                family_member=family_member,
                meal_date=meal_date,
                meal=meal,
            )
            .first()
        )
    booking_link = None
    if participant.pk != booked_by.pk:
        if booking_link_lock_acquired:
            booking_link = prelocked_booking_link
        else:
            booking_link = _lock_accepted_booking_links(
                booked_by,
                [participant],
                family_members=[actor_family_member, family_member],
                dependencies_locked=dependencies_lock_acquired,
            ).get(participant.pk)
        if booking_link is None:
            raise PermissionDenied("Die Partner-Vollmacht ist nicht mehr aktiv.")
    before = (
        kiosk_meal_signup_audit_snapshot(existing_signup)
        if existing_signup is not None and not signup_was_created
        else {}
    )
    signup_defaults = {
        "variant": variant,
        "status": MealSignup.Status.ACTIVE,
        "foerdersatz": price_rule.foerdersatz,
        "retracted_at": None,
    }
    position_report_description = f"{price_rule.name} {meal_display}"
    charge_description = position_report_description
    if family_member is not None:
        charge_description = f"{charge_description} für {family_member.full_name}"
    if existing_signup is None:
        signup = MealSignup.objects.create(
            participant=participant,
            family_member=family_member,
            meal_date=meal_date,
            meal=meal,
            **signup_defaults,
        )
    else:
        signup = existing_signup
        for field_name, value in signup_defaults.items():
            setattr(signup, field_name, value)
        signup.save(
            update_fields=[
                "variant",
                "status",
                "foerdersatz",
                "retracted_at",
                "updated_at",
            ]
        )
    # Rebooking normally replaces the current meal charge. Once a booking
    # audit exists, however, changing or restoring that same charge must also
    # extend its immutable ledger history.
    charge = signup.charge
    ledger_before = None
    ledger_was_deleted = False
    if charge is None:
        charge = Charge(participant=participant, kind=Charge.Kind.FOOD)
    else:
        charge = Charge.objects.select_for_update(of=("self",)).get(pk=charge.pk)
        if charge.audit_logs.exists():
            ledger_was_deleted = charge.deleted_at is not None
            ledger_before = booking_restore_snapshot(charge)
    charge.participant = participant
    charge.family_member = family_member
    charge.kind = Charge.Kind.FOOD
    charge.occurred_on = meal_date
    charge.description = charge_description
    charge.position_report_description = position_report_description
    charge.quantity = 1
    charge.unit_price = price_rule.unit_price
    charge.foerdersatz = price_rule.foerdersatz
    charge.kiosk_booked_by = booked_by
    charge.deleted_at = None
    charge.deleted_by = None
    charge.save()
    if ledger_before is not None:
        if ledger_was_deleted:
            BookingAuditLog.objects.create(
                participant=charge.participant,
                charge=charge,
                action=BookingAuditLog.Action.RESTORED,
                before=ledger_before,
                after=charge_audit_snapshot(charge),
            )
        else:
            create_booking_audit_log(charge, ledger_before, None)
    if signup.charge_id != charge.pk:
        signup.charge = charge
        signup.save(update_fields=["charge", "updated_at"])
    if booking_link is not None:
        signup.charge = charge
        create_kiosk_action_audit_log(
            camp=booked_by.camp,
            actor_participant=booked_by,
            actor_family_member=actor_family_member,
            target_participant=participant,
            target_family_member=family_member,
            booking_link=booking_link,
            charge=charge,
            action=KioskActionAuditLog.Action.MEAL_BOOKED,
            description=f"{charge.booking_reference}: Essensanmeldung gespeichert.",
            before=before,
            after=kiosk_meal_signup_audit_snapshot(signup),
        )
    transaction.on_commit(
        partial(
            _notify_linked_booking_by_id,
            charge.pk,
            booked_by.pk,
            actor_display_name=(
                actor_family_member.full_name if actor_family_member is not None else booked_by.full_name
            ),
            cancelled=False,
        )
    )


def _retract_meal_signup(
    signup: MealSignup,
    actor: Participant,
    actor_family_member: ParticipantFamilyMember | None = None,
    *,
    confirmation_token: str = "",
) -> bool:
    """Retract an active signup only if its locked state still matches the confirmation."""
    submitted_participant = signup.participant
    submitted_family_member = signup.family_member
    expected_participant_ids = {actor.pk, submitted_participant.pk}
    expected_family_member_ids = {
        member.pk for member in (actor_family_member, submitted_family_member) if member is not None
    }
    locked_camp, locked_participants, locked_family_members = _lock_booking_authorization_dependencies(
        [actor, submitted_participant],
        [actor_family_member, submitted_family_member],
        camp=actor.camp,
    )
    if not feature_enabled(locked_camp, "meals"):
        return False
    if set(locked_participants) != expected_participant_ids or set(locked_family_members) != expected_family_member_ids:
        return False
    actor = locked_participants[actor.pk]
    affected_participant = locked_participants[submitted_participant.pk]
    actor_family_member = locked_family_members[actor_family_member.pk] if actor_family_member is not None else None
    affected_family_member = (
        locked_family_members[submitted_family_member.pk] if submitted_family_member is not None else None
    )
    locked_signup = (
        MealSignup.objects.select_for_update(of=("self",))
        .select_related("participant", "family_member")
        .filter(pk=signup.pk, status=MealSignup.Status.ACTIVE)
        .first()
    )
    if (
        locked_signup is None
        or locked_signup.participant_id != affected_participant.pk
        or locked_signup.family_member_id != (affected_family_member.pk if affected_family_member is not None else None)
    ):
        return False
    if not _kiosk_meal_retraction_allowed(locked_camp, locked_signup.meal):
        return False
    if meal_booking_state(
        locked_camp,
        locked_signup.meal_date,
        meal=locked_signup.meal,
    )["locked"]:
        return False
    locked_charge = None
    if locked_signup.charge_id is not None:
        locked_charge = Charge.objects.select_for_update(of=("self",)).filter(pk=locked_signup.charge_id).first()
        if (
            locked_charge is None
            or locked_charge.participant_id != affected_participant.pk
            or locked_charge.family_member_id
            != (affected_family_member.pk if affected_family_member is not None else None)
        ):
            return False
    locked_signup.charge = locked_charge
    booking_link = None
    if affected_participant.pk != actor.pk:
        if not _matches_kiosk_meal_retraction(confirmation_token, actor, locked_signup):
            return False
        booking_link = _lock_accepted_booking_links(
            actor,
            [affected_participant],
            family_members=[actor_family_member, affected_family_member],
            dependencies_locked=True,
        ).get(affected_participant.pk)
        if booking_link is None:
            raise PermissionDenied("Die Partner-Vollmacht ist nicht mehr aktiv.")
    elif locked_charge is not None and locked_charge.kiosk_booked_by_id != actor.pk:
        creation_audit = (
            KioskActionAuditLog.objects.select_related("booking_link")
            .filter(
                charge=locked_charge,
                action=KioskActionAuditLog.Action.MEAL_BOOKED,
            )
            .order_by("created_at", "pk")
            .first()
        )
        booking_link = creation_audit.booking_link if creation_audit is not None else None
    before = kiosk_meal_signup_audit_snapshot(locked_signup)
    locked_signup.status = MealSignup.Status.RETRACTED
    locked_signup.retraction_version += 1
    locked_signup.retracted_at = timezone.now()
    locked_signup.save(update_fields=["status", "retraction_version", "retracted_at", "updated_at"])
    charge = locked_charge
    if charge is not None:
        charge.deleted_at = timezone.now()
        charge.deleted_by = None
        charge.save(update_fields=["deleted_at", "deleted_by"])
    audit_log = None
    partner_action = affected_participant.pk != actor.pk
    linked_booking_action = charge is not None and charge.kiosk_booked_by_id != affected_participant.pk
    if partner_action or linked_booking_action:
        description = "Essensanmeldung zurückgenommen."
        if charge is not None:
            description = f"{charge.booking_reference}: {description}"
        audit_log = create_kiosk_action_audit_log(
            camp=locked_camp,
            actor_participant=actor,
            actor_family_member=actor_family_member,
            target_participant=affected_participant,
            target_family_member=affected_family_member,
            booking_link=booking_link,
            charge=charge,
            action=KioskActionAuditLog.Action.MEAL_RETRACTED,
            description=description,
            before=before,
            after=kiosk_meal_signup_audit_snapshot(locked_signup),
        )
    if audit_log is not None and partner_action:
        transaction.on_commit(partial(_notify_kiosk_partner_action_by_id, audit_log.pk))
    elif charge is not None:
        transaction.on_commit(
            partial(
                _notify_linked_booking_by_id,
                charge.pk,
                actor.pk,
                actor_display_name=(
                    actor_family_member.full_name if actor_family_member is not None else actor.full_name
                ),
                cancelled=True,
            )
        )
    return True


def _is_kiosk_quick_charge_cancelable(
    charge: Charge,
    participant: Participant,
    now=None,
    *,
    authorized_participant_ids: set[int] | None = None,
    actor_family_member: ParticipantFamilyMember | None = None,
) -> bool:
    """Return whether a kiosk participant may cancel a quick charge."""
    current_time = now or timezone.now()
    has_meal_signup = getattr(charge, "has_meal_signup", None)
    if has_meal_signup is None:
        has_meal_signup = charge.meal_signups.exists()
    if actor_family_member is not None:
        account_authorized = (
            charge.participant_id == participant.pk and charge.family_member_id == actor_family_member.pk
        )
    else:
        account_authorized = charge.participant_id == participant.pk
        if not account_authorized and authorized_participant_ids is not None:
            account_authorized = charge.participant_id in authorized_participant_ids
        elif not account_authorized:
            account_authorized = _accepted_booking_link_between(participant, charge.participant) is not None
    return (
        charge.deleted_at is None
        and not has_meal_signup
        and charge.kiosk_booked_by_id is not None
        and charge.kind in {Charge.Kind.DRINK, Charge.Kind.FOOD}
        and charge.created_at >= current_time - KIOSK_QUICK_BOOKING_CANCEL_WINDOW
        and account_authorized
    )


def _meal_price_rule_for_targets(camp, meal, meal_date, participant, meal_targets):
    participant_rule = resolve_meal_price_rule(
        camp,
        meal,
        meal_date,
        is_child=participant.is_child,
        is_companion=participant.is_companion,
    )
    if participant_rule is not None:
        return participant_rule
    for target in meal_targets:
        price_rule = resolve_meal_price_rule(
            camp,
            meal,
            meal_date,
            is_child=target["is_child"],
            is_companion=target["is_companion"],
        )
        if price_rule is not None:
            return price_rule
    return None


def _kiosk_meal_calendar(camp, participant, meal_signups, meal_targets, meal=MealSignup.Meal.DINNER):
    signups_by_date_meal = {}
    included_dates = {signup.meal_date for signup in meal_signups}
    for signup in meal_signups:
        signups_by_date_meal.setdefault((signup.meal_date, signup.meal), []).append(signup)

    meal_dates = camp_meal_dates(camp, included_dates)
    menu_descriptions = {
        entry.meal_date: entry.description
        for entry in MealPlanEntry.objects.filter(camp=camp, meal=meal, meal_date__in=meal_dates)
    }
    override_states, sent_order_dates = preload_meal_booking_state_inputs(camp, meal_dates, meal=meal)
    meal_labels = dict(MealSignup.Meal.choices)
    days = []
    for meal_date in meal_dates:
        meals = []
        scoped = signups_by_date_meal.get((meal_date, meal), [])
        account_scoped = [signup for signup in scoped if signup.participant_id == participant.pk]
        active_signups = [signup for signup in account_scoped if signup.status == MealSignup.Status.ACTIVE]
        retracted_signups = [signup for signup in account_scoped if signup.status == MealSignup.Status.RETRACTED]
        state = meal_booking_state(
            camp,
            meal_date,
            meal=meal,
            override_states=override_states,
            sent_order_dates=sent_order_dates,
        )
        locked = bool(state["locked"])
        lock_message = str(state["message"]) if locked else ""
        if active_signups and retracted_signups:
            status = "mixed"
            status_label = "Teilweise zurückgenommen"
        elif active_signups:
            status = "booked"
            status_label = "Gebucht"
        elif retracted_signups:
            status = "retracted"
            status_label = "Zurückgenommen"
        elif locked:
            status = "closed"
            status_label = "Geschlossen"
        else:
            status = "empty"
            status_label = "Ungebucht"
        price_rule = _meal_price_rule_for_targets(camp, meal, meal_date, participant, meal_targets)
        slot = {
            "meal": meal,
            "label": meal_labels[meal],
            "status": status,
            "status_label": status_label,
            "signups": scoped,
            "active_signups": active_signups,
            "active_signup_names": [
                signup.family_member.full_name if signup.family_member_id else signup.participant.full_name
                for signup in active_signups
            ],
            "retracted_signups": retracted_signups,
            "locked": locked,
            "lock_message": lock_message,
            "booking_state": state["state"],
            "description": menu_descriptions.get(meal_date, ""),
            "price_rule": price_rule,
            "unit_price": price_rule.unit_price if price_rule else None,
            "dialog_id": "meal-dialog" if meal == MealSignup.Meal.DINNER else "breakfast-meal-dialog",
        }
        meals.append(slot)
        days.append(
            {
                "date": meal_date,
                "status": slot["status"],
                "status_label": slot["status_label"],
                "linked_booking_count": sum(
                    signup.participant_id != participant.pk and signup.status == MealSignup.Status.ACTIVE
                    for signup in scoped
                ),
                "locked": slot["locked"],
                "lock_message": slot["lock_message"],
                "booking_state": slot["booking_state"],
                "price_rule": slot["price_rule"],
                "unit_price": slot["unit_price"],
                "description": slot["description"],
                "meals": meals,
            }
        )
    return days


def _group_kiosk_meal_calendar(days):
    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    return {
        "past": [day for day in days if day["date"] < today],
        "current": [day for day in days if today <= day["date"] <= tomorrow],
        "future": [day for day in days if day["date"] > tomorrow],
    }


@meal_manager_required
def meal_cutoff_edit(request, camp_id):
    """Edit the non-binding meal reminder time and notification switches."""
    camp = get_object_or_404(Camp, pk=camp_id)
    form = MealCutoffForm(request.POST or None, instance=camp)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Essenseinstellungen wurden gespeichert.")
        return redirect("camp-meal-overview", camp_id=camp.pk)
    return render(request, "billing/form.html", {"form": form, "title": "Essenseinstellungen bearbeiten", "camp": camp})


@admin_required
def camp_position_report(request, camp_id):
    """Render per-article, per-meal and per-day usage figures for one camp."""
    camp = get_object_or_404(Camp, pk=camp_id)
    report = calculate_position_report(camp)
    return render(
        request,
        "billing/camp_position_report.html",
        {"camp": camp, "report": report},
    )


@meal_manager_required
def camp_meal_overview(request, camp_id):
    """Render the per-day meal counts used for caterer ordering."""
    camp = get_object_or_404(Camp, pk=camp_id)
    next_order_date = next_catering_order_date()
    meal_overview_days = calculate_meal_overview(camp)
    meal_dates = [day.meal_date for day in meal_overview_days]
    meal_plan_form_data = (
        request.POST if request.method == "POST" and request.POST.get("action") == "meal_plan" else None
    )
    meal_plan_form = MealPlanForm(meal_plan_form_data, camp=camp, meal_dates=meal_dates, prefix="meal_plan")
    if request.method == "POST" and request.POST.get("action") == "meal_plan":
        if meal_plan_form.is_valid():
            meal_plan_form.save()
            messages.success(request, "Speiseplan wurde gespeichert.")
            return redirect("camp-meal-overview", camp_id=camp.pk)
    dinner_override_states, sent_order_dates = preload_meal_booking_state_inputs(
        camp,
        meal_dates,
        meal=MealSignup.Meal.DINNER,
    )
    meal_plan_rows = [
        {
            "day": day,
            "description_field": meal_plan_form[MealPlanForm.field_name(day.meal_date)],
            "dinner_state": meal_booking_state(
                camp,
                day.meal_date,
                meal=MealSignup.Meal.DINNER,
                override_states=dinner_override_states,
                sent_order_dates=sent_order_dates,
            ),
            "breakfast_state": meal_booking_state(camp, day.meal_date, meal=MealSignup.Meal.BREAKFAST),
        }
        for day in meal_overview_days
    ]
    return render(
        request,
        "billing/camp_meal_overview.html",
        {
            "camp": camp,
            "meal_overview_days": meal_overview_days,
            "meal_plan_form": meal_plan_form,
            "meal_plan_rows": meal_plan_rows,
            "next_order_day": next((day for day in meal_overview_days if day.meal_date == next_order_date), None),
            "next_order_date": next_order_date,
            "next_meal_order": meal_order_for_date(camp, next_order_date),
            "today": timezone.localdate(),
        },
    )


@meal_manager_required
@require_POST
def meal_order_mark_sent(request, camp_id):
    """Set tomorrow's sent marker or reverse one for a current/future camp day."""
    camp = get_object_or_404(Camp, pk=camp_id)
    meal_date = next_catering_order_date()
    requested_state = request.POST.get("state")
    if requested_state not in {None, "not_sent"}:
        messages.error(request, "Ungültiger Bestellstatus.")
        return redirect("camp-meal-overview", camp_id=camp.pk)
    requested_meal_date = request.POST.get("meal_date")
    if requested_meal_date is not None:
        try:
            parsed_meal_date = date.fromisoformat(requested_meal_date)
        except ValueError:
            messages.error(request, "Ungültiges Bestelldatum.")
            return redirect("camp-meal-overview", camp_id=camp.pk)
        if (
            requested_state != "not_sent"
            or parsed_meal_date < timezone.localdate()
            or parsed_meal_date not in set(camp_meal_dates(camp))
        ):
            messages.error(
                request,
                "Nur versandte Bestellungen aktueller oder zukünftiger Lagertage können geöffnet werden.",
            )
            return redirect("camp-meal-overview", camp_id=camp.pk)
        meal_date = parsed_meal_date
    now = timezone.now()
    with transaction.atomic():
        locked_camp = Camp.objects.select_for_update().get(pk=camp.pk)
        if requested_state == "not_sent":
            order = (
                MealOrder.objects.select_for_update()
                .filter(camp=locked_camp, meal_date=meal_date, is_sent=True)
                .first()
            )
            if order is None:
                messages.error(request, "Für diesen Tag ist keine versandte Bestellung gespeichert.")
                return redirect("camp-meal-overview", camp_id=camp.pk)
            order.is_sent = False
            order.unmarked_at = now
            order.unmarked_by = request.user
            order.save(update_fields=["is_sent", "unmarked_at", "unmarked_by", "updated_at"])
            messages.success(request, f"Essensbestellung für {meal_date:%d.%m.%Y} ist als nicht bestellt markiert.")
        else:
            order, _created = MealOrder.objects.select_for_update().get_or_create(
                camp=locked_camp,
                meal_date=meal_date,
                defaults={"ordered_at": now, "ordered_by": request.user, "is_sent": True},
            )
            order.is_sent = True
            order.ordered_at = now
            order.ordered_by = request.user
            order.save(update_fields=["is_sent", "ordered_at", "ordered_by", "updated_at"])
            messages.success(request, f"Essensbestellung für {meal_date:%d.%m.%Y} wurde als abgeschickt markiert.")
    return redirect("camp-meal-overview", camp_id=camp.pk)


@meal_manager_required
@require_POST
def meal_booking_override(request, camp_id):
    """Persist an explicit current or future dinner state for a meal manager."""
    camp = get_object_or_404(Camp, pk=camp_id)
    try:
        meal_date = date.fromisoformat(request.POST.get("meal_date", ""))
        meal = MealSignup.Meal(request.POST.get("meal", ""))
        state = MealBookingOverride.State(request.POST.get("state", ""))
    except (TypeError, ValueError):
        messages.error(request, "Ungültiger Essensstatus.")
        return redirect("camp-meal-overview", camp_id=camp.pk)
    if (
        meal != MealSignup.Meal.DINNER
        or meal_date not in set(camp_meal_dates(camp))
        or meal_date < timezone.localdate()
    ):
        messages.error(request, "Nur heutige und zukünftige Abendessen-Lagertage können geändert werden.")
        return redirect("camp-meal-overview", camp_id=camp.pk)
    with transaction.atomic():
        locked_camp = Camp.objects.select_for_update().get(pk=camp.pk)
        override, _created = MealBookingOverride.objects.select_for_update().get_or_create(
            camp=locked_camp,
            meal_date=meal_date,
            meal=meal,
            defaults={"state": state, "changed_by": request.user, "changed_at": timezone.now()},
        )
        if override.state != state or override.changed_by_id != request.user.pk:
            override.state = state
            override.changed_by = request.user
            override.changed_at = timezone.now()
            override.save(update_fields=["state", "changed_by", "changed_at", "updated_at"])
        sent_order_still_locks = (
            state == MealBookingOverride.State.OPEN
            and MealOrder.objects.filter(
                camp=locked_camp,
                meal_date=meal_date,
                is_sent=True,
            ).exists()
        )
    if sent_order_still_locks:
        messages.success(
            request,
            f"{meal_date:%d.%m.%Y}: Die manuelle Öffnung wurde gespeichert; wegen der versandten Bestellung "
            "bleibt das Abendessen bis zur Markierung als nicht bestellt gesperrt.",
        )
        return redirect("camp-meal-overview", camp_id=camp.pk)
    label = "geöffnet" if state == MealBookingOverride.State.OPEN else "geschlossen"
    messages.success(request, f"{meal_date:%d.%m.%Y}: {meal.label} wurde manuell {label}.")
    return redirect("camp-meal-overview", camp_id=camp.pk)


@consent_gate_transaction
def kiosk_home(request, kiosk_mode="private"):
    """Render and process participant kiosk workflows for the selected device mode."""
    _activate_kiosk_mode(request, kiosk_mode)
    participant = _kiosk_participant(request)
    if participant is None:
        return redirect(_kiosk_route(kiosk_mode, "login"))

    is_pre_camp = participant.camp.is_pre_camp()
    is_post_camp = participant.camp.is_post_camp()
    preorder_meals = {
        meal
        for meal in (MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER)
        if not is_pre_camp or _pre_camp_meal_booking_allowed(participant.camp, meal)
    }
    show_meal_area = not is_pre_camp and not is_post_camp
    session_family_member_id = request.session.get(KIOSK_FAMILY_MEMBER_SESSION_KEY)
    active_family_member = _kiosk_family_member(request, participant)
    if session_family_member_id and active_family_member is None:
        _clear_kiosk_session(request)
        return redirect(_kiosk_route(kiosk_mode, "login"))
    default_booking_target = active_family_member or participant
    default_booking_target_token = (
        f"family-{active_family_member.pk}" if active_family_member is not None else f"participant-{participant.pk}"
    )
    next_order_date = next_catering_order_date()
    next_meal_order = meal_order_for_date(participant.camp, next_order_date)
    family_members = list(
        participant.family_members.select_related("pin", "guardian")
        .filter(is_active=True)
        .order_by("last_name", "first_name")
    )
    linked_participants = _linked_booking_participants(participant)
    linked_participant_ids = [linked_participant.pk for linked_participant in linked_participants]
    linked_participant_id_set = set(linked_participant_ids)
    meal_targets = _kiosk_meal_targets(
        participant,
        family_members=family_members,
        linked_participants=linked_participants,
    )
    quick_booking_target_groups = set()
    for target in meal_targets:
        if target["is_child"]:
            quick_booking_target_groups.add("child")
        elif target["is_companion"]:
            quick_booking_target_groups.add("companion")
        else:
            quick_booking_target_groups.add("adult")
    checkin_participants = _kiosk_checkin_participants(
        participant,
        family_members=family_members,
        linked_participants=linked_participants,
    )
    if active_family_member is not None:
        companion_allowed_tokens = {default_booking_target_token}
        for linked_participant in linked_participants:
            companion_allowed_tokens.add(f"participant-{linked_participant.pk}")
            companion_allowed_tokens.update(
                f"family-{member.pk}" for member in linked_participant.active_kiosk_family_members
            )
        meal_targets = [target for target in meal_targets if target["token"] in companion_allowed_tokens]
        checkin_participants = [
            target for target in checkin_participants if target["token"] in companion_allowed_tokens
        ]
    checkin_window = attendance_window(participant.camp)
    checkin_available = checkin_window is not None and checkin_window[0] <= timezone.localdate() < checkin_window[1]
    quick_form = QuickBookingForm(
        participant=participant,
        target_groups=quick_booking_target_groups,
        prefix="quick",
    )
    meal_form = MealBookingForm(participant=participant, prefix="meal")
    family_member_form = KioskFamilyMemberForm(prefix="family")
    family_member_pin_form = None
    family_member_pin_member_id = None
    actor_pin = active_family_member.pin if active_family_member is not None else participant.pin
    pin_change_form = KioskPinChangeForm(pin_record=actor_pin, prefix="pin")
    quick_confirmation = None
    if request.method == "POST":
        action = request.POST.get("action")
        feature_id = {
            "meal": "meals",
            "meal_retract": "meals",
            "family_member_create": "family",
            "family_member_pin_set": "family",
            "family_member_deactivate": "family",
            "checkin": "attendance",
            "update_attendance_dates": "attendance",
            "donate": "donations",
        }.get(action)
        if action == "quick":
            price_rule = PriceRule.objects.filter(
                pk=_positive_int_or_none(request.POST.get("quick-price_rule")), camp=participant.camp
            ).first()
            if price_rule is not None:
                feature_id = "drinks" if price_rule.kind == PriceRule.Kind.DRINK else "meals"
        elif action == "quick_cancel":
            precheck_qs = Charge.objects.filter(
                pk=_positive_int_or_none(request.POST.get("charge_id")),
                participant__camp=participant.camp,
                kind__in=[Charge.Kind.DRINK, Charge.Kind.FOOD],
                deleted_at__isnull=True,
            )
            if active_family_member is not None:
                precheck_qs = precheck_qs.filter(
                    participant=participant,
                    family_member=active_family_member,
                )
            charge = precheck_qs.first()
            if charge is not None:
                feature_id = "drinks" if charge.kind == Charge.Kind.DRINK else "meals"
        if feature_id and (denied := _feature_denied(participant.camp, feature_id)):
            return access_denied(request, detail=denied)
        if is_post_camp and action not in POST_CAMP_KIOSK_ACTIONS and not (action == "checkin" and checkin_available):
            messages.error(request, "Das Lager ist beendet. Änderungen sind nicht mehr möglich.")
            return redirect(_kiosk_route(kiosk_mode, "home"))
        pre_camp_meal_action = action == "meal" and _pre_camp_meal_booking_allowed(
            participant.camp, request.POST.get("meal-meal", "")
        )
        if (
            is_pre_camp
            and action not in PRE_CAMP_KIOSK_ACTIONS
            # Retraction must resolve the actual signup and its authorization first.
            and action != "meal_retract"
            and not pre_camp_meal_action
            and not (action == "checkin" and checkin_available)
        ):
            messages.error(request, "Diese Funktion ist erst ab Lagerbeginn verfügbar.")
            return redirect(_kiosk_route(kiosk_mode, "home"))
        if active_family_member is not None and action in GUARDIAN_ONLY_KIOSK_ACTIONS:
            if action == "update_attendance_dates":
                return access_denied(request, detail="Nur Hauptteilnehmer dürfen den Anmeldezeitraum ändern.")
            return access_denied(request, detail="Nur Hauptteilnehmer dürfen Familienmitglieder verwalten.")
        if action == "pin_change":
            pin_model = ParticipantFamilyMemberPin if active_family_member is not None else ParticipantPin
            pin_changed = False
            with transaction.atomic():
                owner_model = ParticipantFamilyMember if active_family_member is not None else Participant
                owner_id = active_family_member.pk if active_family_member is not None else participant.pk
                locked_owner = owner_model.objects.select_for_update().get(pk=owner_id)
                locked_pin = pin_model.objects.select_for_update().get(pk=actor_pin.pk)
                pin_change_form = KioskPinChangeForm(request.POST, pin_record=locked_pin, prefix="pin")
                if pin_change_form.is_valid():
                    locked_pin.set_pin(pin_change_form.cleaned_data["pin"])
                    locked_pin.save()
                    revoke_owner_recovery_push_subscriptions(
                        kind=(
                            AccountRecoveryToken.Kind.FAMILY_MEMBER_PIN
                            if active_family_member is not None
                            else AccountRecoveryToken.Kind.PARTICIPANT_PIN
                        ),
                        owner=locked_owner,
                    )
                    pin_changed = True
            if pin_changed:
                _clear_kiosk_session(request)
                messages.success(request, "Deine PIN wurde geändert. Bitte melde dich erneut an.")
                return redirect(_kiosk_route(kiosk_mode, "login"))
        elif action == "quick":
            quick_form = QuickBookingForm(
                request.POST,
                participant=participant,
                target_groups=quick_booking_target_groups,
                prefix="quick",
            )
            if quick_form.is_valid():
                target_ids = list(dict.fromkeys(request.POST.getlist("quick-target")))
                targets_by_token = _target_lookup(meal_targets)
                if not target_ids and request.POST.get("quick-targets-submitted") != "1":
                    target_ids = [default_booking_target_token]
                if any(target_id not in targets_by_token for target_id in target_ids):
                    quick_form.add_error(None, "Mindestens eine ausgewählte Person ist nicht verfügbar.")
                selected_targets = [
                    targets_by_token[target_id]["object"] for target_id in target_ids if target_id in targets_by_token
                ]
                if not selected_targets:
                    quick_form.add_error(None, "Bitte mindestens eine Person auswählen.")

                rule = quick_form.cleaned_data["price_rule"]
                occurred_on = timezone.localdate()
                resolved_bookings = []
                for target in selected_targets:
                    if isinstance(target, ParticipantFamilyMember):
                        charge_participant = target.guardian
                        target_family_member = target
                        target_is_child = target.is_child
                        target_is_companion = target.role == target.Role.COMPANION
                    else:
                        charge_participant = target
                        target_family_member = None
                        target_is_child = target.is_child
                        target_is_companion = target.is_companion
                    effective_rule = resolve_quick_booking_price_rule(
                        rule,
                        occurred_on,
                        is_child=target_is_child,
                        is_companion=target_is_companion,
                    )
                    if effective_rule is None:
                        quick_form.add_error(
                            "price_rule",
                            "Die Preisregel ist nicht für alle ausgewählten Personen verfügbar.",
                        )
                        break
                    resolved_bookings.append(
                        (
                            target,
                            charge_participant,
                            target_family_member,
                            effective_rule,
                        )
                    )

                confirmation_requested = request.POST.get("quick-confirmed") == "1"
                requires_confirmation = len(resolved_bookings) > 1 or confirmation_requested
                direct_booking_nonce = None
                if not quick_form.errors and not requires_confirmation:
                    direct_booking_nonce = _kiosk_quick_booking_nonce(
                        request.POST.get("quick-booking-token", ""),
                        participant,
                    )
                    if direct_booking_nonce is None:
                        quick_form.add_error(None, "Buchung konnte nicht verarbeitet werden. Bitte lade die Seite neu.")
                confirmation_matches = False
                confirmation_nonce = None
                if not quick_form.errors and requires_confirmation:
                    quantity = quick_form.cleaned_data["quantity"]
                    confirmation_items = [
                        {
                            "name": target.full_name,
                            "price_rule_name": effective_rule.name,
                            "quantity": quantity,
                            "unit_price": effective_rule.unit_price,
                            "total": effective_rule.unit_price * quantity,
                        }
                        for target, _, _, effective_rule in resolved_bookings
                    ]
                    confirmation_payload = _kiosk_quick_confirmation_payload(
                        participant=participant,
                        selected_rule=rule,
                        quantity=quantity,
                        occurred_on=occurred_on,
                        target_ids=target_ids,
                        resolved_bookings=resolved_bookings,
                    )
                    if confirmation_requested:
                        confirmation_nonce = _kiosk_quick_confirmation_nonce(
                            request.POST.get("quick-confirmation-token", ""),
                            confirmation_payload,
                        )
                        confirmation_matches = confirmation_nonce is not None
                    if not confirmation_matches:
                        quick_confirmation = {
                            "price_rule_id": rule.pk,
                            "quantity": quantity,
                            "target_tokens": target_ids,
                            "items": confirmation_items,
                            "total": sum(
                                (item["total"] for item in confirmation_items),
                                Decimal("0.00"),
                            ),
                            "token": _sign_kiosk_quick_confirmation(confirmation_payload),
                            "changed": confirmation_requested,
                        }
                if not quick_form.errors and (not requires_confirmation or confirmation_matches):
                    booking_nonce = direct_booking_nonce if not requires_confirmation else confirmation_nonce
                    if (
                        booking_nonce is not None
                        and Charge.objects.filter(kiosk_confirmation_nonce=booking_nonce).exists()
                    ):
                        messages.info(request, "Diese Bestätigung wurde bereits verarbeitet.")
                        return redirect(_kiosk_route(kiosk_mode, "home"))
                    try:
                        with transaction.atomic():
                            booking_participants = [booking[1] for booking in resolved_bookings]
                            booking_family_members = [
                                active_family_member,
                                *(booking[2] for booking in resolved_bookings),
                            ]
                            expected_participant_ids = {participant.pk, *(item.pk for item in booking_participants)}
                            expected_family_member_ids = {
                                member.pk for member in booking_family_members if member is not None
                            }
                            locked_camp, locked_participants, locked_family_members = (
                                _lock_booking_authorization_dependencies(
                                    [participant, *booking_participants],
                                    booking_family_members,
                                    camp=participant.camp,
                                )
                            )
                            if feature_id and (denied := _feature_denied(locked_camp, feature_id)):
                                return access_denied(request, detail=denied)
                            if (
                                set(locked_participants) != expected_participant_ids
                                or set(locked_family_members) != expected_family_member_ids
                            ):
                                raise PermissionDenied("Das Buchungsziel ist nicht mehr verfügbar.")
                            locked_actor = locked_participants[participant.pk]
                            locked_actor_family_member = (
                                locked_family_members[active_family_member.pk]
                                if active_family_member is not None
                                else None
                            )
                            locked_price_rules = _lock_kiosk_price_rules(locked_camp)
                            locked_selected_rule = locked_price_rules.get(rule.pk)
                            if (
                                locked_selected_rule is None
                                or locked_selected_rule.is_archived
                                or _kiosk_price_rule_state(locked_selected_rule) != _kiosk_price_rule_state(rule)
                            ):
                                raise PermissionDenied("Die Preisregel wurde zwischenzeitlich geändert.")
                            locked_resolved_bookings = []
                            for _target, charge_participant, target_family_member, effective_rule in resolved_bookings:
                                locked_charge_participant = locked_participants[charge_participant.pk]
                                locked_target_family_member = (
                                    locked_family_members[target_family_member.pk]
                                    if target_family_member is not None
                                    else None
                                )
                                locked_target = locked_target_family_member or locked_charge_participant
                                if locked_target_family_member is not None:
                                    target_is_child = locked_target_family_member.is_child
                                    target_is_companion = (
                                        locked_target_family_member.role == ParticipantFamilyMember.Role.COMPANION
                                    )
                                else:
                                    target_is_child = locked_charge_participant.is_child
                                    target_is_companion = locked_charge_participant.is_companion
                                current_effective_rule = resolve_quick_booking_price_rule(
                                    locked_selected_rule,
                                    occurred_on,
                                    is_child=target_is_child,
                                    is_companion=target_is_companion,
                                )
                                locked_effective_rule = (
                                    locked_price_rules.get(current_effective_rule.pk)
                                    if current_effective_rule is not None
                                    else None
                                )
                                if locked_effective_rule is None or _kiosk_price_rule_state(
                                    locked_effective_rule
                                ) != _kiosk_price_rule_state(effective_rule):
                                    raise PermissionDenied("Die Preisregel wurde zwischenzeitlich geändert.")
                                locked_resolved_bookings.append(
                                    (
                                        locked_target,
                                        locked_charge_participant,
                                        locked_target_family_member,
                                        locked_effective_rule,
                                    )
                                )
                            locked_booking_links = _lock_accepted_booking_links(
                                locked_actor,
                                [booking[1] for booking in locked_resolved_bookings],
                                family_members=[
                                    locked_actor_family_member,
                                    *(booking[2] for booking in locked_resolved_bookings),
                                ],
                                dependencies_locked=True,
                            )
                            for booking_index, (
                                target,
                                charge_participant,
                                target_family_member,
                                effective_rule,
                            ) in enumerate(locked_resolved_bookings):
                                booking_link = None
                                if charge_participant.pk != locked_actor.pk:
                                    booking_link = locked_booking_links.get(charge_participant.pk)
                                    if booking_link is None:
                                        raise PermissionDenied("Die Partner-Vollmacht ist nicht mehr aktiv.")
                                charge = _save_kiosk_quick_charge(
                                    locked_actor,
                                    charge_participant,
                                    target_family_member,
                                    effective_rule,
                                    quick_form.cleaned_data["quantity"],
                                    occurred_on,
                                    booking_nonce if booking_index == 0 else None,
                                    target=target,
                                )
                                if booking_link is not None or target_family_member is not None:
                                    create_kiosk_action_audit_log(
                                        camp=locked_camp,
                                        actor_participant=locked_actor,
                                        actor_family_member=locked_actor_family_member,
                                        target_participant=charge_participant,
                                        target_family_member=target_family_member,
                                        booking_link=booking_link,
                                        charge=charge,
                                        action=KioskActionAuditLog.Action.QUICK_BOOKED,
                                        description=f"{charge.booking_reference}: Schnellbuchung erstellt.",
                                        before={},
                                        after=kiosk_charge_audit_snapshot(charge),
                                    )
                                transaction.on_commit(
                                    partial(
                                        _notify_linked_booking_by_id,
                                        charge.pk,
                                        locked_actor.pk,
                                        actor_display_name=(
                                            locked_actor_family_member.full_name
                                            if locked_actor_family_member is not None
                                            else locked_actor.full_name
                                        ),
                                        cancelled=False,
                                    )
                                )
                    except IntegrityError:
                        if (
                            booking_nonce is None
                            or not Charge.objects.filter(kiosk_confirmation_nonce=booking_nonce).exists()
                        ):
                            raise
                        messages.info(request, "Diese Bestätigung wurde bereits verarbeitet.")
                        return redirect(_kiosk_route(kiosk_mode, "home"))
                    messages.success(request, f"{rule.name} gebucht.")
                    return redirect(_kiosk_route(kiosk_mode, "home"))
        elif request.POST.get("action") == "quick_cancel":
            try:
                charge_id = int(request.POST.get("charge_id", ""))
            except ValueError:
                charge_id = None
            with transaction.atomic():
                submitted_charge_qs = Charge.objects.annotate(
                    has_meal_signup=Exists(
                        MealSignup.objects.filter(charge_id=OuterRef("pk")),
                    )
                ).select_related("participant")
                if active_family_member is not None:
                    submitted_charge_qs = submitted_charge_qs.filter(
                        participant=participant,
                        family_member=active_family_member,
                    )
                else:
                    submitted_charge_qs = submitted_charge_qs.filter(
                        Q(participant=participant)
                        | Q(kiosk_booked_by=participant)
                        | Q(participant_id__in=linked_participant_ids),
                    )
                submitted_charge = submitted_charge_qs.filter(
                    pk=charge_id,
                    kind__in=[Charge.Kind.DRINK, Charge.Kind.FOOD],
                    deleted_at__isnull=True,
                    has_meal_signup=False,
                ).first()
                if submitted_charge is None:
                    messages.error(request, "Diese Buchung kann nicht mehr storniert werden.")
                else:
                    creation_audit = (
                        KioskActionAuditLog.objects.select_related(
                            "booking_link",
                            "target_family_member",
                        )
                        .filter(
                            charge=submitted_charge,
                            action=KioskActionAuditLog.Action.QUICK_BOOKED,
                        )
                        .order_by("created_at", "pk")
                        .first()
                    )
                    submitted_target_family_member = (
                        creation_audit.target_family_member if creation_audit is not None else None
                    )
                    dependency_participants = [participant, submitted_charge.participant]
                    dependency_family_members = [active_family_member, submitted_target_family_member]
                    expected_participant_ids = {item.pk for item in dependency_participants}
                    expected_family_member_ids = {item.pk for item in dependency_family_members if item is not None}
                    locked_camp, locked_participants, locked_family_members = _lock_booking_authorization_dependencies(
                        dependency_participants,
                        dependency_family_members,
                        camp=participant.camp,
                    )
                    if feature_id and (denied := _feature_denied(locked_camp, feature_id)):
                        return access_denied(request, detail=denied)
                    if (
                        set(locked_participants) != expected_participant_ids
                        or set(locked_family_members) != expected_family_member_ids
                    ):
                        raise PermissionDenied("Diese Buchung kann nicht mehr storniert werden.")
                    locked_actor = locked_participants[participant.pk]
                    locked_target_participant = locked_participants[submitted_charge.participant_id]
                    locked_actor_family_member = (
                        locked_family_members[active_family_member.pk] if active_family_member is not None else None
                    )
                    locked_target_family_member = (
                        locked_family_members[submitted_target_family_member.pk]
                        if submitted_target_family_member is not None
                        else None
                    )
                    charge_qs = (
                        Charge.objects.select_for_update(of=("self",))
                        .annotate(
                            has_meal_signup=Exists(
                                MealSignup.objects.filter(charge_id=OuterRef("pk")),
                            )
                        )
                        .filter(
                            pk=submitted_charge.pk,
                            participant_id=submitted_charge.participant_id,
                            kiosk_booked_by_id=submitted_charge.kiosk_booked_by_id,
                            kind__in=[Charge.Kind.DRINK, Charge.Kind.FOOD],
                            deleted_at__isnull=True,
                            has_meal_signup=False,
                        )
                    )
                    if locked_actor_family_member is not None:
                        charge_qs = charge_qs.filter(family_member_id=locked_actor_family_member.pk)
                    charge = charge_qs.first()
                    if charge is None or not _is_kiosk_quick_charge_cancelable(
                        charge,
                        locked_actor,
                        authorized_participant_ids=linked_participant_id_set,
                        actor_family_member=locked_actor_family_member,
                    ):
                        messages.error(request, "Diese Buchung kann nicht mehr storniert werden.")
                    else:
                        locked_feature_id = "drinks" if charge.kind == Charge.Kind.DRINK else "meals"
                        if denied := _feature_denied(locked_camp, locked_feature_id):
                            return access_denied(request, detail=denied)
                        booking_link = None
                        if charge.participant_id != locked_actor.pk:
                            booking_link = _lock_accepted_booking_links(
                                locked_actor,
                                [locked_target_participant],
                                family_members=[
                                    locked_actor_family_member,
                                    locked_target_family_member,
                                ],
                                dependencies_locked=True,
                            ).get(charge.participant_id)
                            if booking_link is None:
                                raise PermissionDenied("Die Partner-Vollmacht ist nicht mehr aktiv.")
                        elif charge.kiosk_booked_by_id != locked_actor.pk:
                            booking_link = creation_audit.booking_link if creation_audit is not None else None
                        before = kiosk_charge_audit_snapshot(charge)
                        charge.deleted_at = timezone.now()
                        charge.deleted_by = None
                        charge.save(update_fields=["deleted_at", "deleted_by"])
                        audit_log = None
                        partner_action = charge.participant_id != locked_actor.pk
                        if partner_action or charge.kiosk_booked_by_id != charge.participant_id:
                            audit_log = create_kiosk_action_audit_log(
                                camp=locked_camp,
                                actor_participant=locked_actor,
                                actor_family_member=locked_actor_family_member,
                                target_participant=locked_target_participant,
                                target_family_member=locked_target_family_member,
                                booking_link=booking_link,
                                charge=charge,
                                action=KioskActionAuditLog.Action.QUICK_CANCELLED,
                                description=f"{charge.booking_reference}: Schnellbuchung storniert.",
                                before=before,
                                after=kiosk_charge_audit_snapshot(charge),
                            )
                        if audit_log is not None and partner_action:
                            transaction.on_commit(partial(_notify_kiosk_partner_action_by_id, audit_log.pk))
                        else:
                            transaction.on_commit(
                                partial(
                                    _notify_linked_booking_by_id,
                                    charge.pk,
                                    locked_actor.pk,
                                    actor_display_name=(
                                        locked_actor_family_member.full_name
                                        if locked_actor_family_member is not None
                                        else locked_actor.full_name
                                    ),
                                    cancelled=True,
                                )
                            )
                        messages.success(request, "Buchung wurde storniert.")
                        return redirect(_kiosk_route(kiosk_mode, "home"))
        elif request.POST.get("action") == "meal":
            meal_form = MealBookingForm(request.POST, participant=participant, prefix="meal")
            if meal_form.is_valid():
                meal_dates = meal_form.cleaned_data["meal_dates"]
                meal = meal_form.cleaned_data["meal"]
                override_states, sent_order_dates = preload_meal_booking_state_inputs(
                    participant.camp,
                    meal_dates,
                    meal=meal,
                )
                for meal_date in meal_dates:
                    booking_state = meal_booking_state(
                        participant.camp,
                        meal_date,
                        meal=meal,
                        override_states=override_states,
                        sent_order_dates=sent_order_dates,
                    )
                    if booking_state["locked"]:
                        meal_form.add_error(None, booking_state["message"])
                selected_tokens = list(dict.fromkeys(request.POST.getlist("meal-target")))
                targets_by_token = _target_lookup(meal_targets)
                if not selected_tokens and request.POST.get("meal-targets-submitted") != "1":
                    selected_tokens = [default_booking_target_token]
                if any(token not in targets_by_token for token in selected_tokens):
                    meal_form.add_error(None, "Mindestens eine ausgewählte Person ist nicht verfügbar.")
                selected_targets = [targets_by_token[token] for token in selected_tokens if token in targets_by_token]
                if not selected_targets:
                    meal_form.add_error(None, "Bitte mindestens eine Person auswählen.")
                missing_prices = []
                invalid_variants = []
                bookings = []
                for target in selected_targets:
                    variant = request.POST.get(f"meal-variant-{target['token']}") or meal_form.cleaned_data["variant"]
                    valid_variants = {choice[0] for choice in target["variant_choices"]}
                    if variant not in valid_variants:
                        invalid_variants.append(target["name"])
                        continue
                    for meal_date in meal_dates:
                        price_rule = resolve_meal_price_rule(
                            participant.camp,
                            meal,
                            meal_date,
                            is_child=target["is_child"],
                            is_companion=target["is_companion"],
                        )
                        if price_rule is None:
                            missing_prices.append(f"{target['name']} am {meal_date:%d.%m.%Y}")
                            continue
                        bookings.append((target, meal_date, variant, price_rule))
                if invalid_variants:
                    meal_form.add_error(None, "Bitte für jede ausgewählte Person eine gültige Variante auswählen.")
                if missing_prices:
                    meal_form.add_error(
                        None,
                        "Für diese Mahlzeit ist kein Preis hinterlegt: " + ", ".join(missing_prices),
                    )
                if not meal_form.errors:
                    with transaction.atomic():
                        booking_participants = [
                            target["object"] if target["kind"] == "participant" else target["object"].guardian
                            for target, _meal_date, _variant, _price_rule in bookings
                        ]
                        booking_family_members = [active_family_member]
                        booking_family_members.extend(
                            target["object"]
                            for target, _meal_date, _variant, _price_rule in bookings
                            if target["kind"] == "family"
                        )
                        expected_participant_ids = {participant.pk, *(item.pk for item in booking_participants)}
                        expected_family_member_ids = {
                            member.pk for member in booking_family_members if member is not None
                        }
                        _locked_camp, locked_participants, locked_family_members = (
                            _lock_booking_authorization_dependencies(
                                [participant, *booking_participants],
                                booking_family_members,
                                camp=participant.camp,
                            )
                        )
                        if denied := _feature_denied(_locked_camp, "meals"):
                            return access_denied(request, detail=denied)
                        locked_override_states, locked_sent_order_dates = preload_meal_booking_state_inputs(
                            _locked_camp,
                            meal_dates,
                            meal=meal,
                        )
                        for meal_date in meal_dates:
                            locked_booking_state = meal_booking_state(
                                _locked_camp,
                                meal_date,
                                meal=meal,
                                override_states=locked_override_states,
                                sent_order_dates=locked_sent_order_dates,
                            )
                            if locked_booking_state["locked"]:
                                messages.error(request, locked_booking_state["message"])
                                return redirect(f"{reverse(_kiosk_route(kiosk_mode, 'home'))}?dialog=meal-calendar")
                        if (
                            set(locked_participants) != expected_participant_ids
                            or set(locked_family_members) != expected_family_member_ids
                        ):
                            raise PermissionDenied("Das Buchungsziel ist nicht mehr verfügbar.")
                        locked_actor = locked_participants[participant.pk]
                        locked_actor_family_member = (
                            locked_family_members[active_family_member.pk] if active_family_member is not None else None
                        )
                        locked_booking_participants = [locked_participants[item.pk] for item in booking_participants]
                        locked_booking_family_members = [
                            locked_family_members[member.pk] for member in booking_family_members if member is not None
                        ]
                        locked_price_rules = _lock_kiosk_price_rules(_locked_camp)
                        locked_bookings = []
                        for target, meal_date, variant, submitted_price_rule in bookings:
                            target_object = target["object"]
                            locked_target_object = (
                                locked_participants[target_object.pk]
                                if target["kind"] == "participant"
                                else locked_family_members[target_object.pk]
                            )
                            locked_target = {**target, "object": locked_target_object}
                            locked_price_rule = _revalidate_locked_meal_price_rule(
                                locked_price_rules=locked_price_rules,
                                submitted_price_rule=submitted_price_rule,
                                camp=_locked_camp,
                                meal=meal,
                                meal_date=meal_date,
                                is_child=locked_target_object.is_child,
                                is_companion=(
                                    locked_target_object.role == ParticipantFamilyMember.Role.COMPANION
                                    if isinstance(locked_target_object, ParticipantFamilyMember)
                                    else locked_target_object.is_companion
                                ),
                            )
                            locked_bookings.append((locked_target, meal_date, variant, locked_price_rule))
                        locked_signups, created_signup_keys = _lock_meal_signups_for_bookings(
                            locked_bookings,
                            meal,
                        )
                        locked_booking_links = _lock_accepted_booking_links(
                            locked_actor,
                            locked_booking_participants,
                            family_members=locked_booking_family_members,
                            dependencies_locked=True,
                        )
                        for target, meal_date, variant, price_rule in locked_bookings:
                            signup_key = _meal_signup_key(target, meal_date, meal)
                            target_object = target["object"]
                            target_participant_id = (
                                target_object.pk if target["kind"] == "participant" else target_object.guardian_id
                            )
                            _book_meal_for_target(
                                target,
                                meal_date,
                                meal,
                                variant,
                                price_rule,
                                locked_actor,
                                locked_actor_family_member,
                                prelocked_signup=locked_signups.get(signup_key),
                                signup_lock_acquired=True,
                                signup_was_created=signup_key in created_signup_keys,
                                prelocked_booking_link=locked_booking_links.get(target_participant_id),
                                booking_link_lock_acquired=True,
                                dependencies_lock_acquired=True,
                                price_rule_lock_acquired=True,
                            )
                    day_label = "Tag" if len(meal_dates) == 1 else "Tage"
                    person_label = "Person" if len(selected_targets) == 1 else "Personen"
                    messages.success(
                        request,
                        f"Essensanmeldung wurde für {len(meal_dates)} {day_label} und "
                        f"{len(selected_targets)} {person_label} gespeichert.",
                    )
                    return redirect(f"{reverse(_kiosk_route(kiosk_mode, 'home'))}?dialog=meal-calendar")
        elif request.POST.get("action") == "meal_retract":
            signup_id = _positive_int_or_none(request.POST.get("meal_signup_id"))
            targets_by_token = _target_lookup(meal_targets)
            signup = None
            if signup_id is not None:
                signup = (
                    MealSignup.objects.select_related("participant", "family_member", "charge")
                    .filter(pk=signup_id, status=MealSignup.Status.ACTIVE)
                    .first()
                )
            if signup is None or _target_token_for_signup(signup) not in targets_by_token:
                messages.error(request, "Essensanmeldung wurde nicht gefunden.")
            elif not _kiosk_meal_retraction_allowed(participant.camp, signup.meal):
                messages.error(request, "Diese Funktion ist erst ab Lagerbeginn verfügbar.")
                return redirect(_kiosk_route(kiosk_mode, "home"))
            elif is_meal_change_locked(participant.camp, signup.meal_date, meal=signup.meal):
                messages.error(request, meal_change_lock_message(participant.camp, signup.meal_date, meal=signup.meal))
            elif signup.participant_id != participant.pk and not _matches_kiosk_meal_retraction(
                request.POST.get("meal_retraction_token", ""),
                participant,
                signup,
            ):
                messages.error(
                    request,
                    "Bitte bestätige die Rücknahme der Partner-Essensanmeldung erneut.",
                )
            else:
                with transaction.atomic():
                    retracted = _retract_meal_signup(
                        signup,
                        participant,
                        active_family_member,
                        confirmation_token=request.POST.get("meal_retraction_token", ""),
                    )
                if retracted:
                    messages.success(request, "Essensanmeldung wurde zurückgenommen.")
                    return redirect(_kiosk_route(kiosk_mode, "home"))
                messages.error(
                    request,
                    "Essensanmeldung wurde zwischenzeitlich geändert. Bitte lade die Seite neu und bestätige erneut.",
                )
        elif request.POST.get("action") == "family_member_create":
            family_member_form = KioskFamilyMemberForm(request.POST, prefix="family")
            if family_member_form.is_valid():
                with transaction.atomic():
                    locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(pk=participant.camp_id)
                    if not feature_enabled(locked_camp, "family"):
                        return access_denied(request, detail="Diese Funktion ist für dieses Lager nicht freigegeben.")
                    locked_participant = Participant.objects.select_for_update().get(
                        pk=participant.pk, camp=locked_camp
                    )
                    family_member = family_member_form.save(commit=False)
                    family_member.guardian = locked_participant
                    family_member.save()
                    if family_member.role == ParticipantFamilyMember.Role.COMPANION:
                        family_member.pin.set_pin(family_member_form.cleaned_data["pin"])
                        family_member.pin.save()
                messages.success(request, "Familienmitglied wurde angelegt.")
                return redirect(_kiosk_route(kiosk_mode, "home"))
        elif request.POST.get("action") == "family_member_pin_set":
            family_member_pin_member_id = _positive_int_or_none(request.POST.get("family_member_id"))
            family_member = None
            if family_member_pin_member_id is not None:
                family_member = (
                    participant.family_members.select_related("pin")
                    .filter(
                        pk=family_member_pin_member_id,
                        role=ParticipantFamilyMember.Role.COMPANION,
                        is_active=True,
                    )
                    .first()
                )
            if family_member is None:
                messages.error(request, "Begleitperson wurde nicht gefunden.")
            else:
                family_member_pin_form = KioskFamilyMemberPinForm(request.POST, prefix="family")
                if family_member_pin_form.is_valid():
                    with transaction.atomic():
                        locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(
                            pk=participant.camp_id
                        )
                        if not feature_enabled(locked_camp, "family"):
                            return access_denied(
                                request, detail="Diese Funktion ist für dieses Lager nicht freigegeben."
                            )
                        locked_participant = Participant.objects.select_for_update().get(
                            pk=participant.pk, camp=locked_camp
                        )
                        locked_member = (
                            ParticipantFamilyMember.objects.select_for_update()
                            .filter(
                                pk=family_member.pk,
                                guardian=locked_participant,
                                role=ParticipantFamilyMember.Role.COMPANION,
                                is_active=True,
                            )
                            .first()
                        )
                        if locked_member is None:
                            messages.error(request, "Begleitperson wurde nicht gefunden.")
                            return redirect(_kiosk_route(kiosk_mode, "home"))
                        pin = ParticipantFamilyMemberPin.objects.select_for_update().get(family_member=locked_member)
                        established = has_usable_recovery_credential(
                            AccountRecoveryToken.Kind.FAMILY_MEMBER_PIN, locked_member
                        )
                        pin.set_pin(family_member_pin_form.cleaned_data["pin"])
                        pin.save()
                        if established:
                            revoke_owner_recovery_push_subscriptions(
                                kind=AccountRecoveryToken.Kind.FAMILY_MEMBER_PIN, owner=locked_member
                            )
                    messages.success(request, f"PIN für {family_member.full_name} wurde gespeichert.")
                    return redirect(_kiosk_route(kiosk_mode, "home"))
        elif request.POST.get("action") == "family_member_deactivate":
            member_id = _positive_int_or_none(request.POST.get("family_member_id"))
            family_member = None
            if member_id is not None:
                family_member = participant.family_members.filter(pk=member_id, is_active=True).first()
            if family_member is not None:
                with transaction.atomic():
                    locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(pk=participant.camp_id)
                    if not feature_enabled(locked_camp, "family"):
                        return access_denied(request, detail="Diese Funktion ist für dieses Lager nicht freigegeben.")
                    locked_participant = Participant.objects.select_for_update().get(
                        pk=participant.pk, camp=locked_camp
                    )
                    locked_member = (
                        ParticipantFamilyMember.objects.select_for_update()
                        .filter(pk=family_member.pk, guardian=locked_participant, is_active=True)
                        .first()
                    )
                    if locked_member is not None:
                        locked_member.is_active = False
                        locked_member.save(update_fields=["is_active", "updated_at"])
                        messages.success(request, "Familienmitglied wurde entfernt.")
                        return redirect(_kiosk_route(kiosk_mode, "home"))
            messages.error(request, "Familienmitglied wurde nicht gefunden.")
        elif request.POST.get("action") == "checkin":
            if _update_kiosk_checkin_dates(request, participant, checkin_participants):
                return redirect(_kiosk_route(kiosk_mode, "home"))
        elif request.POST.get("action") == "update_attendance_dates":
            arrival_str = request.POST.get("arrival_date", "")
            departure_str = request.POST.get("departure_date", "")
            try:
                arrival = datetime.strptime(arrival_str, "%Y-%m-%d").date() if arrival_str else None
                departure = datetime.strptime(departure_str, "%Y-%m-%d").date() if departure_str else None
                if arrival and departure and departure < arrival:
                    messages.error(request, "Das Abreisedatum darf nicht vor dem Anreisedatum liegen.")
                    return redirect(_kiosk_route(kiosk_mode, "home"))
                with transaction.atomic():
                    locked_camp, locked_participants, _locked_family_members = _lock_booking_authorization_dependencies(
                        [participant], camp=participant.camp
                    )
                    locked_participant = locked_participants.get(participant.pk)
                    if locked_participant is None:
                        raise PermissionDenied("Der Check-in-Eintrag ist nicht mehr verfügbar.")
                    if not feature_enabled(locked_camp, "attendance"):
                        raise PermissionDenied("Diese Funktion ist für dieses Lager nicht freigegeben.")
                    if arrival:
                        locked_participant.arrival_date = arrival
                    if departure:
                        locked_participant.departure_date = departure
                    if (
                        locked_participant.arrival_date
                        and locked_participant.departure_date
                        and locked_participant.departure_date >= locked_participant.arrival_date
                    ):
                        locked_participant.booked_nights = (
                            locked_participant.departure_date - locked_participant.arrival_date
                        ).days
                    locked_participant.save(
                        update_fields=["arrival_date", "departure_date", "booked_nights", "updated_at"]
                    )
                messages.success(request, "Anmeldezeitraum wurde aktualisiert.")
            except (ValueError, TypeError):
                messages.error(request, "Ungültiges Datumsformat.")
            return redirect(_kiosk_route(kiosk_mode, "home"))
        elif action == "donate":
            try:
                amount = Decimal(request.POST.get("donation_amount", "0").replace(",", "."))
                if amount > 0:
                    with transaction.atomic():
                        locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(
                            pk=participant.camp_id
                        )
                        if not feature_enabled(locked_camp, "donations"):
                            return access_denied(
                                request, detail="Diese Funktion ist für dieses Lager nicht freigegeben."
                            )
                        Charge.objects.create(
                            participant=participant,
                            kind=Charge.Kind.DONATION,
                            description="Spende am Kiosk",
                            quantity=1,
                            unit_price=amount,
                            kiosk_booked_by=default_booking_target,
                            occurred_on=timezone.localdate(),
                        )
                        create_kiosk_action_audit_log(
                            camp=participant.camp,
                            action=KioskActionAuditLog.Action.QUICK_BOOKED,
                            actor_participant=participant if active_family_member is None else None,
                            actor_family_member=active_family_member,
                            target_participant=participant,
                            description=f"Spende erfasst (Betrag: {amount:.2f} €)",
                        )
                    messages.success(
                        request,
                        f"Vielen Dank für deine Spende von {money_eur(amount)}!",
                        extra_tags="donation-confirmed",
                    )
                else:
                    messages.error(request, "Bitte einen Betrag größer als 0 eingeben.")
            except (ValueError, InvalidOperation):
                messages.error(request, "Ungültiger Betrag eingegeben.")
            return redirect(_kiosk_route(kiosk_mode, "home"))

    # Legacy quick charges can have a family target only on the creation audit.
    booked_family_name = (
        KioskActionAuditLog.objects.filter(
            camp=participant.camp,
            charge_id=OuterRef("pk"),
            action=KioskActionAuditLog.Action.QUICK_BOOKED,
            target_participant_id=OuterRef("participant_id"),
            target_family_member__guardian_id=OuterRef("participant_id"),
        )
        .order_by("created_at", "pk")
        .values("target_display_name_snapshot")[:1]
    )
    recent_quick_charges_qs = Charge.objects.annotate(
        has_meal_signup=Exists(MealSignup.objects.filter(charge_id=OuterRef("pk"))),
        booked_family_name=booked_family_name,
    ).select_related("participant", "family_member", "kiosk_booked_by")
    if active_family_member is not None:
        recent_quick_charges_qs = recent_quick_charges_qs.filter(
            participant=participant,
            family_member=active_family_member,
        )
    else:
        recent_quick_charges_qs = recent_quick_charges_qs.filter(
            Q(participant=participant) | Q(kiosk_booked_by=participant) | Q(participant_id__in=linked_participant_ids),
        )
    recent_quick_charges = list(
        recent_quick_charges_qs.filter(
            kind__in=[Charge.Kind.DRINK, Charge.Kind.FOOD],
            deleted_at__isnull=True,
            kiosk_booked_by__isnull=False,
            has_meal_signup=False,
        )
        .distinct()
        .order_by("-created_at")[:8]
    )
    quick_cancel_now = timezone.now()
    for charge in recent_quick_charges:
        # An inconsistent row must not expose another account's family in a cancellation prompt.
        if charge.family_member_id and charge.family_member.guardian_id != charge.participant_id:
            charge.is_kiosk_cancelable = False
            continue
        charge.is_kiosk_cancelable = _is_kiosk_quick_charge_cancelable(
            charge,
            participant,
            quick_cancel_now,
            authorized_participant_ids=linked_participant_id_set,
            actor_family_member=active_family_member,
        )
    meal_signups = (
        MealSignup.objects.select_related("participant", "family_member", "charge")
        .filter(Q(participant=participant) | Q(participant_id__in=linked_participant_ids))
        .order_by("meal_date", "meal", "participant__last_name", "participant__first_name")
    )
    meal_signups = list(meal_signups)
    for signup in meal_signups:
        signup.requires_partner_retraction_confirmation = signup.participant_id != participant.pk
        signup.retraction_confirmation_token = (
            _sign_kiosk_meal_retraction(participant, signup) if signup.requires_partner_retraction_confirmation else ""
        )
    dinner_calendar_days = _kiosk_meal_calendar(
        participant.camp, participant, meal_signups, meal_targets, meal=MealSignup.Meal.DINNER
    )
    authorized_breakfast_targets = _target_lookup(meal_targets)
    breakfast_signups = [
        signup
        for signup in meal_signups
        if signup.meal == MealSignup.Meal.BREAKFAST and _target_token_for_signup(signup) in authorized_breakfast_targets
    ]
    breakfast_calendar_days = _kiosk_meal_calendar(
        participant.camp, participant, breakfast_signups, meal_targets, meal=MealSignup.Meal.BREAKFAST
    )
    meal_calendar_days = dinner_calendar_days
    is_meal_post = request.method == "POST" and request.POST.get("action") == "meal"
    selected_meal_date_values = set(request.POST.getlist(meal_form.add_prefix("meal_dates"))) if is_meal_post else set()
    breakfast_meal_post = is_meal_post and request.POST.get("meal-meal") == MealSignup.Meal.BREAKFAST
    selected_calendar_days = breakfast_calendar_days if breakfast_meal_post else meal_calendar_days
    for meal_calendar_day in selected_calendar_days:
        meal_calendar_day["selected"] = meal_calendar_day["date"].isoformat() in selected_meal_date_values
    selected_meal_target_tokens = set(request.POST.getlist("meal-target")) if is_meal_post else set()
    if not selected_meal_target_tokens and (not is_meal_post or request.POST.get("meal-targets-submitted") != "1"):
        selected_meal_target_tokens = {default_booking_target_token}
    for meal_target in meal_targets:
        meal_target["meal_selected"] = meal_target["token"] in selected_meal_target_tokens
        meal_target["selected_variant"] = (
            request.POST.get(f"meal-variant-{meal_target['token']}")
            if is_meal_post
            else meal_target["variant_choices"][0][0]
        )
    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    dinner_rule = resolve_meal_price_rule(
        participant.camp,
        PriceRule.MealType.DINNER,
        next_order_date,
        is_child=participant.is_child,
        is_companion=participant.is_companion,
    )
    pending_invites = participant.received_booking_links.select_related("inviter").filter(
        status=ParticipantBookingLink.Status.PENDING,
        inviter__camp=participant.camp,
        inviter__camp__is_active=True,
        inviter__archived_at__isnull=True,
    )
    announcements = list(participant.camp.announcements.filter(is_active=True)[:3])
    historic_settlements = list(_participant_historic_settlements(participant)) if active_family_member is None else []
    latest_settlement = historic_settlements[0] if historic_settlements else None
    archived_settlements = historic_settlements[1:] if len(historic_settlements) > 1 else []
    days_until_start = participant.camp.days_until_start()

    next_order_day = next((day for day in dinner_calendar_days if day["date"] == next_order_date), None)
    today_dinner = next((day for day in dinner_calendar_days if day["date"] == today), None)
    next_open_shift = None
    if kiosk_mode == "private" and show_meal_area and feature_enabled(participant.camp, "shifts"):
        own_assignments = ShiftAssignment.objects.filter(
            shift=OuterRef("pk"), participant=participant, family_member=active_family_member
        )
        next_open_shift = (
            participant.camp.shifts.filter(date__gte=today)
            .annotate(assignments_count=Count("assignments"))
            .filter(assignments_count__lt=F("required_slots"))
            .exclude(Exists(own_assignments))
            .exclude(Exists(ShiftAssignment.objects.filter(shift=OuterRef("pk"), offered_for_exchange=True)))
            .order_by("date", "start_time", "name", "pk")
            .first()
        )
    summary = participant_kiosk_summary(participant)
    balance = summary["balance"]
    context = {
        "participant": participant,
        "kiosk_actor": default_booking_target,
        "kiosk_actor_is_family_member": active_family_member is not None,
        "default_booking_target_token": default_booking_target_token,
        "announcements": announcements,
        "summary": summary,
        "balance_label": "Offener Betrag" if balance > 0 else "Guthaben" if balance < 0 else "Ausgeglichen",
        "is_pre_camp": is_pre_camp,
        "is_post_camp": is_post_camp,
        "preorder_meals": preorder_meals,
        "show_meal_area": show_meal_area,
        "days_until_start": days_until_start,
        "historic_settlements": historic_settlements,
        "latest_settlement": latest_settlement,
        "archived_settlements": archived_settlements,
        "meal_form": meal_form,
        "meal_default_variant": meal_form.fields["variant"].choices[0][0],
        "family_member_form": family_member_form,
        "family_member_pin_form": family_member_pin_form,
        "family_member_pin_member_id": family_member_pin_member_id,
        "pin_change_form": pin_change_form,
        "recent_quick_charges": recent_quick_charges,
        "meal_signups": meal_signups,
        "meal_calendar_days": dinner_calendar_days,
        "dinner_calendar_days": dinner_calendar_days,
        "today_dinner": today_dinner,
        "next_open_shift": next_open_shift,
        "breakfast_calendar_days": breakfast_calendar_days,
        "breakfast_has_bookings": bool(breakfast_signups),
        "breakfast_meal_dialog_open": breakfast_meal_post and bool(meal_form.errors),
        "meal_calendar_groups": _group_kiosk_meal_calendar(dinner_calendar_days),
        "meal_dialog_open": is_meal_post and not breakfast_meal_post and bool(meal_form.errors),
        "meal_dialog_step": "persons" if selected_meal_date_values else "dates",
        "drink_rules": quick_form.fields["price_rule"].queryset.filter(kind=PriceRule.Kind.DRINK),
        "snack_rules": quick_form.fields["price_rule"].queryset.filter(kind=PriceRule.Kind.MEAL),
        "dinner_rule": dinner_rule,
        "quick_form": quick_form,
        "quick_booking_token": _sign_kiosk_quick_booking_token(participant),
        "quick_confirmation": quick_confirmation,
        "kiosk_features": feature_states(participant.camp),
        "meal_targets": meal_targets,
        "checkin_participants": checkin_participants,
        "checkin_available": checkin_available,
        "kiosk_profile_url": reverse(
            _kiosk_route(kiosk_mode, "family-member-profile" if active_family_member is not None else "profile"),
            args=[default_booking_target.pk],
        ),
        "family_members": family_members,
        "pending_invites": pending_invites,
        **_kiosk_context(kiosk_mode, camp=participant.camp),
        "kiosk_contacts": admin_interface_contacts(User),
        "next_order_date": next_order_date,
        "next_meal_order": next_meal_order,
        "next_order_locked": bool(next_order_day and next_order_day["locked"]),
        "today": today,
        "tomorrow": tomorrow,
        "participant_expenses": _annotate_receipt_preview(
            participant.expenses.annotate(
                kiosk_status_order=Case(
                    When(status=Expense.Status.PENDING, then=Value(0)),
                    When(status=Expense.Status.REJECTED, then=Value(1)),
                    When(status=Expense.Status.APPROVED, then=Value(2)),
                    default=Value(3),
                    output_field=IntegerField(),
                )
            ).order_by("kiosk_status_order", "-created_at")
        ),
    }
    return render(request, "billing/kiosk_home.html", context)


@consent_gate_transaction
def kiosk_shared_expense_request(request, kiosk_mode="private"):
    """Create a shared-expense request from the selected kiosk mode."""
    _activate_kiosk_mode(request, kiosk_mode)
    participant = _kiosk_participant(request)
    if not participant:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    if denied := _feature_denied(participant.camp, "expenses"):
        return access_denied(request, detail=denied)
    if operation_redirect := _kiosk_operation_redirect(request, participant, kiosk_mode):
        return operation_redirect

    form = SharedExpenseRequestForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                locked_camp = Camp.objects.select_for_update(of=("self",), no_key=True).get(pk=participant.camp_id)
                if denied := _feature_denied(locked_camp, "expenses"):
                    return access_denied(request, detail=denied)
                expense = form.save(commit=False)
                expense.camp = locked_camp
                expense.participant = participant
                expense.reimbursable = True
                save_expense(expense, enforce_kiosk_limits=True)
                transaction.on_commit(
                    lambda expense_id=expense.pk: notify_expense_submitted(
                        Expense.objects.select_related("participant").get(pk=expense_id)
                    )
                )
        except ExpenseReceiptQuotaExceeded:
            form.add_error(
                "receipt",
                "Das Speicherlimit für Rechnungsbelege ist erreicht. Bitte wende dich an die Lagerleitung.",
            )
        except ExpensePendingRequestLimitExceeded:
            form.add_error(None, "Du hast bereits zu viele offene Anträge. Bitte warte auf die Bearbeitung.")
        except ExpenseReceiptStorageError:
            form.add_error("receipt", "Der Rechnungsbeleg konnte nicht gespeichert werden.")
        else:
            messages.success(request, "Antrag auf Gemeinschaftsausgabe eingereicht.")
            return redirect(_kiosk_route(kiosk_mode, "home"))

    return render(
        request,
        "billing/kiosk_shared_expense_request.html",
        {
            "form": form,
            "title": "Gemeinschaftsausgabe beantragen",
            "participant": participant,
            "kiosk_actor": _kiosk_family_member(request, participant) or participant,
            "camp": participant.camp,
            "cancel_url": reverse(_kiosk_route(kiosk_mode, "home")),
            **_kiosk_context(kiosk_mode, camp=participant.camp),
        },
    )


@consent_gate_transaction
def kiosk_shifts(request, kiosk_mode="private"):
    """Render and process the shift exchange flow in the selected kiosk mode."""
    _activate_kiosk_mode(request, kiosk_mode)
    participant = _kiosk_participant(request)
    if not participant:
        return redirect(_kiosk_route(kiosk_mode, "login"))
    if denied := _feature_denied(participant.camp, "shifts"):
        return access_denied(request, detail=denied)
    if operation_redirect := _kiosk_operation_redirect(request, participant, kiosk_mode):
        return operation_redirect
    session_family_member_id = request.session.get(KIOSK_FAMILY_MEMBER_SESSION_KEY)
    active_family_member = _kiosk_family_member(request, participant)
    if session_family_member_id and active_family_member is None:
        _clear_kiosk_session(request)
        return redirect(_kiosk_route(kiosk_mode, "login"))

    today = timezone.localdate()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "bulk_signup":
            raw_shift_ids = request.POST.getlist("shift_ids")
            shift_ids = [_positive_int_or_none(value) for value in raw_shift_ids]
            if not raw_shift_ids:
                messages.error(request, "Bitte wähle mindestens einen Dienst aus.")
            elif any(shift_id is None for shift_id in shift_ids) or len(set(shift_ids)) != len(shift_ids):
                messages.error(request, "Die ausgewählten Dienste sind ungültig. Es wurde nichts gebucht.")
            else:
                try:
                    booked_shifts, error_message = _book_open_kiosk_shifts(
                        participant,
                        [shift_id for shift_id in shift_ids if shift_id is not None],
                        today,
                        active_family_member,
                    )
                except IntegrityError:
                    booked_shifts, error_message = (
                        [],
                        (
                            "Mindestens ein ausgewählter Dienst wurde gerade anderweitig gebucht. "
                            "Es wurde nichts gebucht."
                        ),
                    )
                if error_message:
                    messages.error(request, error_message)
                else:
                    messages.success(request, f"Du hast {len(booked_shifts)} Dienste übernommen.")
            return _kiosk_shift_redirect(request, kiosk_mode)

        shift_id = _positive_int_or_none(request.POST.get("shift_id"))
        if shift_id is None:
            messages.error(request, "Dienst wurde nicht gefunden.")
            return _kiosk_shift_redirect(request, kiosk_mode)
        shift = get_object_or_404(Shift, pk=shift_id, camp=participant.camp)

        if action == "signup":
            with transaction.atomic():
                locked_identity = _lock_kiosk_shift_identity(participant, active_family_member)
                if locked_identity is None:
                    messages.error(request, "Die Begleitung ist nicht mehr für dieses Konto verfügbar.")
                    return _kiosk_shift_redirect(request, kiosk_mode)
                participant, active_family_member = locked_identity
                shift = Shift.objects.select_for_update().get(pk=shift_id, camp=participant.camp)
                own_assignment_filter = {"participant": participant, "family_member": active_family_member}
                if ShiftAssignment.objects.filter(shift=shift, **own_assignment_filter).exists():
                    messages.error(request, "Du bist für diesen Dienst bereits eingetragen.")
                elif not shift.is_full:
                    ShiftAssignment.objects.create(shift=shift, **own_assignment_filter)
                    messages.success(request, f"Du hast dich für '{shift.name}' eingetragen.")
                else:
                    offered_assignment = (
                        shift.assignments.filter(offered_for_exchange=True)
                        .exclude(participant=participant, family_member=active_family_member)
                        .select_related("participant", "family_member")
                        .first()
                    )
                    if offered_assignment:
                        old_participant = offered_assignment.participant
                        old_family_member_id = offered_assignment.family_member_id
                        old_display_name = offered_assignment.operational_display_name
                        offered_assignment.participant = participant
                        offered_assignment.family_member = active_family_member
                        offered_assignment.offered_for_exchange = False
                        offered_assignment.created_at = timezone.now()
                        offered_assignment.save(
                            update_fields=[
                                "participant",
                                "family_member",
                                "offered_for_exchange",
                                "created_at",
                                "updated_at",
                            ]
                        )
                        transaction.on_commit(
                            partial(
                                _notify_shift_exchange_by_id,
                                offered_assignment.pk,
                                "taken",
                                participant.pk,
                                old_participant.pk,
                                old_family_member_id,
                            )
                        )
                        messages.success(request, f"Du hast den Dienst von {old_display_name} übernommen.")
                    else:
                        messages.error(
                            request, "Dieser Dienst ist voll und es wird aktuell kein Platz zum Tausch angeboten."
                        )
        elif action == "retract":
            with transaction.atomic():
                locked_identity = _lock_kiosk_shift_identity(participant, active_family_member)
                if locked_identity is None:
                    messages.error(request, "Die Begleitung ist nicht mehr für dieses Konto verfügbar.")
                else:
                    participant, active_family_member = locked_identity
                    shift = Shift.objects.select_for_update().get(pk=shift_id, camp=participant.camp)
                    assignment = (
                        ShiftAssignment.objects.select_for_update()
                        .filter(shift=shift, participant=participant, family_member=active_family_member)
                        .first()
                    )
                    if assignment and assignment.created_at >= timezone.now() - timedelta(minutes=15):
                        assignment.delete()
                        messages.success(request, f"Du hast dich aus '{shift.name}' ausgetragen.")
                    else:
                        messages.error(
                            request,
                            "Das Zurückziehen ist nur innerhalb von 15 Minuten nach dem Eintragen möglich. "
                            "Bitte biete deinen Dienst zum Tausch an oder wende dich an die Lagerleitung.",
                        )
        elif action == "offer":
            with transaction.atomic():
                locked_identity = _lock_kiosk_shift_identity(participant, active_family_member)
                if locked_identity is None:
                    messages.error(request, "Die Begleitung ist nicht mehr für dieses Konto verfügbar.")
                else:
                    participant, active_family_member = locked_identity
                    shift = Shift.objects.select_for_update().get(pk=shift_id, camp=participant.camp)
                    if shift.date < timezone.localdate():
                        messages.error(request, "Du kannst keine vergangenen Dienste zum Tausch anbieten.")
                    else:
                        assignment = (
                            ShiftAssignment.objects.select_for_update()
                            .filter(shift=shift, participant=participant, family_member=active_family_member)
                            .first()
                        )
                        if assignment is not None:
                            assignment.offered_for_exchange = True
                            assignment.save(update_fields=["offered_for_exchange", "updated_at"])
                            transaction.on_commit(
                                partial(
                                    _notify_shift_exchange_by_id,
                                    assignment.pk,
                                    "offered",
                                    participant.pk,
                                )
                            )
                            messages.success(request, f"Dein Dienst '{shift.name}' wird nun zum Tausch angeboten.")
        elif action == "revoke_offer":
            with transaction.atomic():
                locked_identity = _lock_kiosk_shift_identity(participant, active_family_member)
                if locked_identity is None:
                    messages.error(request, "Die Begleitung ist nicht mehr für dieses Konto verfügbar.")
                else:
                    participant, active_family_member = locked_identity
                    shift = Shift.objects.select_for_update().get(pk=shift_id, camp=participant.camp)
                    assignment = (
                        ShiftAssignment.objects.select_for_update()
                        .filter(shift=shift, participant=participant, family_member=active_family_member)
                        .first()
                    )
                    if assignment is not None and assignment.offered_for_exchange:
                        assignment.offered_for_exchange = False
                        assignment.save(update_fields=["offered_for_exchange", "updated_at"])
                        messages.success(request, f"Du hast das Tauschangebot für '{shift.name}' zurückgezogen.")

        return _kiosk_shift_redirect(request, kiosk_mode)

    shifts = (
        participant.camp.shifts.filter(date__gte=today)
        .prefetch_related("assignments__participant", "assignments__family_member")
        .order_by("date", "start_time")
    )
    shift_date_filter = request.GET.get("date", "").strip()
    shift_name_filter = request.GET.get("name", "").strip()[:120]
    parsed_shift_date = parse_date(shift_date_filter) if shift_date_filter else None
    open_shifts = []
    offered_shifts = []
    my_shifts = []

    retract_cutoff = timezone.now() - timedelta(minutes=15)
    for shift in shifts:
        shift_assignments = list(shift.assignments.all())
        for assignment in shift_assignments:
            display_target = assignment.family_member or assignment.participant
            assignment.display_name = display_target.full_name
            assignment.display_short = f"{display_target.first_name} {display_target.last_name[:1]}."
            assignment.is_current_identity = (
                assignment.participant_id == participant.pk
                and assignment.family_member_id == getattr(active_family_member, "pk", None)
            )
        shift.my_assignment = next(
            (
                a
                for a in shift_assignments
                if a.participant_id == participant.pk
                and a.family_member_id == getattr(active_family_member, "pk", None)
            ),
            None,
        )
        shift.can_retract = bool(shift.my_assignment and shift.my_assignment.created_at >= retract_cutoff)
        shift.has_offers = any(
            a.offered_for_exchange
            and (a.participant_id, a.family_member_id) != (participant.pk, getattr(active_family_member, "pk", None))
            for a in shift_assignments
        )

        if shift.my_assignment:
            my_shifts.append(shift)
        elif shift.has_offers:
            offered_assignment = next(
                a
                for a in shift_assignments
                if a.offered_for_exchange
                and (a.participant_id, a.family_member_id)
                != (participant.pk, getattr(active_family_member, "pk", None))
            )
            shift.offered_by = (
                offered_assignment.family_member.full_name
                if offered_assignment.family_member_id
                else offered_assignment.participant.full_name
            )
            offered_shifts.append(shift)
        else:
            open_shifts.append(shift)

    shift_dates = sorted({shift.date for shift in open_shifts})
    shift_name_choices = {shift.name for shift in open_shifts}
    if shift_name_filter:
        shift_name_choices.add(shift_name_filter)
    shift_name_choices = sorted(shift_name_choices, key=str.casefold)
    if parsed_shift_date:
        open_shifts = [shift for shift in open_shifts if shift.date == parsed_shift_date]
    if shift_name_filter:
        open_shifts = [shift for shift in open_shifts if shift_name_filter.casefold() in shift.name.casefold()]

    return render(
        request,
        "billing/kiosk_shifts.html",
        {
            "participant": participant,
            "active_family_member": active_family_member,
            "shift_progress_completed": (
                ShiftAssignment.objects.filter(
                    participant=participant,
                    family_member=active_family_member,
                ).count()
                if active_family_member is not None
                else participant.completed_shifts
            ),
            "shift_progress_target": (
                active_family_member.target_shifts if active_family_member is not None else participant.target_shifts
            ),
            "open_shifts": open_shifts,
            "has_selectable_open_shifts": any(not shift.is_full for shift in open_shifts),
            "offered_shifts": offered_shifts,
            "my_shifts": my_shifts,
            "shift_dates": shift_dates,
            "shift_date_filter": shift_date_filter,
            "shift_name_filter": shift_name_filter,
            "shift_name_choices": shift_name_choices,
            "today": today,
            **_kiosk_context(kiosk_mode, camp=participant.camp),
        },
    )


def kiosk_information_context(request: HttpRequest, kiosk_mode: str) -> dict[str, Any]:
    """Use the signed-in navigation only for the current kiosk and camp."""
    access = getattr(request, "kiosk_access", None)
    if access is not None and request.session.get(KIOSK_MODE_SESSION_KEY) == kiosk_mode:
        participant = _kiosk_participant(request)
        if participant is not None and participant.camp_id == access.camp_id:
            actor = _kiosk_family_member(request, participant) or participant
            # The shared help route is outside the kiosk URL namespace and its gate.
            if request.resolver_match and request.resolver_match.url_name == "user-guide":
                request.kiosk_consent_pending = participant_consent_is_pending(actor)  # type: ignore[attr-defined]
            return {
                **_kiosk_context(kiosk_mode, camp=participant.camp),
                "base_template": "billing/kiosk_subpage.html",
                "participant": participant,
                "kiosk_actor": actor,
            }
    return {**_kiosk_context(kiosk_mode), "base_template": "billing/kiosk_base.html"}


def user_guide(request: HttpRequest) -> HttpResponse:
    """Render the built-in kiosk user documentation."""
    mode = "central" if request.session.get(KIOSK_MODE_SESSION_KEY) == "central" else "private"
    return render(request, "billing/user_guide.html", kiosk_information_context(request, mode))


@login_required
def admin_guide(request: HttpRequest) -> HttpResponse:
    """Render the built-in admin documentation."""
    return render(request, "billing/admin_guide.html")


@superuser_required
def debug_ip(request: HttpRequest) -> HttpResponse:
    """Debug endpoint to check proxy IPs and headers."""
    import os

    headers_of_interest = [
        "HTTP_X_FORWARDED_FOR",
        "HTTP_X_REAL_IP",
        "HTTP_CF_CONNECTING_IP",
        "REMOTE_ADDR",
        "HTTP_FORWARDED",
        "HTTP_HOST",
    ]
    data = {k: request.META.get(k) for k in headers_of_interest}
    data["ENV_PROXY"] = os.getenv("KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES", "")
    data["ENV_GUNICORN"] = os.getenv("GUNICORN_CMD_ARGS", "")
    return JsonResponse(data)
