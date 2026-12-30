"""Invalidate issued offer sets in the same database as the edited camp, including ORM bulk paths."""

from collections.abc import Iterable
from typing import Any

from django.db import models, transaction
from django.utils import timezone


def invalidate(camp_ids: Iterable[int], using: str, *, drinks: bool, meals: bool) -> None:
    from .models import OfflineCatalog

    # An outstanding grant can outlive a temporarily disabled adapter. Never
    # condition this write on current availability of the admission service.
    now = timezone.now()
    live = OfflineCatalog.objects.using(using).filter(camp_id__in=camp_ids, expires_at__gt=now)
    if drinks:
        live.filter(drinks_changed_at__isnull=True).update(drinks_changed_at=now)
    if meals:
        live.filter(meals_changed_at__isnull=True).update(meals_changed_at=now)


class OfferQuerySet(models.QuerySet):
    """Cover update/bulk_update and bulk_create, which bypass model save signals."""

    def update(self, **kwargs: Any) -> int:
        self._for_write = True
        using = self.db
        with transaction.atomic(using=using):
            # Capture the previous scope before changing a field in the filter.
            if self.model._meta.model_name == "pricerule":
                previous = set(self.select_for_update().values_list("camp_id", "kind"))
                camps = {camp_id for camp_id, _ in previous}
                kinds = {kind for _, kind in previous}
                if "kind" in kwargs:
                    changed = kwargs["kind"]
                    kinds.update([changed] if isinstance(changed, str) else ["drink", "meal"])
            else:
                camps = set(self.select_for_update().values_list("camp_id", flat=True))
                kinds = {"meal"}
            count = super().update(**kwargs)
            if count:
                target = kwargs.get("camp_id", getattr(kwargs.get("camp"), "pk", None))
                if isinstance(target, int):
                    camps.add(target)
                invalidate(camps, using, drinks="drink" in kinds, meals="meal" in kinds)
            return count

    def bulk_create(self, objs, *args, **kwargs):
        self._for_write = True
        with transaction.atomic(using=self.db):
            saved = super().bulk_create(objs, *args, **kwargs)
            if saved:
                kinds = {getattr(obj, "kind", "meal") for obj in saved}
                if kwargs.get("update_conflicts") and self.model._meta.model_name == "pricerule":
                    kinds.update(["drink", "meal"])
                invalidate(
                    {obj.camp_id for obj in saved},
                    self.db,
                    drinks="drink" in kinds,
                    meals="meal" in kinds,
                )
            return saved
