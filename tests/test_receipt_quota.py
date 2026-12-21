"""Regression tests for existing receipt accounting and serialized quota checks."""

from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from threading import Barrier
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, connection, connections, transaction

from billing import services
from billing.models import Camp, Expense
from tests.factories import ExpenseFactory, ParticipantFactory


@pytest.mark.django_db
def test_backfill_counts_stored_plaintext_and_reserves_for_unavailable_files(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    owner = ParticipantFactory()
    content = b"synthetic receipt"
    stored = ExpenseFactory(participant=owner, receipt=SimpleUploadedFile("test.pdf", content))
    absent = ExpenseFactory(participant=owner, receipt="receipts/absent.pdf")
    empty = ExpenseFactory(participant=owner)
    migration = import_module("billing.migrations.0105_expense_receipt_size")
    migration.backfill_receipt_sizes(apps, SimpleNamespace(connection=connection))
    for expense, size in [(stored, len(content)), (absent, 5 * 1024 * 1024), (empty, 0)]:
        expense.refresh_from_db()
        assert expense.receipt_size == size


@pytest.mark.django_db(transaction=True)
def test_one_remaining_request_slot_is_reserved_once(settings):
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL row locks required")
    settings.KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = 1
    owner = ParticipantFactory()
    start = Barrier(2, timeout=10)

    def submit():
        close_old_connections()
        try:
            expense = ExpenseFactory.build(participant=owner)
            start.wait()
            with transaction.atomic():
                expense.camp = Camp.objects.select_for_update(no_key=True).get(pk=owner.camp_id)
                services.save_expense(expense, enforce_kiosk_limits=True)
            return "saved"
        except services.ExpensePendingRequestLimitExceeded:
            return "full"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        submissions = [pool.submit(submit) for _ in range(2)]
        assert sorted(job.result(timeout=15) for job in submissions) == ["full", "saved"]
    assert Expense.objects.filter(participant=owner).count() == 1
