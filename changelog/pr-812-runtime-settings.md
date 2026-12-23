# Schlanke Konfiguration und eigener Betreiberbereich

Die [Standardvorlage](../.env.example) enthält neun Pflichtwerte. Aus einer
öffentlichen HTTPS-Adresse lassen sich die sicheren Web-Einstellungen ableiten.
Bestehende explizite Hostlisten bleiben unterstützt. Die
[Betriebsanleitung](../docs/runtime-settings.md) beschreibt Proxy, Portainer,
optionale Integrationen und den Umstieg.

Die Ersteinrichtung fragt nur das erste Konto und den Einrichtungscode ab.
Aktive Superuser finden unter **Einstellungen → Betreiberbereich** den Stand
der Integrationen sowie Updates und Sicherungen. Unter **Erweitert → Speicher
und Kiosk** bestätigen sie Änderungen mit ihrem lokalen Passwort. Vorhandene
Grenzen bleiben bis zur ersten Speicherung oder Übernahme mit
`import_runtime_limits` wirksam. Die Anzeige in MiB erhält einzelne Byte.

- [Konfiguration](../src/config/settings.py), [Betreiberseiten](../src/billing/limit_settings.py)
  und [Versionen](../src/billing/runtime_limits.py) ergänzen die Migration 0107.
- [Starttests](../tests/test_canonical_origin.py), [Berechtigungstests](../tests/test_limit_settings.py)
  und [Browsertests](../tests/e2e/limit_settings.spec.js) prüfen die Änderungen.
- Die [visuelle Abnahme](../docs/design/stitch-review/limits-812/README.md) steht aus.
