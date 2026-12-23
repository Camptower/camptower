# Tabellenexporte gegen Steuerzeichen absichern

## Zusammenfassung

- Ein gemeinsamer Tabellenzellen-Sanitizer entfernt OOXML-illegale Steuerzeichen, bevor Formelpräfixe neutralisiert werden.
- Lager-, Anwesenheits-, Abrechnungslauf- und KJFP-Arbeitsmappen verwenden dieselbe Sicherheitsgrenze.
- Ausstehende Selbstregistrierungen bleiben im Lagerexport enthalten, können dessen XLSX-Erzeugung aber nicht mehr blockieren.

## Geänderte Dateien

- `src/billing/spreadsheet_security.py` bündelt die Sanitizer-Regeln.
- `src/billing/exporters.py`, `src/billing/attendance_export.py` und `src/billing/kjfp_export.py` verwenden den gemeinsamen Helfer.
- `tests/test_spreadsheet_security.py` beschreibt die Kontrollzeichen-, Formel- und Kompatibilitätsregression.
- `context/domains/camps-participants.md` dokumentiert die Exportgrenze.

## Tests

- Der Regressionstest prüft alle OOXML-illegalen C0-Steuerzeichen und die erneute Formelprüfung nach ihrer Entfernung.
- Der Lagerexporttest prüft eine ausstehende Registrierung sowie den Erhalt erlaubter Steuerzeichen und Nicht-Textwerte.

## Offene Punkte

- Keine.
