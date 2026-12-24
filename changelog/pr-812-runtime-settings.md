# Schlanke Konfiguration und eigener Betreiberbereich

Die [Standardvorlage](../.env.example) enthält neun Pflichtwerte. Aus einer
öffentlichen HTTPS-Adresse lassen sich die sicheren Web-Einstellungen ableiten.
Bestehende explizite Hostlisten bleiben unterstützt. Die
[Betriebsanleitung](../docs/runtime-settings.md) beschreibt Proxy, Portainer,
optionale Integrationen und den Umstieg.

Die Ersteinrichtung fragt nur das erste Konto und den Einrichtungscode ab.
Aktive Superuser ändern unter **Einstellungen → Betreiberbereich** Passkeys,
Web Push, die Aufbewahrungsfristen und die Prüfintervalle für Push und
Sicherungen. Jede Änderung erfordert das aktuelle lokale Passwort. Bei
kürzeren Fristen zeigt eine Vorschau die betroffenen Datensätze an. Erst
nach Bestätigung gelten die Fristen für die nächsten Bereinigungsläufe.
SMTP und Wartung bleiben über ihre vorhandenen Seiten erreichbar. Unter **Erweitert → Speicher
und Kiosk** bestätigen sie Änderungen mit ihrem lokalen Passwort. Vorhandene
Grenzen bleiben bis zur ersten Speicherung oder Übernahme mit
`import_runtime_limits` wirksam. Die Anzeige in MiB erhält einzelne Byte.

- [Konfiguration](../src/config/settings.py), [Betreiberseiten](../src/billing/limit_settings.py)
  und [Versionen](../src/billing/runtime_limits.py) ergänzen Migration 0107.
- [Formulare](../src/billing/operator_views.py) und
  [Laufzeitwerte](../src/billing/operator_policy.py) verwenden ab Migration
  0108 je Bereich die letzte gespeicherte Version. Externe Schlüssel und
  Vertrauensgrenzen bleiben im Deployment. Bei abweichenden Bindungen
  sperrt die Anwendung die betroffene Aktivierung.
- [Integrationstests](../tests/test_operator_policy.py), [Worker-Tests](../tests/test_operator_push_worker.py),
  [Starttests](../tests/test_canonical_origin.py), [Berechtigungstests](../tests/test_limit_settings.py)
  und [Browsertests](../tests/e2e/limit_settings.spec.js) prüfen die Änderungen.
- Die [Ansichten](../docs/design/stitch-review/limits-812/README.md) sind visuell freigegeben.
- [Migration 0109](../src/billing/migrations/0109_merge_cost_centers_settings.py)
  verbindet beide Migrationspfade. Vorhandene Kostenstellen und gespeicherte
  Einstellungen bleiben erhalten.
- [Migration 0111](../src/billing/migrations/0111_merge_login_email_and_settings.py)
  verbindet diesen Stand mit der Änderung der Anmelde-E-Mail. Bei der
  Bestätigung mit einem Passkey gilt auch beim Einlösen die aktuelle
  Betreiberentscheidung. Der optionale SSO-Kontolink bleibt extern und
  wird nur an die Web-App übergeben.
- [Migration 0112](../src/billing/migrations/0112_merge_tariffs_and_settings.py)
  verbindet die Betreiberkonfiguration mit den Tarifgruppen. Bestehende
  Gruppenfaktoren, Zuordnungen und Einstellungen bleiben erhalten.

Unter **Updates und Sicherungen → Erweitert** lassen sich 14 Betriebswerte
innerhalb fester Grenzen ändern. Der Updater übernimmt sie beim kontrollierten
Neustart. Der externe Freigabekanal bleibt die Obergrenze. Die vorherige
Auswahl lässt sich wiederherstellen. Die [Betriebsanleitung](../docs/runtime-settings.md)
beschreibt den separaten Sicherungspfad. Web Push lässt sich auf einen
freigegebenen Dienst beschränken. Aufklappbare Hinweise erklären die
Standardwerte und Folgen jeder Einstellung.

Bei ausstehenden Änderungen können aktive Superuser direkt unter
**Updates und Sicherungen → Erweitert** den Updater neu starten.
Dazu müssen sie ihr Passwort erneut eingeben und die kurze Unterbrechung
bestätigen. Die App läuft weiter. Laufende Updates, Rücknahmen,
Sicherungen und offene Wiederherstellungen sperren die Aktion.
Nach der Annahme lässt sich prüfen, ob die gespeicherten Werte aktiv sind.
Ältere Updater erfordern weiterhin einen manuellen Neustart.
