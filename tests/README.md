# `tests`

Automatisierte Python-, Playwright- und Node-Tests. Die [Test-Landkarte](TEST_MAP.md) enthält den vollständigen Dateibestand, ordnet Testmodule nach Fachbereich und erklärt die PR-/Main-Auswahl.

## Lokal ausführen

```bash
.venv/bin/python src/manage.py check
.venv/bin/python -m pytest tests/test_settlements.py
.venv/bin/python -m pytest
npm run test:e2e
node --test tests/requestFailureFilter.test.js
```

Qualitätschecks laufen mit `.venv/bin/python -m ruff check .`, `.venv/bin/python -m ruff format --check .` und `.venv/bin/python -m mypy src`. CI lässt die regulären Python-Tests parallel laufen und `tests/test_migrations.py` seriell. Der PostgreSQL-Job prüft das Verhalten bei konkurrierenden Zugriffen. Details zur Testauswahl stehen in der [Landkarte](TEST_MAP.md).

Der Sammellauf `npm run test:local` speichert Logs unter `.test-local-logs/<timestamp>/`. Standardmäßig nutzt er vier Python-Prozesse und führt Migrationstests danach seriell aus. `PYTEST_WORKERS=2` reduziert die Workerzahl. `PYTEST_WORKERS=0 npm run test:local` erzwingt den seriellen Fallback. Der direkte pytest-Aufruf bleibt seriell.

## Lokale Beispieldatenbank

Nur für eine lokale Instanz kann eine gemeinsame SQLite-Datenbank erzeugt werden. Der Seed ist idempotent und nicht für Produktion bestimmt.

```bash
export DATABASE_URL=sqlite:////path/to/camptower/src/db.sqlite3
.venv/bin/python src/manage.py migrate --noinput
.venv/bin/python src/manage.py seed_local_test_db
```

Die [lokalen Testkonten](../docs/README.md#lokale-testkonten) gehören zur Demo. Der direkte Seed verwendet technische Namen aus [seed_local_test_db.py](../src/billing/management/commands/seed_local_test_db.py). pytest, CI und parallele Playwright-Worker behalten isolierte Datenbanken. Nur bei einer seriellen lokalen Prüfung darf bewusst dieselbe lokale Beispieldatenbank verwendet werden.

## Lange Läufe im Hintergrund

```bash
python scripts/test-background.py start
python scripts/test-background.py status "$RUN_ID"
python scripts/test-background.py start -- .venv/bin/python -m pytest tests/test_camp_feature_controls.py
```

Für die Statusabfrage `RUN_ID` auf die von `start` ausgegebene Kennung setzen. `start` kehrt sofort zurück. Die Dateien `status.json` und `stdout.log` unter `.test-local-logs/background/<RUN-ID>/` enthalten Startidentität, Kommando, Arbeitsverzeichnis, Git-Stand, lokale Änderungen und Ergebnis. Argumente nach `--` werden ohne Shell-Auswertung übergeben.

`status` liefert eine Momentaufnahme. Die Rückgabecodes sind 0 für `PASSED`, der positive Test-Exitcode für `FAILED`, 3 für `RUNNING`, 4 für `INTERRUPTED` und 2 für `UNKNOWN`. Der Runner prüft Prozessidentitäten über Linux `/proc`. Die Shell darf beendet werden. Nach einem Rechner- oder Containerneustart den Status erneut prüfen. Ein fehlender oder ungültiger Status ist kein Erfolgsnachweis.
