## Zusammenfassung

Der vorhandene KJFP-Export ist für Admins auch über Lageraufgaben → Finanzen erreichbar. Der bestehende Link auf der Lagerübersicht bleibt erhalten.

## Geänderte Dateien

- `src/templates/includes/camp_task_nav.html`
- `tests/test_admin_redesign.py`

## Tests

- Django: Menüposition und Sichtbarkeit für Admins, Superuser und Bearbeitende.
- Bestehende Tests des KJFP-Exports.

## Offene Punkte

- Keine Änderungen an Routen oder Berechtigungen.
