# PR #725: Upload Storage Hardening und Beleg-Verschlüsselung at Rest

## Zusammenfassung

- Hochgeladene Auslagen-Belege werden immer aktiv per AES-256-GCM (abgeleitet via HKDF-SHA256 aus `DJANGO_SECRET_KEY`, mit Rotations-Support über `DJANGO_SECRET_KEY_FALLBACKS`) unter zufälligen Dateinamen (`receipts/<hex>.<ext>`) und restriktiven Rechten (`0600`/`0700`) gespeichert; bestehende unverschlüsselte Altbelege bleiben lesbar und lassen sich mit `python manage.py encrypt_receipts` atomar nachverschlüsseln.
- Der Debug-`/media/`-Endpunkt wurde entfernt, sodass Belege ausschließlich über autorisierte Views (`expense_receipt_download`) und den KJFP-Export ausgeliefert werden; Entschlüsselungsfehler werden ohne Dateinamen-Leaks behandelt.
- Beim Löschen oder Ersetzen von Auslagen, Teilnehmenden und Lagern werden nicht mehr referenzierte Belegdateien erst nach erfolgreichem DB-Commit (`transaction.on_commit`) entfernt; ältere Altlasten lassen sich mit dem standardmäßig im Probelauf startenden Management-Command `cleanup_orphan_receipts` prüfen und bereinigen.
- Das versteckte Import-Vorschau-Feld (`participant_import`) wird nun verschlüsselt, authentifiziert, zeitlich auf eine Stunde begrenzt und fest an Lager und Benutzer gebunden.

## Geaenderte Dateien

- `src/billing/receipt_storage.py` (neu)
- `src/billing/models.py`
- `src/billing/migrations/0086_encrypt_and_randomize_expense_receipts.py` (neu)
- `src/billing/signals.py`
- `src/billing/views.py`
- `src/billing/kjfp_export.py`
- `src/billing/importers.py`
- `src/billing/management/commands/cleanup_orphan_receipts.py` (neu)
- `src/billing/management/commands/encrypt_receipts.py` (neu)
- `src/config/settings.py`
- `src/config/urls.py`
- `src/config/README.md`
- `docker-compose.yml`
- `deploy/docker-compose.example.yml`
- `.env.example`, `deploy/.env.example`, `deploy/README.md`
- `changelog/pr-725-upload-storage-hardening.md`
- `tests/test_upload_storage_hardening.py` (neu)
- `tests/test_kiosk.py`, `tests/test_view_permissions.py`, `tests/test_admin_security.py`, `tests/test_compose_configuration.py`, `tests/test_kjfp_export.py`

## Tests

- **490/490 lokale Python-Tests** bestanden (`test_upload_storage_hardening.py`: 13; 9 betroffene Backend-Suites: 292; `test_kjfp_export.py` + `test_kiosk.py`: 183; `test_permissions.py`: 2)
- `manage.py check` (inkl. `DJANGO_DEBUG=0` mit `DJANGO_SECRET_KEY_FALLBACKS`), `makemigrations --check --dry-run`, `ruff check .`, `ruff format --check .` (424 Dateien) und `mypy src` (160 Quelldateien): alle ohne Fehler bestanden
- `node --test tests/requestFailureFilter.test.js`: 8/8 bestanden
- Playwright E2E (`--workers=1`): `fliegerlager.spec.js -g "expense (image|PDF) receipts"` 6/6 bestanden; `kjfp_export.spec.js` 3/3 bestanden (jeweils Chromium, Firefox, WebKit)

## Offene Punkte

- Vollständige CI-Matrix auf GitHub läuft für den gestackten PR #725.
