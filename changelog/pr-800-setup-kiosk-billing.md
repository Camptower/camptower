# Einrichtung, Kiosk und Abrechnung

## Änderungen

- Das erste Administratorkonto lässt sich lokal oder mit einem gesonderten Einrichtungscode anlegen. Die Betriebsanleitung beschreibt beide Wege.
- Registrierung, Freigaben und Abrechnung verarbeiten zusammengehörige Änderungen in einer festen Reihenfolge.
- Die Anwendung prüft Einladungen im Elternportal früher. Der Kiosk verwendet gemeinsame Regeln für die PIN-Prüfung und das Abmeldeformular.
- Für Kioskbelege und offene Anträge stehen konfigurierbare Grenzen zur Verfügung. Die Profilbereinigung berücksichtigt zusätzliche Felder.

## Geänderte Dateien

Die Änderungen betreffen `src/billing/`, die Kioskvorlagen in `src/templates/billing/`, `src/config/settings.py`, die Compose-Beispiele, die Betriebsanleitung, die Fachkarten unter `context/domains/` und die zugehörigen Django- und Playwright-Tests.

## Prüfung und offene Punkte

Gezielte Tests mit synthetischen Daten, PostgreSQL und Chromium ergänzen die statischen Prüfungen. Die vollständige Testsuite läuft in CI. Vor dem Rollout die Betriebswerte abstimmen und für die Migration 0105 das Medienverzeichnis einbinden.
