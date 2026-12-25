"""Verify the email-provider migration can follow either existing migration history."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader

MAIN_TARGET = ("billing", "0112_merge_tariffs_and_settings")
PROVIDER_TARGET = ("billing", "0109_email_provider_configuration")
MERGE_TARGET = ("billing", "0113_merge_email_provider_and_settings")
COMMON_TARGET = ("billing", "0106_passkeyauthenticationattempt")


def test_email_provider_migration_has_one_billing_leaf():
    graph = MigrationLoader(None).graph
    leaves = graph.leaf_nodes("billing")
    assert len(leaves) == 1
    assert MERGE_TARGET in graph.forwards_plan(leaves[0])
    assert {node.key for node in graph.node_map[MERGE_TARGET].parents} == {MAIN_TARGET, PROVIDER_TARGET}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first", [MAIN_TARGET, PROVIDER_TARGET])
def test_email_provider_merge_preserves_configuration(first):
    try:
        MigrationExecutor(connection).migrate([COMMON_TARGET])
        previous = MigrationExecutor(connection).migrate([first]).apps
        config = previous.get_model("billing", "EmailConfiguration")
        smtp = config.objects.create(
            pk=1,
            enabled=True,
            host="smtp.example.test",
            port=465,
            username="synthetic-user",
            password_encrypted="synthetic-smtp-ciphertext",
            security="ssl",
            from_name="CampTower",
            from_email="sender@example.test",
            reply_to="reply@example.test",
            timeout=17,
        )
        if first == PROVIDER_TARGET:
            smtp.provider = "cloudflare"
            smtp.cloudflare_account_id = "a" * 32
            smtp.cloudflare_token_encrypted = "synthetic-cloudflare-ciphertext"
            smtp.save()
        current = MigrationExecutor(connection).migrate([MERGE_TARGET]).apps
        saved = current.get_model("billing", "EmailConfiguration").objects.get(pk=smtp.pk)
        assert saved.enabled is True
        assert (saved.host, saved.port, saved.username, saved.password_encrypted, saved.security) == (
            "smtp.example.test",
            465,
            "synthetic-user",
            "synthetic-smtp-ciphertext",
            "ssl",
        )
        assert (saved.from_name, saved.from_email, saved.reply_to, saved.timeout) == (
            "CampTower",
            "sender@example.test",
            "reply@example.test",
            17,
        )
        expected = (
            ("cloudflare", "a" * 32, "synthetic-cloudflare-ciphertext")
            if first == PROVIDER_TARGET
            else ("smtp", "", "")
        )
        assert (saved.provider, saved.cloudflare_account_id, saved.cloudflare_token_encrypted) == expected
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
