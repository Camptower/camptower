# Browserprüfungen

Die [Test-Landkarte](../TEST_MAP.md) ordnet die Spezifikationen nach Fachgebiet und beschreibt die Auswahl für Pull Requests und Main. Die [lokale Einrichtung](../../README.md#tests) enthält die Installationsbefehle.

## Server und Daten

[fixtures.js](fixtures.js) startet über [start-e2e.sh](../../scripts/start-e2e.sh) je Worker einen Django-Prozess auf einem eigenen Port. Die Basis ist `PLAYWRIGHT_PORT` oder 3101, dazu kommt der Worker-Index. Die SQLite-Datei `e2e_<Basisport>_<Worker-Index>.sqlite3` liegt im temporären Verzeichnis des Systems. Django-Shell und Browser verwenden dieselbe Worker-Datenbank. [camp_list_and_create.spec.js](camp_list_and_create.spec.js) verwendet für die Ersteinrichtung je Test einen freien Port und eine eigene Datenbank.

Nur unbenutzte Testports und entbehrliche Testdaten verwenden. Das Startskript räumt belegte Ports und die angegebene SQLite-Datei vor der Einrichtung auf. Die Fixtures geben die lokale Basis-URL vor. Ein externer Dienst ist für diese Tests nicht vorgesehen.

## Ausführung

```bash
npm run test:e2e
npm run test:e2e -- --project=firefox --grep @cross-browser
npm run test:e2e -- tests/e2e/admin_mobile.spec.js --project=chromium --workers=1
```

[playwright.config.js](../../playwright.config.js) definiert Chromium, Firefox und WebKit, lokal zwei Worker ohne Retry, in CI einen Worker mit einem möglichen Retry je Browserjob. [GitHub Actions](../../.github/workflows/ci.yml) stellt die Browser im versionierten Playwright-Image bereit. `scripts/check_playwright_image.py` gleicht die Version mit `package-lock.json` ab.

Bei neuen Fällen gemeinsame Einrichtung aus `fixtures.js` verwenden. App-Anmeldung, Django-Administration, Ersteinrichtung, Gastzugang und Kiosk benötigen unterschiedliche Berechtigungen. Vorhandene Prüfungen für Tastaturbedienung, mobile Ansichten, Layout, fehlgeschlagene Anfragen und Konsolenfehler beibehalten.
