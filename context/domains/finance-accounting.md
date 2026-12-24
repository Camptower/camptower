# Finanzen und Abrechnung

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

| Wenn du … | Lies zuerst | Regel und Nachweis |
| --- | --- | --- |
| einen Abrechnungslauf oder historischen Export änderst | [`create_settlement_run`](../../src/billing/services.py#L2507-L2551) | Ein Lauf speichert pro Lager eine neue Version und die Abrechnung als Snapshot. Lauf und Auslagenfreigabe sperren zuerst dasselbe Lager, damit Umlage und Erstattung nur vollständig vor oder nach einer Freigabe in den Snapshot eingehen. Historische Exporte lesen den gespeicherten Stand, nicht aktuelle Preise oder Personendaten. Admin darf Läufe erstellen; Bearbeiter darf Läufe ansehen, aber nicht erstellen. [Versions- und Exporttests](../../tests/test_settlement_runs.py#L18-L37), [Sperrreihenfolge bei Auslagenfreigabe](../../tests/test_security_concurrency.py), [Rollen und historischer Export](../../tests/test_settlement_runs.py#L139-L177). |
| Guthaben auszahlen willst | [Entscheidung zur Auszahlung](../../docs/adr-443-credit-payout.md), [`create_credit_payout`](../../src/billing/services.py#L555-L612) | Auszahlung ist ein eigener, positiver Eintrag, keine negative Zahlung. Der Dienst sperrt die Teilnehmerzeile, berechnet das verfügbare Guthaben erneut und prüft den Idempotenzschlüssel. Gleicher Schlüssel mit denselben Daten erzeugt keinen zweiten Eintrag. Geänderte Daten werden abgelehnt. [Auszahlungs- und Wiederholungstests](../../tests/test_credit_payout.py#L80-L162). |
| Zahlungen aus dem Audit wiederherstellst | [`PaymentAuditLogAdmin`](../../src/billing/admin.py#L531-L548), [`restore_payment_from_audit_log`](../../src/billing/services.py#L1687-L1724) | Audit-Einträge selbst sind über den Django-Admin nicht bearbeitbar. Fachliche Wiederherstellung ist ein eigener Vorgang für eine noch gelöschte Zahlung, keine Korrektur des Audit-Eintrags. [Wiederherstellung und Verweigerung für Bearbeiter](../../tests/test_payment_audit.py#L500-L540). |

Für eine Abrechnungsänderung sowohl das aktuelle Ergebnis als auch einen historischen Snapshot prüfen. Bei Schreibaktionen auch Rolle und Wiederholung prüfen; keine echten Zahlungs- oder Personendaten in Beispiele übernehmen.

Im Redesign-Draft öffnen Admin und Bearbeiter aktuelle Teilnehmerabrechnungen unter „Teilnehmende → Teilnehmerabrechnungen“. „Finanzen → Abrechnungsläufe & Kostenstellen“ führt zur [Detailseite](../../src/templates/billing/camp_finance_details.html) mit den Summen und gespeicherten Läufen. Die [Übersicht](../../src/billing/dashboard_finance.py) zeigt positive offene Beträge und Guthaben getrennt. Der Saldo auf der Detailseite verrechnet beide Größen wie bisher. Die [Testabdeckung](../../tests/test_camp_detail_finance_table_contract.py) prüft die Einstiege, die [Kennzahlentests](../../tests/test_dashboard_ui.py) prüfen die Beträge.

## Eigene Kostenstellen je Lager

Unter „Finanzen → Abrechnungsläufe & Kostenstellen“ können Admins [Kostenstellen anlegen und ihren Status ändern](../../src/billing/views.py). Eine Deaktivierung lässt den Namen und bestehende Auslagen unverändert. Admins und Bearbeiter wählen beim Freigeben einer Gemeinschaftsausgabe eine Vorgabe oder eine aktive Kostenstelle desselben Lagers. [Freigabe und Auswertung](../../src/billing/services.py) verwenden die stabile Kennung in `Expense.cost_center`. Eigene Kostenstellen werden separat ausgewertet. Sie verändern weder die Lagerpauschale noch die KJFP-Kategorien. Auch bei deaktivierten Kostenstellen behalten die aktuellen und gespeicherten Excel-Auswertungen den Namen.

[Rollengrenzen, Zuordnung und Export](../../tests/test_cost_center_management.py) und [Validierung und Statuswechsel](../../tests/test_custom_cost_centers.py) prüfen diese Regeln.

## Finanzexport eines Lagers

[Finanzdaten exportieren](../../src/billing/finance_export_views.py) öffnet unter „Abrechnungsläufe und Kostenstellen“ den Zeitraumdialog für den aktuellen Stand. Die [gemeinsamen Daten](../../src/billing/finance_export.py) versorgen Excel für Admins und Bearbeiter sowie den [DATEV-Stapel](../../src/billing/datev_export.py) für Admins. Gespeicherte Abrechnungsläufe und KJFP bleiben getrennt. [Kontierung und Grenzen](../../docs/finance-export.md), [Rollen und Perioden](../../tests/test_finance_export_views.py), [Beträge](../../tests/test_finance_export.py) und [EXTF-Felder](../../tests/test_datev_export.py) gemeinsam prüfen.
