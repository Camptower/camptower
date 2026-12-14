# Datenaufbewahrung, Attachment-Bereinigung und DSGVO-Anonymisierung

## Zusammenfassung

- Entfernt `EmailDelivery.attachment_content` automatisch nach finalen `SENT`- und `FAILED`-Zustellübergängen (inklusive `AccountRecoveryDeliveryError`), während `attachment_filename`, `attachment_sha256` und Anhänge bei vorübergehenden `PENDING`-Retries erhalten bleiben.
- Führt konfigurierbare Aufbewahrungsfristen (`EMAIL_DELIVERY_RETENTION_DAYS`, Standard 90 Tage; `ACCOUNT_RECOVERY_REQUEST_TTL_HOURS`, Standard 24 Stunden) sowie das Service-Modul `src/billing/retention.py` ein.
- Bereinigt abgelaufene `AccountRecoveryDeliveryRequest`-Einträge (24h-TTL) in `cleanup_account_recovery_artifacts`, stündliche `cleanup_email_deliveries()`-Läufe im E-Mail-Worker sowie stündliche `clearsessions`-Läufe im Account-Recovery-Worker bei unveränderter Ausgabe.
- Löscht beim Archivieren eines Teilnehmers (`participant_archive`) atomar alle `PushSubscription`-Einträge des Teilnehmers und seiner Familienmitglieder.
- Ergänzt die Management-Commands `cleanup_sensitive_records` und `anonymize_archived_participants` (jeweils standardmäßig Dry-Run, mit `--apply`, idempotent, ohne PII in Ausgaben/Logs und unter Erhalt sämtlicher Abrechnungs-, Zahlungs-, Auslagen- und Auditdaten).

## Geaenderte Dateien

- `src/config/settings.py`
- `src/billing/retention.py`
- `src/billing/email_delivery.py`
- `src/billing/recovery_tokens.py`
- `src/billing/views.py`
- `src/billing/management/commands/run_email_worker.py`
- `src/billing/management/commands/run_account_recovery_worker.py`
- `src/billing/management/commands/cleanup_sensitive_records.py`
- `src/billing/management/commands/anonymize_archived_participants.py`
- `tests/test_data_retention_gdpr.py`
- `changelog/pr-729-data-retention-gdpr-anonymization.md`

## Tests

- `.venv/bin/python -m ruff check tests/test_data_retention_gdpr.py`: bestanden.
- `.venv/bin/python -m ruff format --check tests/test_data_retention_gdpr.py`: bestanden.
- `.venv/bin/python -m pytest -n 4 tests/test_data_retention_gdpr.py`: 15 bestanden (Deckung für Attachment-Löschung bei `SENT`/`FAILED`/`AccountRecoveryDeliveryError` vs. Erhalt bei `PENDING`, `cleanup_email_deliveries` Dry-Run/Apply/Idempotenz/Retention-Validierung, `AccountRecoveryDeliveryRequest`-24h-TTL, Worker-Bereinigung mit exakter Ausgabe, `participant_archive`-Push-Löschung sowie `cleanup_sensitive_records` und `anonymize_archived_participants` CLIs).
