from django.apps import apps
from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import Camp, Expense, Participant, ParticipantFamilyMember, ParticipantFamilyMemberPin, ParticipantPin
from .receipt_storage import delete_receipt_if_unreferenced


@receiver(pre_save, sender=Expense)
def capture_previous_expense_receipt(sender, instance, raw=False, using=None, update_fields=None, **kwargs):
    """Capture an Expense's existing receipt path before a save can overwrite or clear it."""
    if raw or instance.pk is None:
        return
    if update_fields is not None and "receipt" not in update_fields:
        return
    db_alias = using or "default"
    old_name = Expense.objects.using(db_alias).filter(pk=instance.pk).values_list("receipt", flat=True).first() or ""
    instance._previous_receipt_name = old_name
    instance._previous_receipt_storage = instance.receipt.storage


@receiver(post_save, sender=Expense)
def cleanup_replaced_expense_receipt(sender, instance, using=None, **kwargs):
    """Delete an unreferenced previous receipt file after a committed Expense replacement or clear."""
    old_name = instance.__dict__.pop("_previous_receipt_name", "")
    old_storage = instance.__dict__.pop("_previous_receipt_storage", None)
    new_name = (instance.receipt.name or "") if instance.receipt else ""
    if old_name and old_name != new_name:
        db_alias = using or "default"
        storage = old_storage or instance.receipt.storage
        transaction.on_commit(
            lambda name=old_name, st=storage, db=db_alias: delete_receipt_if_unreferenced(name, storage=st, using=db),
            using=db_alias,
        )


@receiver(post_delete, sender=Expense)
def cleanup_deleted_expense_receipt(sender, instance, using=None, **kwargs):
    """Delete an Expense's receipt file after the database deletion commits."""
    receipt_name = (instance.receipt.name or "") if instance.receipt else ""
    if receipt_name:
        db_alias = using or "default"
        storage = instance.receipt.storage
        transaction.on_commit(
            lambda name=receipt_name, st=storage, db=db_alias: delete_receipt_if_unreferenced(
                name, storage=st, using=db
            ),
            using=db_alias,
        )


@receiver(post_delete, sender=Camp)
def activate_remaining_camp(sender, **kwargs):
    if not Camp.objects.filter(is_active=True).exists():
        remaining = Camp.objects.order_by("-updated_at", "-pk").first()
        if remaining is not None:
            remaining.is_active = True
            remaining.save(update_fields=["is_active"])


@receiver(post_save, sender=Participant)
def create_participant_pin(sender, instance, created, **kwargs):
    if created:
        ParticipantPin.objects.get_or_create(participant=instance)


@receiver(post_save, sender=ParticipantFamilyMember)
def create_family_member_pin(sender, instance, created, **kwargs):
    if instance.role == ParticipantFamilyMember.Role.COMPANION:
        ParticipantFamilyMemberPin.objects.get_or_create(family_member=instance)


def remove_local_seed_ownership(sender, instance, using, **kwargs):
    """Never transfer seed ownership to a later row reusing a deleted primary key."""
    from .models import LocalSeedOwnership

    if sender._meta.apps is apps:
        LocalSeedOwnership.objects.using(using).filter(
            model_label=sender._meta.label_lower, object_id=str(instance.pk)
        ).delete()


SEED_OWNERSHIP_MODELS = {
    "auth.user",
    "billing.camp",
    "billing.campkioskaccess",
    "billing.participant",
    "billing.participantpin",
    "billing.participantfamilymember",
    "billing.participantfamilymemberpin",
    "billing.participantbookinglink",
    "billing.attendanceday",
    "billing.mealplanentry",
    "billing.mealbookingoverride",
    "billing.mealorder",
    "billing.mealsignup",
    "billing.charge",
    "billing.bookingauditlog",
    "billing.payment",
    "billing.expense",
    "billing.expenseallocation",
    "billing.settlementrun",
    "billing.settlement",
    "billing.pricerule",
}

for model_label in SEED_OWNERSHIP_MODELS:
    post_delete.connect(
        remove_local_seed_ownership,
        sender=apps.get_model(model_label),
        dispatch_uid=f"billing.seed_ownership_cleanup.{model_label}",
    )


@receiver(post_save, sender="billing.PriceRule")
@receiver(post_delete, sender="billing.PriceRule")
@receiver(post_save, sender="billing.MealOrder")
@receiver(post_delete, sender="billing.MealOrder")
@receiver(post_save, sender="billing.MealBookingOverride")
@receiver(post_delete, sender="billing.MealBookingOverride")
@receiver(post_save, sender="billing.MealPlanEntry")
@receiver(post_delete, sender="billing.MealPlanEntry")
def mark_offline_offer_change(sender, instance, using, raw=False, **kwargs):
    """Keep the first intervening edit, even if a later edit restores the exact same values."""
    from .models import PriceRule
    from .offline_versions import invalidate

    drink = isinstance(instance, PriceRule) and instance.kind == PriceRule.Kind.DRINK
    meal = not isinstance(instance, PriceRule) or instance.kind == PriceRule.Kind.MEAL
    if drink or meal:
        invalidate([instance.camp_id], using, drinks=drink, meals=meal)
