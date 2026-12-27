# Frühstücksvorbestellungen im Kiosk

## Zusammenfassung

- Erreichbare Ansicht für gespeicherte Frühstücksbuchungen mit Lagertag, Person, Variante, Buchungsstatus und ursprünglichem Betrag. Rücknahmen nutzen die bestehende Bestätigung und die serverseitigen Berechtigungs- und Transaktionsprüfungen.
- Rücknahmen bereits gebuchter Frühstücke sind bei aktivierter Vorlager-Frühstücksfreigabe möglich. Die Regeln für Abendessen, vergangene Tage und Lagerende bleiben bestehen.
- Unerreichbare alte Frühstückskalender und Tagesdialoge samt Abhängigkeiten entfernt; Mehrfachauswahl, Personenauswahl und Abbruchwarnung bleiben erhalten. Cache-Version aktualisiert.
- Gestaltung auf Basis der bestehenden Stitch-Referenz `node_4476347352726241374` (Essenskalender/Tagesdetail; Projekt `10047472687122415544`).

## Betroffene Dateien

- Kiosk-View und Templates einschließlich Rücknahme- und Vorbestellungsablauf.
- Regressionstests für Vorlager, laufendes Lager, Haushalts- und Partnerberechtigungen, finanzielle Integrität, Mehrfachauswahl und Fokus.

## Tests und offene Punkte

- Betroffene Kiosk-, Partner-, Vorlager- und PWA-Tests: 341 bestanden. Anschließende fokussierte Prüfung des endgültigen Stands: 62 bestanden. Ruff, Django-Prüfung, mypy und JavaScript-Syntax grün.
- Migrationstests: 32 bestanden. Die reguläre Vollsuite vor der letzten Abbruchwarnungs-Ergänzung: 3.807 bestanden, 65 übersprungen; ein Infrastrukturfehler (fehlendes Docker mit Compose).
- Browser-Regressionsfälle für Vorlager und laufendes Lager vorhanden. Lokale Browserausführung und Desktop-/Mobil-Bildnachweis stehen aus: Playwright-Browser und tatsächliches Chromium-Binary fehlen; auch der isolierte Cloud-Browser kann die lokale Testinstanz nicht erreichen. Diese Prüfungen müssen vor Review/Merge nachgeholt werden.
