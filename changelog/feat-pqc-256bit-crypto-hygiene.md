# feat/pqc-256bit-crypto-hygiene: PQC 256-bit Crypto Hygiene, WebPush Minimization & Personal Kiosk PIN Hardening

## Zusammenfassung

- **SMTP-Passwort-Verschlüsselung (`email_credentials.py`)**: Upgrade auf AES-256-GCM (`v2:`) mit HKDF-SHA256, Unterstützung für `SECRET_KEY_FALLBACKS` und Abwärtskompatibilität zu Legacy-v1-Fernet-Tokens sowie ein idempotentes Management-Command `reencrypt_email_credentials` (`--dry-run` vs. `apply`, sichere Fehlerbehandlung ohne Secret-Leaks).
- **Import-Vorschau-Tokens (`importers.py`)**: Verschlüsselung auf `v2:` AES-256-GCM mit AAD-Bindung (`camp_id`, `user_id`), TTL- und Uhren-Skew-Prüfung über `time.time()`, `SECRET_KEY_FALLBACKS` und Legacy-v1-MultiFernet-Fallback.
- **Kiosk-Anwesenheits-Fingerprint (`views.py`)**: Explizite Verwendung von `algorithm="sha256"` bei `salted_hmac`.
- **WebPush-Minimierung (`notifications.py`)**: Ausgehende WebPush-Payloads für sensible Kategorien (`expenses_admin`, `enrollments_admin`, `expense_status`, `booking_links`, `shifts`) minimiert (keine Klarnamen oder Euro-Beträge im Wire-Payload), während der DB-Snapshot in `PushMessage.body` und Account-Security-Recovery-Links erhalten bleiben.
- **Persönliche Kiosk-PIN-Richtlinie (Entscheidung A3)**: Anhebung der Kiosk-PINs auf 6 bis 10 Ziffern auf allen 6 PIN-Formularen (`ParticipantPinForm`, `KioskPinChangeForm`, `KioskFamilyMemberPinForm`, `KioskSelfEnrollmentForm`, `KioskFamilyMemberForm` für `COMPANION`, `RecoveryPinForm`). Die strenge Prüfung auf triviale PINs gilt für die 3 Self-Service-Formulare (`KioskPinChangeForm`, `KioskSelfEnrollmentForm`, `RecoveryPinForm`), während `ParticipantPinForm` (Admin-Provisionierung) bewusst keine Trivialprüfung erzwingt; Legacy-4-Digit-Kompatibilität bleibt beim Login (`KioskLoginForm`) und beim Aktualisieren als `current_pin` erhalten.

## Geaenderte Dateien

- `src/billing/email_credentials.py`
- `src/billing/management/commands/reencrypt_email_credentials.py` (neu)
- `src/billing/importers.py`
- `src/billing/views.py`
- `src/billing/notifications.py`
- `src/billing/forms.py`
- `src/billing/account_recovery.py`
- `src/templates/billing/kiosk_home.html`
- `changelog/feat-pqc-256bit-crypto-hygiene.md` (neu)
- `tests/test_pqc_crypto_hygiene.py` (neu)
- `tests/test_account_recovery_workers.py`
- `tests/test_camp_feature_controls.py`
- `tests/test_notifications.py`
- `tests/test_push_recovery_lifecycle.py`
- `tests/test_view_permissions.py`
- `tests/test_kiosk.py`
- `tests/test_account_recovery.py`
- `tests/e2e/admin_meal_overview.spec.js`
- `tests/e2e/camp_feature_controls.spec.js`
- `tests/e2e/kiosk_profile_subsidy.spec.js`
- `tests/e2e/legal_pages.spec.js`
- `tests/e2e/fliegerlager.spec.js`

## Tests

- `tests/test_pqc_crypto_hygiene.py`: 20/20 bestanden.
- Python-Tests für Kiosk, Account-Recovery und Benachrichtigungen erfolgreich aktualisiert und verifiziert.
- Statische Prüfungen: `ruff check`, `ruff format --check`, `.venv/bin/python src/manage.py check`.
- JavaScript-Syntaxprüfungen: `node --check tests/e2e/*.spec.js`.
