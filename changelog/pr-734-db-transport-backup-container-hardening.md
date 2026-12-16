# PR #734: Datenbank-Transport-, Backup- und Container-Härtung

## Zusammenfassung

- **Datenbank-Transportverschlüsselung (`DJANGO_DB_SSL_REQUIRE` & `pg_dump`)**: `src/config/settings.py` ergänzt das Boolean-Flag `DJANGO_DB_SSL_REQUIRE` (via `_env_bool`), um für PostgreSQL-Verbindungen mindestens `sslmode=require` durchzusetzen. Explizite Modi `verify-ca` und `verify-full` behalten ihre Zertifikatsprüfung. In `deployment_agent.py` prüft `parse_database_url()` libpq-TLS-Parameter (`sslmode`, `sslrootcert`, `sslcert`, `sslkey`, `sslcrl`) strikt gegen ungültige Werte und Steuerzeichen, und `database_dump_bytes()` übergibt sie sicher über `PGSSL*`-Umgebungsvariablen statt über Kommandozeilenargumente.
- **Optionale AES-256-GCM-Backup-Verschlüsselung & Offline-Entschlüsselung**: Bei gesetztem `BACKUP_ENCRYPTION_KEY` (mindestens 32 Zeichen ohne führende/nachgestellte Leer- oder Steuerzeichen) verschlüsselt `deployment_agent.py` Vorab-Dumps (`create_backup`) und Abrechnungsarchive (`create_backup_archive`) gestreamt per Chunked-AES-256-GCM (HKDF-SHA256 mit Dateisalt, Header `\x00CTBKP\x01\x00`, Endungen `.sql.gz.enc` bzw. `.tar.gz.enc`, Dateimodus `0600`); bleibt der Schlüssel ungesetzt oder leer, bleibt das bisherige Klartext-Format (`.sql.gz` / `.tar.gz`) abwärtskompatibel erhalten. Mit `deployment_agent.py decrypt-backup --input ... --output ... [--force]` steht zudem ein atomarer CLI-Befehl zur Offline-Entschlüsselung mit `0600`-Rechten und Überschreibschutz bereit.
- **Container-, Mount- und Dateirechte-Härtung**: Der Updater-Container (`Dockerfile.updater`, `requirements-updater.txt` mit `cryptography>=51.0.1,<52`) läuft nun unprivilegiert als `updater` (`10001:10001`). Worker-Container (`daily-settlement-backup`, `push-worker`, `email-worker`, `account-recovery-worker`) starten ihre Management-Kommandos direkt über Compose mit `entrypoint: []`. Damit umgehen sie den migrierenden App-Entrypoint auch bei Rollbacks auf frühere Images, und `daily-settlement-backup` erhält keinen Mount auf `/app/src/media` mehr. `src/config/persistence_migration.py` härtet Eigentümer (`10001:10001`) und `0700`-Rechte auch für `media`, `backups` und `updater-state`; `scripts/postgres-backup.sh` setzt `umask 077`, `0700` für `$BACKUP_DIR` und `0600` für erzeugte Dumps.
- **Least-Privilege-DB-Rollen & Secret-Isolation**: `docker-compose.yml`, `deploy/docker-compose.example.yml`, `.env.example`, `deploy/.env.example` und `deploy/postgres-roles.example.sql` führen rollengetrennte Datenbank-URLs (`APP_DATABASE_URL`, `WORKER_DATABASE_URL`, `BACKUP_DATABASE_URL` mit Fallback auf `DATABASE_URL`) sowie `DJANGO_DB_SSL_REQUIRE` ein und beschränken `BACKUP_ENCRYPTION_KEY` strikt auf den Service `updater`.

- **Rollenwechsel bei Bestandsdatenbanken**: Die Deployment-Anleitung beschreibt, wie vorhandene CampTower-Tabellen und Sequenzen vor dem Wechsel der App-Verbindung an `camptower_app` übertragen werden. Damit kann der App-Container beim Start weiterhin Django-Migrationen ausführen.

## Geaenderte Dateien

- `src/config/settings.py`
- `src/config/persistence_migration.py`
- `deployment_agent.py`
- `requirements-updater.txt`
- `Dockerfile`
- `Dockerfile.updater`
- `docker-compose.yml`
- `deploy/docker-compose.example.yml`
- `deploy/postgres-roles.example.sql` (neu)
- `deploy/README.md`
- `.env.example`
- `deploy/.env.example`
- `scripts/postgres-backup.sh`
- `changelog/pr-734-db-transport-backup-container-hardening.md`
- `tests/test_db_transport_backup_hardening.py` (neu)
- `tests/test_compose_configuration.py`

## Tests

- **TDD Red → Green:** `tests/test_db_transport_backup_hardening.py` gegen unveränderten Ausgangszustand **35 failed, 2 passed (Red)** → nach minimaler Implementierung **37 passed (Green)**.
- **Statische & Container-Checks:** `.venv/bin/python -m ruff check .`, `.venv/bin/python -m ruff format --check .` (426 Dateien), `.venv/bin/python -m mypy src` (160 Dateien), `.venv/bin/python src/manage.py check`, `.venv/bin/python src/manage.py makemigrations --check --dry-run`, `bash -n scripts/postgres-backup.sh` und `docker compose config --quiet` bestanden.
- **Gesamte Python-Testsuite:** **2487 passed, 19 skipped, 0 failed** (über alle 90/90 Testdateien inkl. `tests/test_db_transport_backup_hardening.py` [37], `tests/test_compose_configuration.py` [25], `tests/test_persistence_migration.py` [7], `tests/test_daily_settlement_backups.py` [5] und `tests/test_deployment_agent.py` [386]).
