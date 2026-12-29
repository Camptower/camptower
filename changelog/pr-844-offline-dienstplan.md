# Persönliche PWA bei einer Netzpause weiterverwenden

## Änderung

Im isolierten Test lädt die installierte App nach Anmeldung automatisch Angebote. Volljährige Hauptpersonen können für sich Getränke, Mahlzeiten und Dienste ausdrücklich anfragen. Pro Absicht liegt ein eigener verschlüsselter Auftrag auf dem Gerät. Der dauerhafte Hinweis unterscheidet lokale Eingabe, offene Anfragen, Zugangskontrolle, laufenden Abgleich und Ergebnis. Erst ein geprüfter Serverbeleg bestätigt die Buchung. Die Notfallkarte behält den sichtbaren Schreibstopp.

## Betroffene Dateien

- `src/billing/offline_shifts.py`, `offline_catalog.py`, `offline_versions.py`, `models.py`, `signals.py` und Migrationen 0117 und 0118 für Zulassung, Angebotsstände, Journal, Abbruch und Wiederholungen.
- `views.py`, Routen und Template-Helfer für die bestehenden Buchungswege und den Widerruf beim Abmelden.
- `pwa_views.py`, Service Worker, Kiosk-Templates, Offline-Karte, `app-v8.css` und `offline-shifts.js` mit eigenem Stylesheet für den privaten Start und Abgleich.
- `config/settings.py` legt den Dateityp der lokalen WOFF2-Schriften auch auf Systemen ohne MIME-Tabelle fest. Die Prüfung vor dem Speichern im Offline-Cache bleibt aktiv.
- [Ablauf und Grenzen](../docs/architecture/offline-betrieb.md), [Bildbelege](../docs/design/stitch-review/offline-844/README.md), Tests und CI für SQLite, PostgreSQL, Chromium, Firefox und WebKit.

## Prüfung und offene Punkte

Die Tests umfassen die echte Manifest-Installation in Chromium, Netzverlust und Serverausfälle bei bestehendem WLAN, Neustart, Access, Identitätswechsel, Widerruf, Ablauf, parallele Übertragung, Preisänderungen, Catering-Sperren und verlorene Antworten. Zwei getrennte Wasseranfragen zu je 1,50 € ergeben auch nach Wiederholung genau 3 € Kosten. Zahlungen, Zentralkiosk und privilegierte Änderungen bleiben online.

In der Standardkonfiguration bleibt die Erweiterung gesperrt. Mandantentrennung, zentrale Freigabe, unabhängige Sicherung und Wiederanlauf, Löschfristen, iPhone-Probe und betriebliche Abnahme stehen aus. Das Papierverfahren bleibt unabhängig.
