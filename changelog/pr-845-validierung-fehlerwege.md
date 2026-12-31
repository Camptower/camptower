# Eingaben im Fehlerfall korrigieren

- Die Formulare für Dienste, Ablehnungen, Registrierungen und Kostenpositionen zeigen die fehlerhafte Eingabe wieder an. Die Lagerverwaltung prüft den Zeitraum vor dem Speichern. Beim Import stimmen Vorlage, Hilfe und Vorschau überein. Nur gültige Zeilen lassen sich übernehmen.
- Die Verwaltung, der Kiosk und das Elternportal kennzeichnen Fehler, Hinweise, Warnungen und Erfolge. Gesperrte Seiten und abgelaufene Links bieten einen passenden Rückweg. Wenn sich am Zentralgerät jemand neu anmeldet, startet ein abgewiesenes Formular aus einem alten Tab keine weitere automatische Abmeldung.
- Geändert wurden Formulare, Views, Import und Export, der Auslagendienst und die Vorlagen mit ihren Stilen und Skripten. Die Cacheversion steigt auf 96. Django- und Playwright-Tests prüfen Speicherung, Berechtigungen, Sitzung, Fokus, Touchziele und Kontrast.
- Die [Belege zu Paket 2](../docs/design/stitch-review/validierung/README.md) zeigen die betroffenen Wege. Vorlesen, echte Bildschirmtastaturen, Hardware-Schlüssel und die Zustellung an reale Geräte bleiben außerhalb der lokalen Prüfung.
