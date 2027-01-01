"""Synthetic authority for disposable test databases only."""

from datetime import timedelta

from django.utils import timezone


class TestAuthority:
    __test__ = False
    revision = "1"
    tenant = "synthetic"
    generation = "test-generation-1"
    scopes = ("shifts",)

    def current(self, camp_id, participant_id):
        from billing.offline_shifts import Grant

        return Grant(
            self.tenant,
            self.generation,
            self.revision,
            camp_id,
            participant_id,
            timezone.now() + timedelta(hours=1),
            scopes=self.scopes,
        )

    def admit(self, claim):
        return claim
