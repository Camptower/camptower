# Zeilenbezug in Verwaltungstabellen (A3)

- In breiten Verwaltungstabellen bleibt beim seitlichen Scrollen sichtbar, zu welcher Person, Position, Mahlzeit oder welchem Dienst Werte und Aktionen gehören. Bei Diensten unterscheiden Datum und Uhrzeit gleichnamige Einträge, bei Artikeln die Buchungsart. Dieser Zusatzkontext bleibt bei tatsächlichem horizontalem Überlauf sichtbar, unabhängig von der Bildschirmbreite; ohne JavaScript bleibt er ebenfalls erhalten. Nutzerkonten und Versandempfänger zeigen Aktionen auf schmalen Bildschirmen direkt in der jeweiligen Karte. Preislisten und die bestehende Anwesenheitsmatrix bleiben unverändert.
- Betroffen: Verwaltungstemplates, `admin-redesign.css`, `camp-list.css`, `table_tools.js` und PWA-Cacheversion. Keine Geschäftslogik, Berechtigungs- oder Datenmodelländerung.
- Fokussierte Prüfungen: `tests/e2e/admin_table_tools.spec.js`, Offline-Cachewechsel, 17 Django-Tests. Chromium, Firefox und WebKit lokal grün. Vollständige CI und Review ausstehend; echte Geräte/Screenreader nicht geprüft.
- [A3-Bildbelege](../docs/design/ui-audit/a3/README.md).
