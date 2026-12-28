# Notbetrieb bei Verbindungsabbruch

- Verwaltung und Kiosk zeigen bei erkanntem Netzausfall die Notfallkarte. Bei unklarer Antwort führt sie zur neuen Abfrage ohne automatischen Buchungsversuch.
- Geändert wurden PWA-Ansichten, Zahlungsdialog beim erneuten Öffnen, Funktionsschalter, Service Worker, Basisvorlagen, Offline-Karte und die Kennzeichnung geplanter Kiosk-Sperren. Die Druckvorlage liegt unter `docs/notbetrieb.pdf`.
- Tests in `tests/e2e/admin_redesign.spec.js`, `tests/e2e/camp_setting_switches.spec.js`, `tests/test_pwa.py`, `tests/e2e/pwa.spec.js` und `tests/e2e/fliegerlager.spec.js` prüfen Cacheversionen, Ausfall, Widerruf und Buchungsabgleich.
- Offen bleiben Pilotkontakt, Betriebsprobe, Wiederherstellung, Freischaltung und vereinsbezogene Finanzabnahme gemäß #693.
