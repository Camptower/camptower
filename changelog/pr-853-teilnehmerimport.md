# Teilnehmerimport per CSV und XLSX (#707)

- Ohne Status erscheinen neue Personen als „Angemeldet“. Vorhandene behalten ihren Status. Die Vorschau zeigt Zeiträume, Zeilennummern, gleiche Namen und Archivkonflikte. Die Bestätigung zählt Personen, auch wenn mehrere Zeilen dieselbe Person betreffen.
- CSV erkennt Komma und Semikolon. Doppelte Feldzuordnungen und Werte ohne Überschrift lassen sich vor der Übernahme korrigieren.
- Geändert wurden `src/billing/importers.py`, `src/billing/views.py`, `src/templates/billing/import_preview.html`, `docs/README.md` und `context/domains/camps-participants.md`.
- `tests/test_importers.py` und `tests/e2e/validation_paths.spec.js` prüfen Vorschau, Speicherergebnis und Teilnehmerliste. Die lokalen Prüfungen beschränken sich auf den Import. Die vollständige CI steht aus.
- Der Abgleich bleibt auf den exakten Vor- und Nachnamen im Lager beschränkt. Früher gespeicherte leere Statuswerte werden nicht rückwirkend geändert.
