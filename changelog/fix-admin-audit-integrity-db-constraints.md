# Admin-Audit-Integrität und Datenbank-Constraints

## Zusammenfassung

- **Admin-Integrität (`ChargeAdmin`, `BookingAuditLogAdmin`)**: Harte Löschungen (`has_delete_permission -> False`) in `ChargeAdmin` und Hinzufügen/Löschen (`has_add_permission -> False`, `has_delete_permission -> False`) in `BookingAuditLogAdmin` deaktiviert; Buchungsfelder (`participant`, `family_member`, `kind`, `description`, `quantity`, `unit_price`, `foerdersatz`, `occurred_on`) soft-gelöschter `Charge`-Einträge über `get_readonly_fields` gesperrt; Admin-Massenaktionen (`soft_delete_selected_charges`, `restore_selected_charges`, `restore_charges_from_audit_log`) mit `is_admin`-Berechtigungsprüfung abgesichert und breites `except Exception` durch spezifisches `except ValidationError` ersetzt.
- **Append-only-ORM-Schutz**: `BookingAuditLog`, `PaymentAuditLog` und `CreditPayout` blockieren nun zusätzlich `QuerySet.update()` und `QuerySet.delete()` mit `ValidationError` (bei erhaltenem `SET_NULL`-Verhalten beim Löschen eines `Participant`); `BookingAuditLog` und `PaymentAuditLog` lehnen zudem Instanz-Updates über `save()` sowie `delete()` ab.
- **Datenbank-`CheckConstraint`s (Migration `0087_finance_check_constraints`)**: `Charge` erzwingt nun auf Datenbankebene `quantity > 0` (`charge_quantity_positive`), `unit_price >= 0` (`charge_unit_price_non_negative`) und `0 <= foerdersatz <= 1` (`charge_foerdersatz_bounds`); `Payment` erzwingt `amount >= 0` (`payment_amount_non_negative`, `0.00` bleibt zulässig). `Expense` bleibt bewusst ohne Nicht-Negativ-Constraint, damit Erstattungen mit negativem Betrag weiterhin möglich sind.
- **Datenbank-Verbindungsprüfung**: `CONN_HEALTH_CHECKS` in `src/config/settings.py` über `dj_database_url.config(..., conn_health_checks=True)` aktiviert.

## Geaenderte Dateien

- `src/billing/admin.py`
- `src/billing/models.py`
- `src/billing/migrations/0087_finance_check_constraints.py` (neu)
- `src/config/settings.py`
- `tests/test_admin_audit_db_integrity.py` (neu)
- `tests/test_credit_payout.py`
- `changelog/fix-admin-audit-integrity-db-constraints.md` (neu)

## Tests

- `.venv/bin/python -m ruff check tests/` bestanden
- `.venv/bin/python -m ruff format --check tests/` bestanden (`97 files already formatted`)
- `.venv/bin/python -m pytest tests/test_admin_audit_db_integrity.py tests/test_credit_payout.py`: **104 passed, 1 skipped** (`tests/test_admin_audit_db_integrity.py`: 22/22 bestanden nach vorherigem RED-Lauf mit 17 failed, 5 passed; `tests/test_credit_payout.py`: 82 bestanden, 1 PostgreSQL-only-Test auf SQLite übersprungen)

## Offene Punkte

- Vollständige Verifikation (gesamte Python-Suite, Migrationstests und Playwright-Smoke-Test) durch `@pr3-verifier` ausstehend.
