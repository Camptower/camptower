# Zahlungen und Kostenpositionen nur einmal speichern

Wenn eine Antwort ausbleibt, lässt sich dasselbe Formular erneut senden. Die Bestätigung nennt die Nummer des bereits gespeicherten Eintrags. Für eine weitere Buchung mit identischen Angaben genügt ein neues Formular.

- Die Erfassungsansichten und der Finanzdienst speichern die Formularkennung zusammen mit der Zahlung oder Kostenposition. Migration 0115 ergänzt dafür zwei eindeutige Felder. Bestehende Buchungen bleiben unverändert.
- Die Formularvorlage, das gemeinsame Dialogskript und die Verwaltungsstile zeigen den Speicherstatus und bieten Schaltflächen zum Prüfen und erneuten Öffnen an. Die neue Cacheversion liefert die geänderten Dateien aus.
- Tests prüfen unter anderem parallele Anfragen auf PostgreSQL, Berechtigungen, Abrechnung, Audit, verlorene Antworten und die Bedienung ohne JavaScript.
- Die Kennung gilt eine Stunde. Bei einem abgelaufenen Formular zuerst die Einträge prüfen. Bereits vorhandene Doppelbuchungen bleiben erhalten.
