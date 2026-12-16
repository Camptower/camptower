## Zusammenfassung

Der vorhandene KJFP-Export ist für Admins auch über Lageraufgaben → Finanzen erreichbar. Der bestehende Link auf der Lagerübersicht bleibt erhalten. Unter Berichte und Einstellungen führt ein zusätzlicher Admin-Link zur bestehenden globalen Verwaltung für Rechtstexte.

Die Desktop-Seitenleiste bleibt beim Scrollen sichtbar. Bei geringer Bildschirmhöhe scrollt ihr Inhalt separat; auf schmalen Bildschirmen bleibt das Menü im normalen Seitenfluss. Die PWA übernimmt das aktualisierte Stylesheet.

## Geänderte Dateien

- `src/templates/includes/camp_task_nav.html`
- `src/static/billing/admin-redesign.css` und `src/billing/pwa_views.py`
- `tests/test_admin_redesign.py`, `tests/test_pwa.py` und `tests/e2e/admin_redesign.spec.js`

## Tests

- Django: Menüposition und Sichtbarkeit für Admins, Superuser und Bearbeitende.
- Bestehende Tests des KJFP-Exports und der Rechtsseiten.

- Playwright: Desktop-Scrollposition, erreichbarer unterer Link und normaler mobiler Seitenfluss.

## Offene Punkte

- Keine Änderungen an Routen oder Berechtigungen.
