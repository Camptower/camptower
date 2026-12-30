# Konto und Sitzung

- Der Essenskalender trennt eigene und verknüpfte Buchungen. Vor dem Schnellstorno sind Zielperson, Zahlungskonto, Artikel, Menge und Betrag gemeinsam sichtbar. Bei abrechnungswirksamen Familienänderungen lassen sich bisherige und neue Werte prüfen, auch ohne JavaScript.
- Im zentralen Kiosk bleiben Frist und Warnung im offenen Dialog erreichbar. Echte Eingaben setzen die Uhr zurück. Kontonamen, Salden und Einzelpositionen bleiben auf schmalen Geräten lesbar. Einzel- und Laufabrechnung verwenden das deutsche Euroformat.
- Geändert wurden Views, PDF-Ausgabe, Familien- und Kioskvorlagen mit ihren Stilen, die PWA-Cacheversion auf 97, die betroffenen Django- und Browserprüfungen sowie Testkarte und Fachkontext.
- Die [lokale Prüfung](../docs/design/stitch-review/konto-sitzung/pruefung.md) umfasst SQLite, PostgreSQL, Chromium, Firefox und WebKit. [Bildpaare](../docs/design/stitch-review/konto-sitzung/bilder.md) zeigen die sieben Befunde. Die vollständige Pipeline, echte Geräte, Vorlesen und physischer Druck bleiben offen.
