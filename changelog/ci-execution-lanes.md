# Testläufe in GitHub Actions

- Pull Requests behalten den vollständigen Chromium-Lauf. Firefox und WebKit prüfen gezielt browserübergreifende Risiken.
- Auf `main` läuft die vollständige Browser-Suite unverändert in allen drei Browsern.
- Python-Tests laufen mit zwei Workern. Schemaverändernde Migrationstests laufen separat und seriell.
