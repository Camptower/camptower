# DATEV-Kontierung je Lager

## Zusammenfassung

Aktive Superuser können im Finanzexport ein Lagerprofil anlegen, die externe Kontierung übernehmen oder zur Umgebung zurückkehren. Jede Änderung erfordert eine gültige Vorschau und das lokale Passwort. Das Lager behält den Verlauf. Bisherige Installationen verwenden bis zur ersten Aktivierung weiterhin `DATEV_EXPORT_CONFIG`.

## Geänderte Dateien

- `src/billing/datev_*.py`, `finance_export_views.py`, `models.py`, `urls.py` und Migration `0120_datev_profile_revision`
- Vorlagen für Finanzexport, Profil und Vorschau unter `src/templates/`
- `docs/finance-export.md`, `context/domains/finance-accounting.md` und `tests/TEST_MAP.md`
- DATEV-, Migrations- und Workflowtests unter `tests/`, Browserablauf `tests/e2e/datev_profile.spec.js` und PostgreSQL-Auswahl in `.github/workflows/ci.yml`

## Tests

Gezielte Prüfungen für Validierung, Rechte, gleichzeitige Erstaktivierungen, Quellwechsel und unveränderte Exportdaten. Migration vorwärts und rückwärts mit vorhandener Abrechnung sowie verweigerter Rückbau bei befülltem Verlauf. Profil und Finanzexport in Chromium, Firefox und WebKit mit synthetischen Daten geprüft.

## Offene Punkte

Die fachliche Kontierung und der Probeimport im Zielmandat bleiben bei der Buchhaltung. Bei mehr als 89 Regeln erfolgt die Pflege über die externe Konfiguration mit erneuter geprüfter Übernahme. Ein Rückbau auf 0119 ist nur vor der ersten Revision möglich.
