# v0.2 PR-Reihenfolge und Abhängigkeiten

## Gemeinsamer Design-PR #679

#660 und #663 sind in `main` gemergt. #679 bündelt die vier Arbeitspakete für #673. Die folgenden Pläne und Abnahmekriterien gelten im gemeinsamen PR.

1. [Designsystem und gemeinsame Komponenten](673-foundations.md)
2. [Verwaltung](673-admin.md), übernommen aus #680
3. [Kiosk und Tablet](673-kiosk.md), übernommen aus #681
4. [Rechtliches und Barrierefreiheit](673-legal-accessibility.md), übernommen aus #682

Vor dem Abschluss der Issues #350, #348, #524 und #523 müssen die jeweiligen Abnahmekriterien nachgewiesen sein. #683 führt die Planung für Einwilligungen und Dokumentenupload (#188) separat fort. Die Übergabe vom 4. Dezember dokumentiert den damaligen Stand.

## Bestehende technische Übergaben

- **#660 Playwright**: Übergabe `/tmp/lsf-pr660-remediation.md`. Der Workflow-Pin stimmt nicht mit dem Lockfile 1.65.1 überein; offizielle Registry-Digests und vorgesehener Fix sind dokumentiert. Ein Browser-Run vom 2026-12-03 (`20261203T102241Z-ec90082e004b`) schlug fehl: 4 Browserprüfungen bestanden, 2 WebKit-Prüfungen in `legal_pages.spec.js` (Zeilen 52 und 132) fehlgeschlagen. Im nächsten Chat zuerst vorhandene Logs diagnostizieren, dann nötige Korrektur/Smoke verifizieren und Branch auf aktuelles Main rebasen. Image-Guard, 30 Workflow-Tests und `npm ci` waren erfolgreich. Nicht als gemergt oder abgeschlossen darstellen.
- **#663 Gunicorn**: Übergabe `/tmp/lsf-pr663-remediation.md`. Der Parser-Guard wurde kompatibel zu 27.0.1 umgesetzt. Bisherige Evidenz: 34 fokussierte Parser-/Logging-Tests, Ruff und `git diff --check` bestanden. Patch/Branch-Änderungen sind noch nicht gemergt; volle Suite/Docker- und Merge-Prüfungen nicht als erledigt behandeln.

## Gemeinsame Schranken

- Neue Implementierung startet erst nach Merge beider bestehenden Remediation-PRs. PR #666 ist bereits gemergt (aktuelles Main laut Übergabe `35b7fb5`). Die dokumentierten fokussierten Tests sind Vorarbeit und kein Ersatz für die Prüfungen im finalen Branch/CI. Vorhandene uncommitted Änderungen an #660/#663 erhalten und nicht überschreiben.
- Design-PRs verwenden bestehende Django-Templates, CSS und Vanilla JS, ohne neues Framework oder ungeprüfte Abhängigkeiten; Authentifizierung, Feature Controls, Abrechnung und PWA-Verhalten bleiben erhalten.
- Consent ist eine neue Domänenfunktion: aktuelle Participant-Daten enthalten optionales Geburtsdatum und Status, aber kein bestehendes Consent-Modell. PR #188 benötigt daher Migrationen, Forms/Views/Services und Tests; keine externe Signatur- oder Speicherintegration voraussetzen.

## Verifikation und Veröffentlichung

Nur Planungshüllen: Draft, keine Implementierung und kein erfülltes Issue behaupten. Dokumentationscommit als tatsächlicher GitHub-Diff, keine Anwendungscodeänderung. Jede Hülle separat vom aktuellen main anlegen; vor Umsetzung nach Merge ihres Vorgängers auf main aktualisieren. Erst der fertig implementierte und geprüfte PR erhält passende Closes-Verweise.

Je Implementierungs-PR fokussierte Regressionen, Ruff/Format, Django, Migrationsabgleich, mypy und erforderliche Python-/Browserabnahme; die bisherige Ausnahme für fokussierte lokale Tests galt nur der vorherigen Fehlerkorrektur. Lange lokale Läufe einmal mit scripts/test-background.py starten, nicht pollen; beim nächsten Nutzeraufruf Ergebnis einmal lesen. Keine CI-Warteschleifen, kein lokales Docker, kein automatischer Merge. Umsetzung und unabhängiges Review delegieren; pro PR Budget 3 Agentenläufe, maximal 2 gleichzeitig, Luna Medium, keine Kontextforks und ein Review. Bei belegtem Mehrbedarf explizit freigeben lassen.

Designabnahme: 390×844, Tablet 768×1024 und 1024×768, Desktop 1280/1440 px, Hell/Dunkel, Tastatur, 200%-Zoom, klare Fehler-/Leer-/Ladezustände. Keine horizontal scrollende Gesamtseite; Tabellen mobil als beschriftete Zeilenkarten mit denselben Aktionen. Touch-Ziele mindestens 44 px. Fonts nur geprüft und lokal; keine neue Framework-Abhängigkeit. Geänderte PWA-Assets inklusive Cache-Version und Regressionen. Tatsächliche Screenshots je Arbeitspaket, keine bloßen Stitch-Vorschauen.
