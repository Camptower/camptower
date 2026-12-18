# Finanzen und Abrechnung

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

| Wenn du … | Lies zuerst | Regel und Nachweis |
| --- | --- | --- |
| einen Abrechnungslauf oder historischen Export änderst | [`create_settlement_run`](../../src/billing/services.py#L2507-L2551) | Ein Lauf speichert pro Lager eine neue Version und die Abrechnung als Snapshot. Historische Exporte lesen den gespeicherten Stand, nicht aktuelle Preise oder Personendaten. Admin darf Läufe erstellen; Bearbeiter darf Läufe ansehen, aber nicht erstellen. [Versions- und Exporttests](../../tests/test_settlement_runs.py#L18-L37), [Rollen und historischer Export](../../tests/test_settlement_runs.py#L139-L177). |
| Guthaben auszahlen willst | [Entscheidung zur Auszahlung](../../docs/adr-443-credit-payout.md), [`create_credit_payout`](../../src/billing/services.py#L555-L612) | Auszahlung ist ein eigener, positiver Eintrag, keine negative Zahlung. Der Dienst sperrt die Teilnehmerzeile, berechnet das verfügbare Guthaben erneut und prüft den Idempotenzschlüssel. Gleicher Schlüssel mit denselben Daten erzeugt keinen zweiten Eintrag. Geänderte Daten werden abgelehnt. [Auszahlungs- und Wiederholungstests](../../tests/test_credit_payout.py#L80-L162). |
| Zahlungen aus dem Audit wiederherstellst | [`PaymentAuditLogAdmin`](../../src/billing/admin.py#L531-L548), [`restore_payment_from_audit_log`](../../src/billing/services.py#L1687-L1724) | Audit-Einträge selbst sind über den Django-Admin nicht bearbeitbar. Fachliche Wiederherstellung ist ein eigener Vorgang für eine noch gelöschte Zahlung, keine Korrektur des Audit-Eintrags. [Wiederherstellung und Verweigerung für Bearbeiter](../../tests/test_payment_audit.py#L500-L540). |

Für eine Abrechnungsänderung sowohl das aktuelle Ergebnis als auch einen historischen Snapshot prüfen. Bei Schreibaktionen auch Rolle und Wiederholung prüfen; keine echten Zahlungs- oder Personendaten in Beispiele übernehmen.

Im Redesign-Draft öffnen Admin und Bearbeiter aktuelle Teilnehmerabrechnungen unter „Teilnehmende → Teilnehmerabrechnungen“. Summen und gespeicherte Läufe bleiben in der Lagerübersicht. Die [Testabdeckung](../../tests/test_camp_detail_finance_table_contract.py) prüft beide Einstiege.
