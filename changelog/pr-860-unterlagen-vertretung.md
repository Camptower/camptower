# Unterlagen und Vertretung in Leitung, Kiosk und Elternportal

## Zusammenfassung

- Die Leitung findet ein Kind über den Namen oder die Liste des Lagers. Die Prüfung der Vertretung und der Versand bleiben getrennte Schritte. Der Widerruf eines Zugangs und der Widerruf einer ganzen Zuordnung zeigen die jeweilige Folge vor der Bestätigung.
- Bei korrigierbaren Fehlern führen Hinweise zum betroffenen Feld. Bei Konflikten lässt sich der aktuelle Stand sicher aufrufen. Prüfmeldungen bleiben an der Folgekarte sichtbar.
- Pflicht, Fassung und Bearbeitungsstand sind unterscheidbar. Die Aktivierung führt direkt zu den Nutzerfunktionen. Eingabegruppen, Einmalcode, Unterschrift, wartender Dialog und Lesespalte sind auch auf schmalen Bildschirmen bedienbar.

## Geänderte Dateien

- `src/billing/consent_{admin,answers,guardian_portal,guardians,views}.py` sowie die Cachebasis in `pwa_views.py`.
- Vorlagen in `src/templates/billing/`, Meldungsblock in `base.html` und `includes/contextual_dialog.html`. Zugehörige Styles und Skripte in `src/static/billing/`.
- Betroffene Regressionen unter `tests/` und `tests/e2e/`, Testübersicht, beide Domänenkarten und [Vergleich mit dem UI-Audit](../docs/design/stitch-review/unterlagen-vertretung/README.md).

## Tests

Die [27 Prüfszenarien](../docs/design/stitch-review/unterlagen-vertretung/pruefung.md) umfassen je 332 gezielte Repository-Fälle unter SQLite und PostgreSQL, vier lokale Grenzproben pro Datenbank sowie acht zusätzliche Parallelproben unter PostgreSQL. 130 Kombinationen aus Browser und Fall bestanden. Ruff, Format, mypy, Django, Migrationsprüfung und JavaScript-Syntax wurden lokal geprüft.

## Offene Punkte

Die vollständige Suite läuft in der GitHub-Pipeline. Native Eingabehilfen, Bildschirmleser und Stift auf physischen Geräten bleiben gesondert zu prüfen. Bei parallel geänderter Cachebasis vor der Übernahme die wirksamen Versionsnummern erneut abgleichen.
