# PR #730: PQC 256-bit Crypto Hygiene, WebPush Minimization & Personal Kiosk PIN Hardening

## Zusammenfassung

- **SMTP-Passwort-Verschlüsselung (`email_credentials.py`)**: Upgrade auf AES-256-GCM (`v2:`) mit HKDF-SHA256, Unterstützung für `SECRET_KEY_FALLBACKS` und Abwärtskompatibilität zu Legacy-v1-Fernet-Tokens sowie ein idempotentes Management-Command `reencrypt_email_credentials` (`--dry-run` / `apply`, sichere Fehlerbehandlung ohne Secret-Leaks).
- **Import-Vorschau-Tokens (`importers.py`)**: Verschlüsselung auf `v2:` AES-256-GCM mit AAD-Bindung (`camp_id`, `user_id`), TTL- und Clock-Skew-Prüfung über `time.time()`, `SECRET_KEY_FALLBACKS` und Legacy-v1-MultiFernet-Fallback.
- **Kiosk-Anwesenheits-Fingerprint (`views.py`)**: Explizite Verwendung von `algorithm="sha256"` bei `salted_hmac` (alle `salted_hmac`-Aufrufe in `src/` nutzen damit durchgängig SHA-256).
- **WebPush-Minimierung (`notifications.py`)**: Ausgehende WebPush-Payloads für operative/sensible Kategorien (`expenses_admin`, `enrollments_admin`, `expense_status`, `booking_links`, `shifts`, `open_shifts_admin`, `meal_deadlines`, `meal_orders_admin`) senden generische Kategorietexte (keine Klarnamen oder Euro-Beträge im Wire-Payload), während der DB-Snapshot in `PushMessage.body` sowie `account_security`-Recovery-Links und `announcement`-Nachrichten erhalten bleiben.
- **Persönliche Kiosk-PIN-Richtlinie (Entscheidung A3)**: Anhebung der Kiosk-PINs auf 6 bis 10 Ziffern auf allen 6 PIN-Formularen (`ParticipantPinForm`, `KioskPinChangeForm`, `KioskFamilyMemberPinForm`, `KioskSelfEnrollmentForm`, `KioskFamilyMemberForm` für `COMPANION`, `RecoveryPinForm`) sowie `kiosk_home.html`. Die Prüfung auf triviale PINs gilt für die 3 Self-Service-Formulare (`KioskPinChangeForm`, `KioskSelfEnrollmentForm`, `RecoveryPinForm`), während `ParticipantPinForm` (Admin-Provisionierung) bewusst keine Trivialprüfung erzwingt; Legacy-4-Digit-Kompatibilität bleibt beim Login (`KioskLoginForm`) und beim Aktualisieren als `current_pin` erhalten.

## Geaenderte Dateien

- `src/billing/email_credentials.py`
- `src/billing/management/commands/reencrypt_email_credentials.py` (neu)
- `src/billing/importers.py`
- `src/billing/views.py`
- `src/billing/notifications.py`
- `src/billing/forms.py`
- `src/billing/account_recovery.py`
- `src/templates/billing/kiosk_home.html`
- `changelog/pr-730-pqc-256bit-crypto-hygiene.md`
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

- Statische Prüfungen: `ruff check .`, `ruff format --check .` (427 Dateien), `mypy src` (161 Dateien), `manage.py check`, `manage.py makemigrations --check --dry-run`, `node --check tests/e2e/*.spec.js` bestanden.
- Gesamte Python-Testsuite: 2470 passed, 19 skipped, 0 failed (über alle 90 Testdateien inkl. `tests/test_pqc_crypto_hygiene.py`).
- Betroffene Playwright-E2E-Specs (`--workers=1 --project=chromium`): 76 passed, 0 failed (`admin_meal_overview.spec.js`, `camp_feature_controls.spec.js`, `kiosk_profile_subsidy.spec.js`, `legal_pages.spec.js`, `fliegerlager.spec.js`).
