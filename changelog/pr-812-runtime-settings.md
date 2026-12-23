# Speicher und Kiosk in Ersteinrichtung und Verwaltung

Die Ersteinrichtung übernimmt jetzt die Grenzen für Einwilligungsanhänge,
Belege und offene Kiosk-Anträge. Superuser ändern sie unter **Einstellungen →
Speicher und Kiosk** mit ihrem aktuellen Passwort. Änderungen gelten ab der
nächsten Prüfung und bleiben als Versionen nachvollziehbar.

- **Umstieg.** Bestehende Werte bleiben bis zur ersten Speicherung wirksam.
  Der Befehl `import_runtime_limits` übernimmt sie einmalig. Die
  [Betriebsanleitung](../docs/runtime-settings.md) erläutert die Reihenfolge.
- **Dateien.** Das Modell in `billing/models.py`, Migration 0107 und
  `runtime_limits.py` versorgen die Prüfungen in `consent_uploads.py` und
  `services.py`. Assistent, Einstellungsmenü und Formulare verwenden
  `limit_settings.py`, gemeinsame Templates und `limits.css`.
- **Tests.** `test_runtime_limits.py`, `test_limit_settings.py` und
  `e2e/limit_settings.spec.js` prüfen Übernahme, parallele Änderungen,
  Berechtigungen, Eingaben, Passwortbestätigung und Navigation.
- **Offen.** Die visuelle Abnahme der [Ansichten](../docs/design/stitch-review/limits-812/README.md)
  steht aus. Anmeldedienste, Vertrauensanker, Schlüssel, Aufbewahrung und
  Worker-Konfiguration bleiben unverändert.
