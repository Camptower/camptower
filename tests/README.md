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

Der Sammellauf `npm run test:local` schreibt für jede Stufe Log und Dauer nach `.test-local-logs/<timestamp>/`. Die regulären Python-Tests laufen standardmäßig mit vier xdist-Workern. Ab zwei Workern, mit den Standard-Einstellungen `config.settings`, ohne `.env` und ohne gesetzte `DATABASE_URL` startet gleichzeitig ein weiterer Prozess für `tests/test_migrations.py`. Er verwendet eine eigene SQLite-Datenbank im Arbeitsspeicher und einen eigenen pytest-Cache. Die Migrationsfälle laufen darin weiterhin nacheinander.

Wenn Node mit `os.availableParallelism()` mindestens zwei CPUs mehr als die Anzahl der regulären Worker meldet, starten in diesem Modus auch die beiden lokalen Playwright-Worker gleichzeitig mit den Python-Prozessen. Bei weniger CPUs oder unbekannter Kapazität beginnt Playwright danach. Der Runner wertet jeden Schritt aus, auch bei mehreren Fehlern. Jeder Fehler macht den Gesamtlauf rot. Für die Laufzeit zählt die verstrichene Zeit, da sich die Schritte überschneiden können.

Auf einem Rechner mit vier Kernen ermöglicht `PYTEST_WORKERS=2 npm run test:local` die gleichzeitige Ausführung. Mit `PYTEST_WORKERS=0 npm run test:local` laufen alle Python-Tests seriell. Bei weniger als zwei Workern, einer `.env`, einer gesetzten Datenbank-URL oder anderen Django-Einstellungen folgen die Migrationsfälle nach den regulären Tests und Playwright nach beiden. Der direkte pytest-Aufruf bleibt seriell. Für den vollständigen Nachweis gehören auch PostgreSQL, die beiden Positionsbericht-Benchmarks, der direkte Node-Test und die Qualitätsprüfungen im [Bereinigungsbericht](../docs/architecture/repo-cleanup-report.md#wiederholung) dazu.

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
