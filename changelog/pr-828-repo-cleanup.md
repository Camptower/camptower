# Gemeinsame Abrechnungslogik und effizientere Testvorbereitung

## Änderungen

- Einzel- und Sammelabrechnung in `src/billing/services.py` berechnen Summen und Saldo gemeinsam. Profile und Familienmitglieder verwenden dieselben Alters- und Feldprüfungen in `models.py`.
- Mail, Belege und Importvorschau lesen Ersatzschlüssel über `secret_settings.py`. Datenformate und Zuständigkeiten bleiben getrennt.
- Der ungenutzte Altershelfer in `consent_views.py`, ein früheres Kalender-Template und das ungenutzte Konfetti-Skript entfallen.
- Testvorbereitung für Rollen, Sperrkonflikte und Browser vereinheitlicht. Ungenutzte Playwright-Optionen entfernt. Die Coverage-Regeln erfassen wieder Passwort- und Berechtigungscode sowie Funktionen mit variablen Tupeltypen.
- Lokale Migrationstests können in einem eigenen Prozess neben den regulären SQLite-Tests laufen. Bei ausreichender Kapazität laufen auch die Browser gleichzeitig. Playwright kopiert ein leeres migriertes Schema pro Server und trennt Medien sowie Backups. Die CI führt vier weitere Sperrtests auf PostgreSQL aus.
- Die Firefox-Prüfung der Systemfarbvorgabe läuft jetzt mit. Anmeldeformulare und Ersteinrichtungen bleiben je Sitzung getrennt. Vier historische Schemafälle stellen den aktuellen Stand vor der Datenbereinigung wieder her.
- [Test-Landkarte](../tests/TEST_MAP.md), Architektur-, Entwicklungs- und Betriebsdokumentation aktualisiert.

## Prüfung und offene Punkte

Der [Bereinigungsbericht](../docs/architecture/repo-cleanup-report.md) dokumentiert Regressionstests, PostgreSQL, Browser, Laufzeit- und Abdeckungsvergleich. Keine Datenmigration. Bei noch offenem historischem Migrationsschritt 0013 und abweichenden Stornospalten vor dem Update den [PostgreSQL-Sonderfall](../docs/architecture/repo-cleanup-report.md#sonderfall-alte-stornospalten-auf-postgresql) prüfen. Mandantentrennung und der Nachweis unter gleichzeitiger Last bleiben gesonderte Aufgaben.
