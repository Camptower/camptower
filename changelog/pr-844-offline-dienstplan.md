# Privaten Dienstplan auf eine kurze Netzpause vorbereiten

## Änderung

Die Notfallkarte hält den Hinweis auf gesperrte Eingaben auch beim Scrollen sichtbar. Der private Offline-Dienstplan unterscheidet gespeicherte Zeiten, lokale Vormerkung, offene Anfrage, Zugangskontrolle und laufenden Abgleich.

Im isolierten Test können Erwachsene im privaten Kiosk heutige Dienstzeiten speichern und einen eigenen Dienst ausdrücklich zur späteren Anfrage freigeben. Die App hält den Wunsch verschlüsselt offen und zeigt die Übernahme erst nach dem Abgleich mit CampTower an. Eine neue Vergabe ist höchstens zehn Minuten ab Vorbereitung möglich.

## Betroffene Dateien

- `src/billing/offline_shifts.py`, `models.py`, Migration 0117, Routen und Template-Helfer für aktuelle Rechte, Journal, Status und Abbruch.
- `pwa_views.py`, Service Worker, Kiosk-Templates, Offline-Karte, `app-v8.css` und `offline-shifts.js` mit eigenem Stylesheet für den privaten Start und den Abgleich.
- `config/settings.py` legt den Dateityp der lokalen WOFF2-Schriften auch auf Systemen ohne MIME-Tabelle fest. Die Prüfung vor dem Speichern im Offline-Cache bleibt aktiv.
- Tests und CI für SQLite, PostgreSQL, Chromium, Firefox und WebKit. [Ablauf und Grenzen](../docs/architecture/offline-betrieb.md) mit [Bildbelegen](../docs/design/stitch-review/offline-844/README.md).

## Prüfung und offene Punkte

Die Tests simulieren Netzverlust, Browserneustart, Anmeldeseiten, entzogenen Zugriff, Ablauf, Konflikte, konkurrierende Vergabe und verlorene Antworten. Die Standardkonfiguration bleibt ausgeschaltet. Echte Mandantentrennung, zentrale Freigabe, iPhone-Probe und der betriebliche Wiederanlauf stehen aus. Das Papierverfahren bleibt unabhängig. Zahlungs- und Kostenbuchungen bleiben online.
