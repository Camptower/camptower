# PR #731: Admin-Audit-Integrität und Datenbank-Constraints

## Zusammenfassung

- **Admin-Integrität (`ChargeAdmin`, `BookingAuditLogAdmin`)**: Harte Löschungen (`has_delete_permission -> False`) in `ChargeAdmin` und Hinzufügen/Löschen (`has_add_permission -> False`, `has_delete_permission -> False`) in `BookingAuditLogAdmin` deaktiviert; Buchungsfelder (`participant`, `family_member`, `kind`, `description`, `quantity`, `unit_price`, `foerdersatz`, `occurred_on`) soft-gelöschter `Charge`-Einträge über `get_readonly_fields` gesperrt; Admin-Massenaktionen (`soft_delete_selected_charges`, `restore_selected_charges`, `restore_charges_from_audit_log`) mit `is_admin`-Berechtigungsprüfung abgesichert und breites `except Exception` durch spezifisches `except ValidationError` ersetzt.
- **Append-only-ORM-Schutz**: `BookingAuditLog`, `PaymentAuditLog` und `CreditPayout` blockieren nun zusätzlich `QuerySet.update()` und `QuerySet.delete()` mit `ValidationError` (bei erhaltenem `SET_NULL`-Verhalten beim Löschen eines `Participant`); `BookingAuditLog` und `PaymentAuditLog` lehnen zudem Instanz-Updates über `save()` sowie `delete()` ab.
- **Datenbank-`CheckConstraint`s (Migration `0087_finance_check_constraints`)**: `Charge` erzwingt nun auf Datenbankebene `quantity > 0` (`charge_quantity_positive`), `unit_price >= 0` (`charge_unit_price_non_negative`) und `0 <= foerdersatz <= 1` (`charge_foerdersatz_bounds`); `Payment` erzwingt `amount >= 0` (`payment_amount_non_negative`, `0.00` bleibt zulässig). `Expense` bleibt bewusst ohne Nicht-Negativ-Constraint, damit Erstattungen mit negativem Betrag weiterhin möglich sind.
- **Datenbank-Verbindungsprüfung**: `CONN_HEALTH_CHECKS` in `src/config/settings.py` über `dj_database_url.config(..., conn_health_checks=True)` aktiviert.
- **Audit-Log-Admin**: Audit-Details sind weiterhin einsehbar, aber nicht mehr als Änderungsformular speicherbar. Die Wiederherstellungsaktionen für Buchungen und Zahlungen bleiben für Administratoren verfügbar.
- **Bestandsdaten und Buchungszuordnung**: Migration `0087` meldet vor der Constraint-Installation ungültige Bestandsdaten pro Feld, einschließlich soft-gelöschter Buchungen und Zahlungen. Nach fachlicher Korrektur lässt sie sich erneut ausführen. Bei soft-gelöschten Buchungen ist auch die Kiosk-Zuordnung `kiosk_booked_by` im Admin schreibgeschützt.

## Geaenderte Dateien

- `src/billing/admin.py`
- `src/billing/models.py`
- `src/billing/migrations/0087_finance_check_constraints.py` (neu)
- `src/config/settings.py`
- `changelog/pr-731-admin-audit-integrity-db-constraints.md`
- `tests/test_admin_audit_db_integrity.py` (neu)
- `tests/test_migrations.py`
- `tests/test_credit_payout.py`

## Tests

- **TDD Red → Green:** `tests/test_admin_audit_db_integrity.py` gegen unveränderten Ausgangszustand **17 failed, 5 passed** → nach minimaler Implementierung **22 passed**.
- **Statische Prüfungen:** `.venv/bin/python -m ruff check .`, `.venv/bin/python -m ruff format --check .` (426 Dateien), `.venv/bin/python -m mypy src` (161 Dateien), `.venv/bin/python src/manage.py check`, `.venv/bin/python src/manage.py makemigrations --check --dry-run` bestanden.
- **Gesamte Python-Testsuite:** 2472 passed, 19 skipped, 0 failed (über alle 90 Testdateien inkl. `tests/test_admin_audit_db_integrity.py`, `tests/test_credit_payout.py`, `tests/test_migrations.py`).
- **Playwright-Smoke-Test (`tests/e2e/admin_redesign.spec.js --workers=1 --project=chromium`):** 5 passed, 0 failed.
