# Browserprüfungen

Die [Test-Landkarte](../TEST_MAP.md) ordnet die Spezifikationen nach Fachgebiet und beschreibt die Auswahl für Pull Requests und Main. Die [lokale Einrichtung](../../README.md#tests) enthält die Installationsbefehle.

## Server und Daten

[globalSetup.js](globalSetup.js) migriert einmal pro Playwright-Aufruf eine leere SQLite-Datenbank in einem privaten temporären Verzeichnis. Sie enthält zu diesem Zeitpunkt weder Camp noch Konto noch Sitzung. [sqlite_snapshot.py](sqlite_snapshot.py) überprüft die Vorlage und kopiert sie mit der SQLite-Backup-API. Die Kopie wird erst nach dem Schließen beider Verbindungen unter einem neuen Dateinamen verfügbar. Existierende Ziele und fremde Pfade sind unzulässig.

[fixtures.js](fixtures.js) startet über [start-e2e.sh](../../scripts/start-e2e.sh) je Worker einen Django-Prozess auf einem eigenen Port. Die Basis ist `PLAYWRIGHT_PORT` oder 3101, dazu kommt der Worker-Index. Django-Shell und Server verwenden dieselbe Datei `e2e_<Basisport>_<Worker-Index>.sqlite3` im Verzeichnis des Laufs. [camp_list_and_create.spec.js](camp_list_and_create.spec.js) behält für jede Ersteinrichtung einen eigenen Port, eine eigene Kopie und ein eigenes Setup-Token. Jeder Server führt erneut `migrate --noinput` aus und legt erst dann das minimale Testlager mit eigenem PIN-Hash an. Ein optionaler Demo-Seed folgt danach.

[server_settings.py](server_settings.py) lädt die Anwendungseinstellungen und legt `MEDIA_ROOT` sowie `BACKUP_DIR` neben der jeweiligen SQLite-Kopie an. Die Verzeichnisse sind pro Datenbank getrennt. Auch gleichnamige Uploads verschiedener Browser oder gleichzeitig laufender Python-Tests können damit getrennt gespeichert und entfernt werden. Die Playwright-Umgebung wird beim Abschluss des Laufs zurückgesetzt.

Nur in diesen temporären Playwright-Datenbanken verwenden die synthetischen Passwörter und PINs PBKDF2-SHA256 mit 1.000 Iterationen. Das spart CPU-Zeit bei wiederholten Anmeldungen. Salt, Vergleich und Fehlversuche bleiben aktiv. Die regulären Django-Einstellungen und der direkte Serverstart behalten die normale Rechenlast.

Die Fixtures verwenden ausschließlich lokale Testserver. Bei einem belegten Port mit einem freien Basisport neu starten. Beim regulären Abschluss sowie bei fehlgeschlagener Vorlagenmigration entfernt Playwright das Verzeichnis. Nach hartem Prozessabbruch kann ein verwaistes Verzeichnis verbleiben. Der nächste Aufruf erstellt eine neue Vorlage. Der [direkte Start ohne Playwright](../../scripts/README.md) behält sein bisheriges Aufräumverhalten.

In `fliegerlager.spec.js` ist die erfolgreiche Einrichtung des gemeinsamen Testkontos nur dem jeweiligen Worker bekannt. Die Anmeldung findet für jede neue Sitzung im echten Formular statt. Die Weiterleitung von `/setup/` führt bereits dorthin. Ein notwendiger Aufruf von `/login/` nach Abmeldung oder Fehlversuch bleibt separat. Für Darstellungs- und Download-Tests wartet `waitForPageFonts` auf die erwartete Adresse, das geladene Dokument und die tatsächlich benötigten Schriften. Diese Hilfe setzt aktiviertes JavaScript voraus.

## Ausführung

```bash
npm run test:e2e
npm run test:e2e -- --project=firefox --grep @cross-browser
npm run test:e2e -- tests/e2e/admin_mobile.spec.js --project=chromium --workers=1
```

[playwright.config.js](../../playwright.config.js) definiert Chromium, Firefox und WebKit, lokal zwei Worker ohne Retry, in CI einen Worker mit einem möglichen Retry je Browserjob. [GitHub Actions](../../.github/workflows/ci.yml) stellt die Browser im versionierten Playwright-Image bereit. `scripts/check_playwright_image.py` gleicht die Version mit `package-lock.json` ab.

Bei neuen Fällen gemeinsame Einrichtung aus `fixtures.js` verwenden. App-Anmeldung, Django-Administration, Ersteinrichtung, Gastzugang und Kiosk benötigen unterschiedliche Berechtigungen. Vorhandene Prüfungen für Tastaturbedienung, mobile Ansichten, Layout, fehlgeschlagene Anfragen und Konsolenfehler beibehalten.
