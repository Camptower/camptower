"""Per-camp DATEV history must survive changes to camps and user accounts."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from billing.models import DatevProfileRevision
from tests.factories import CampFactory, SuperUserFactory

pytestmark = pytest.mark.django_db


def test_revision_numbers_are_positive_and_unique_within_each_camp():
    first = CampFactory()
    second = CampFactory(name="Zweites Lager")
    values = {"action": "fallback", "actor_id": 1, "profile": {}}
    for camp in (first, second):
        DatevProfileRevision.objects.create(camp=camp, revision=1, **values)
    for number in (0, 1):
        with pytest.raises(IntegrityError), transaction.atomic():
            DatevProfileRevision.objects.create(camp=first, revision=number, **values)
    DatevProfileRevision.objects.create(camp=first, revision=2, **values)
    assert list(first.datev_profile_revisions.values_list("revision", flat=True)) == [2, 1]
    assert list(second.datev_profile_revisions.values_list("revision", flat=True)) == [1]
    assert DatevProfileRevision._meta.default_permissions == ()


def test_history_is_append_only_and_survives_fallback_and_account_deletion():
    actor = SuperUserFactory()
    actor_id = actor.pk
    camp = CampFactory()
    row = DatevProfileRevision.objects.create(camp=camp, actor_id=actor_id, revision=1, action="fallback", profile={})
    actor.delete()
    other = CampFactory(name="Aktives Lager")
    camp.refresh_from_db()
    assert not camp.is_active
    with pytest.raises(ProtectedError):
        camp.delete()
    row.actor_id = actor_id + 1
    with pytest.raises(ValidationError):
        row.save()
    with pytest.raises(ValidationError):
        row.delete()
    history = camp.datev_profile_revisions.all()
    with pytest.raises(ValidationError):
        history.update(actor_id=actor_id + 1)
    with pytest.raises(ValidationError):
        history.delete()
    with pytest.raises(ValidationError):
        history.bulk_create([row], update_conflicts=True, update_fields=["actor_id"], unique_fields=["id"])
    with pytest.raises(ValidationError):
        other.datev_profile_revisions.add(row)
    assert history.get().actor_id == actor_id


@pytest.mark.parametrize(
    "action, profile", [("fallback", {"header": {}}), ("edit", {}), ("import", {}), ("unknown", {"header": {}})]
)
def test_only_fallback_can_and_must_have_an_empty_snapshot(action, profile):
    camp = CampFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        DatevProfileRevision.objects.create(camp=camp, actor_id=1, revision=1, action=action, profile=profile)
