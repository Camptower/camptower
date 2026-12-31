# Dialoge schließen und im Kiosk den nächsten Schritt finden

## Zusammenfassung

- Der Kiosk merkt sich einen frühen Tipp auf „Selbst registrieren“, bis der Dialog bereitsteht. Die Beschriftung bleibt beim Drücken lesbar. Bei ungleichen PINs öffnet sich der fehlerhafte Schritt erneut. Die übrigen Angaben bleiben erhalten, die PIN-Felder leer. Die Lagerleitung muss die Anmeldung weiterhin freigeben.
- Die Schaltfläche zum Schließen bleibt auch beim Scrollen erreichbar. Das gilt unter anderem für die Installationshilfe, Dienstvorlagen, Kostenstellen und die Geräteverwaltung. Kleine Auswahlkästchen haben weiterhin große Trefferflächen. Bei erzwungenen Systemfarben nutzen Fokusringe und Markierungen in den betroffenen Dialogen die Textfarbe des Systems.
- Der Abendkalender lässt Platz für die Navigation. Beim Personenwechsel und bei der Rückkehr aus „Mehr“ folgt der Fokus dem nächsten Schritt. Die Partnerhistorie zeigt bekannte Zustände auf Deutsch. Im Dienstplan ergänzen Symbole die Zeit- und Personenangaben.

## Geänderte Dateien

- In `src/billing/` die persönliche PIN-Regel in `forms.py`, die Protokollanzeige in `models.py` und die Cachebasis in `pwa_views.py`.
- Betroffene Kiosk-, Verwaltungs- und Installationsvorlagen in `src/templates/`, zugehörige Styles und Skripte in `src/static/billing/`.
- Regressionstests in `tests/` und `tests/e2e/`, [Testkarte](../tests/TEST_MAP.md) und [Bildvergleich zum UI-Audit](../docs/design/stitch-review/dialoge-kiosk/README.md).

## Tests

Die [Prüfnachweise](../docs/design/stitch-review/dialoge-kiosk/pruefung.md) dokumentieren den Vergleich mit Main, die gezielten lokalen Tests und offene Geräteprüfungen. Die vollständige Suite läuft getrennt in GitHub CI.

## Offene Punkte

Keine Datenmigration. Die Cachebasis steigt von 99 auf 100. Vor der Übernahme den Stand mit Main abgleichen.
