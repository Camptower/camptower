# CampTower

[![Tests](https://github.com/Camptower/camptower/actions/workflows/ci.yml/badge.svg)](https://github.com/Camptower/camptower/actions/workflows/ci.yml)
[![Pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)](#tests)
[![Playwright](https://img.shields.io/badge/E2E-Playwright-2EAD33?logo=playwright&logoColor=white)](#tests)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Django 6.1](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)](https://www.djangoproject.com/)
[![Docker](https://github.com/Camptower/camptower/actions/workflows/docker.yml/badge.svg)](https://github.com/Camptower/camptower/actions/workflows/docker.yml)
[![Security Scan](https://github.com/Camptower/camptower/actions/workflows/security.yml/badge.svg)](https://github.com/Camptower/camptower/actions/workflows/security.yml)
[![PR Title Check](https://github.com/Camptower/camptower/actions/workflows/pr-title.yml/badge.svg)](https://github.com/Camptower/camptower/actions/workflows/pr-title.yml)


Web-App zur Verwaltung, Organisation und Abrechnung von Vereinslagern, Jugendfreizeiten und Fliegerlagern. Die Anwendung ist als Docker-basierte Django-App mit PostgreSQL vorbereitet und kann lokal auch mit SQLite laufen.

## Funktionen

- Lager/Jahre mit Preisen, Abrechnungsregeln und lagerbezogenen Funktionsschaltern je Lager verwalten
- Vereinsnutzer mit E-Mail-/Passwort-Login, optionalen Passkeys, Authelia-SSO, Nutzerverwaltung, Passwort-Reset durch Admins und den Rollen `Admin`, `Bearbeiter` sowie der getrennten Verpflegungsrolle `Huebers`
- Teilnehmer, Zahlungen, Kostenpositionen und vorgestreckte Beträge pflegen
- Teilnehmer bearbeiten, ohne Datenverlust archivieren und wiederherstellen; im Kiosk ist ausschließlich das aktive Lager sichtbar
- Menschenlesbare Buchungsnummern im Format `B#00001`
- Server-seitige Abrechnung je Teilnehmer und Gesamtauswertung je Lager, mit persönlichen Fördersätzen oder lagerbezogenem Gruppenfaktor für zugeordnete Jugendgruppenmitglieder
- Unveränderliche, versionierte Lager-Abrechnungsläufe mit Verlauf und historischen CSV-, Excel- und PDF-Exporten
- Übersichtliche Preisverwaltung mit Lagerpauschalen für 1/2 Wochen und Teilnehmer/Begleitpersonen, Getränke, Standardpreise für Mahlzeiten und abweichende Tagespreise
- Native Dialoge für Preisregelanlage und -bearbeitung, damit Admins im Kontext der Preisübersicht bleiben
- Installierbare PWA für Verwaltung, private Teilnehmergeräte und zentrale Kiosk-Tablets mit explizitem Offline-Hinweis ohne Caching sensibler Anwendungsdaten
- Teilnehmer-Kiosk: gemeinsamer, zentral widerrufbarer Lager-PIN vor allen Kiosk-Seiten; danach persönlicher PIN-Login unter `/kiosk/` beziehungsweise zentraler 120-Sekunden-Kiosk unter `/central/kiosk/`
- Optionale Push-Benachrichtigungen für private Teilnehmer- und Verwaltungsgeräte zu Diensten, Buchungen, Essensfristen, Auslagen und offenen Verwaltungsaufgaben
- Manueller E-Mail-Versand über SMTP oder die optionale Cloudflare Email Sending API mit verschlüsselten Zugangsdaten, expliziter Empfängervorschau sowie versionsgebundenen Rechnungs-PDFs
- Dienstpläne: Anlage täglicher Vorlagen durch Admins, selbstständige Übernahme und Tausch von Diensten durch Teilnehmer im Kiosk sowie Tracking von Pflichtdiensten per Fortschrittsbalken
- Admin-Bearbeitung, Löschung und Wiederherstellung von Buchungen mit Änderungsprotokoll der abrechnungsrelevanten Felder
- CSV-/Excel-Import mit Vorschau und Validierung
- CSV-, Excel- und PDF-Export für Lager- und Einzelabrechnungen sowie Getränkeauswertungen; Einzel-PDFs öffnen als Vorschau im Browser
- Verwaltbare Rechtsseiten (Impressum, Datenschutz) mit globalem Editor und Footer-Integration

## Einblicke in das Tool

### Lagerübersicht für Admins und Bearbeiter

![Lagerübersicht mit Kennzahlen, Exporten, Dienstplanung und Teilnehmerabrechnung](docs/images/admin-camp-overview.png)

### Dienstplanung im Teilnehmer-Kiosk

![Kiosk-Dienstplan mit Pflichtdienst-Fortschritt, Tauschangeboten und offenen Diensten](docs/images/kiosk-shift-planning.png)

## Lokale Testinstanz

Mit `./scripts/start-testinstanz.sh` startet die lokale Demo unter `http://localhost:8000`.
Die [Testkonten mit Namen, Passwörtern und Kiosk-PINs](docs/README.md#lokale-testkonten) gelten ausschließlich für diese Testinstanz.

## Lokale Entwicklung

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
pre-commit install
npm ci
python src/manage.py migrate
python src/manage.py bootstrap_roles
python src/manage.py createsuperuser
python src/manage.py runserver
```

Das lokale Administratorkonto wird mit dem lokalen Python-Interpreter angelegt. Für Server und Docker gelten die Schritte zur [Ersteinrichtung](deploy/README.md#ersteinrichtung).

## Docker

```bash
cp .env.example .env
# Vor dem Start alle Pflichtwerte aus docs/runtime-settings.md setzen
docker compose pull
docker compose up -d
```

Vor `pull` und `up` die erforderlichen Werte in `.env` ergänzen. Die [Laufzeitoptionen](docs/runtime-settings.md) nennen alle Pflichtwerte, Proxy-Grenzen und den lokalen HTTP-Sonderfall. Das [Self-host-Deployment-Runbook](deploy/README.md) beschreibt Compose und Upgrades. Der interne Port bindet an `127.0.0.1:8000`. Für den Browser die konfigurierte HTTPS-Adresse verwenden.
Compose verwendet direkt das aktuelle Image
`ghcr.io/camptower/camptower:prod`; ein Checkout und lokaler Image-Build sind auf dem
Deployment-Host nicht erforderlich. Eine eigenständige Beispielkonfiguration liegt unter [`deploy/`](deploy/README.md).

Superuser können unter **Einstellungen → Betreiberbereich → Updates und Sicherungen** das neueste Image samt letztem Change prüfen und nach Bestätigung installieren.
Vor dem Update sichert der isolierte Update-Agent den laufenden Image-Digest und erstellt ein PostgreSQL-Backup. Nach der erneuten Bereitstellung prüft er den Healthcheck und den laufenden Digest. Im Fehlerfall versucht er, das bisherige Image wiederherzustellen. Datenbankmigrationen bleiben bestehen. Der Agent steuert den Stack über Portainer Business Edition,
erhält keinen Docker-Socket und bezieht alle Portainer-Zugangsdaten ausschließlich aus ENV/Stack-Variablen.

## Tests

```bash
.venv/bin/python -m pytest
.venv/bin/python -m pytest --cov=src/billing --cov-report=term-missing
.venv/bin/python src/manage.py check
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m mypy src
```

Playwright-End-to-End-Tests:

```bash
npx playwright install-deps
npx playwright install
npm run test:e2e
```

Interaktive E2E-Prüfung:

```bash
npm run test:e2e:headed
npm run test:e2e:ui
```

Lokaler Sammellauf:

```bash
npm run test:local
```

Die Python-Toolchain nutzt Ruff für Linting/Formatierung, mypy für statische Typprüfung, `factory_boy` für wiederverwendbare Testdaten und pre-commit für lokale Qualitäts- und Secret-Checks. `.env`-Dateien dürfen nicht committed werden; `.env.example` enthält nur sichere Platzhalter.

Um zusätzlich den älteren Projekt-Hook zu aktivieren:

```bash
git config core.hooksPath .githooks
```

## CI/CD & Automatisierung

Das Repository nutzt GitHub Actions für verschiedene Automatisierungen:
- **Tests (`ci.yml`)**: Führt bei jedem Push und PR die lokalen Python- und Playwright-Tests aus.
- **Docker (`docker.yml`)**: Baut und testet App- sowie Update-Agent-Image und pusht beide beim Merge in den `main`-Branch in die GitHub Container Registry (`ghcr.io`).
- **Security (`security.yml`)**: Scannt den Code und die Abhängigkeiten bei Push, PR und wöchentlich mit Trivy auf bekannte Schwachstellen; Details zu Release-Sicherheit und Disclosure stehen in [`docs/release-security.md`](docs/release-security.md) und [`SECURITY.md`](SECURITY.md).
- **PR Title & Changelog (`pr-title.yml`, `changelog-check.yml`)**: Erzwingen *Semantic Pull Requests* und fordern Changelog-Einträge bei Änderungen im Code.
- **Dependabot**: Hält `pip`-, `npm`- und `github-actions`-Abhängigkeiten automatisch aktuell.

## Konfiguration

Unter **Einstellungen → Betreiberbereich** verwalten aktive Superuser
Passkeys, Web Push, Aufbewahrung, Prüfintervalle und Ressourcenlimits.
Die [Betriebsanleitung](docs/runtime-settings.md) erklärt Übernahme,
Dienstgrenzen, externe Voraussetzungen und Rückkehr zu einer früheren Version.

Die [Minimalvorlage](.env.example) lässt die folgenden erweiterten Optionen bei ihren Standardwerten.

- `DJANGO_SECRET_KEY`: produktiver Secret Key, lokal nur Platzhalter verwenden.
- `DJANGO_DEBUG`: `1` für lokale Entwicklung, `0` für Docker/Deployment.
- `DJANGO_ALLOWED_HOSTS`: kommaseparierte Hostnamen.
- `CSRF_TRUSTED_ORIGINS`: kommaseparierte vertrauenswürdige Origins mit Schema.
- `DATABASE_URL`: Datenbank-URL; lokal kann SQLite für einen einzelnen Entwicklungsprozess genutzt werden, Docker und parallele Kiosk-Nutzung setzen PostgreSQL voraus.
- `DJANGO_HTTPS`: aktiviert in Produktion HTTPS-Redirect sowie sichere Session- und CSRF-Cookies.
- `KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES`: exakte direkte Proxy-IP-Adressen für die gerätegetrennte Lager-PIN-Drosselung.
- `AUTHELIA_SSO_ENABLED`: aktiviert optional Trusted-Header-SSO fuer vorhandene aktive Konten.
- `AUTHELIA_SSO_EMAIL_HEADER`: vom kontrollierten Proxy neu gesetzter E-Mail-Header, standardmaessig `Remote-Email`.
- `PASSKEY_ENABLED`: aktiviert die Passkey-Registrierung und den benutzernamenlosen Verwaltungslogin.
- `PASSKEY_RP_ID`: öffentlicher Domainname ohne Schema und Port; IP-Adressen sind nicht zulässig.
- `PASSKEY_RP_NAME`: im Authenticator angezeigter Name der Anwendung.
- `PASSKEY_ORIGIN`: exakter öffentlicher Origin; außerhalb von `localhost` ist HTTPS Pflicht.

Bei aktiviertem Authelia-SSO darf die App nicht direkt erreichbar sein. Der Reverse Proxy muss clientseitige
Identitaetsheader entfernen und `Remote-Email` ausschliesslich aus Authelias Forward-Auth-Antwort setzen. Django legt
weder Konten noch Rollen aus Authelia an; Details stehen in [`deploy/README.md`](deploy/README.md).
Passkey-Betrieb und Recovery sind in [`docs/passkeys.md`](docs/passkeys.md) beschrieben.

Pflichtvariablen für Container-Updates:

- `UPDATE_AGENT_TOKEN`: separates langes Secret für die interne Update-API.
- `UPDATE_AGENT_URL`: interne Agent-Adresse; im Beispiel-Compose `http://updater:8080`.
- `APP_IMAGE`: zu installierendes App-Image, standardmäßig das veröffentlichte `prod`-Image (`ghcr.io/camptower/camptower:prod`).
- `DATABASE_URL`: PostgreSQL-Verbindung, die der Update-Agent für Backups nutzt.
- `PORTAINER_URL`, `PORTAINER_API_KEY`, `PORTAINER_ENDPOINT_ID`, `PORTAINER_STACK_ID`: Portainer-Zielstack für Updates.

Optionale Update-Variablen:

- `UPDATE_HEALTH_TIMEOUT`: maximale Wartezeit auf den App-Healthcheck, standardmäßig `180`.
- `APP_HEALTH_URL`: Healthcheck-URL, die der Update-Agent nach einem Portainer-Redeploy abfragt.
- `TARGET_SERVICE`: Compose-Service des App-Containers, standardmäßig `app`; wird für den immutable Rollback-Digest genutzt.
- `PORTAINER_VERIFY_SSL`: `true` prüft Portainer-HTTPS-Zertifikate. Für interne Portainer-Instanzen mit Self-Signed-Zertifikat kann `false` gesetzt werden.
- `GHCR_TOKEN`: für den Versionskatalog erforderlich, wenn `APP_IMAGE` auf GHCR liegt; GitHub-Token ausschließlich mit `read:packages` und nur im Updater setzen. Bei einer ausschließlich benutzerdefinierten Registry bleibt die Variable leer.

Bei `DJANGO_DEBUG=0` startet die Anwendung nur mit einem mindestens 50 Zeichen langen `DJANGO_SECRET_KEY` und einem gültigen öffentlichen Ursprung. Eine explizite Hostliste bleibt für Sonderfälle möglich.

## Rollen

Die Rollen werden über Django-Gruppen abgebildet:

- `Admin`: Nutzer, Lager, Preise, Kategorien, Teilnehmer-PINs und den gemeinsamen Lager-PIN verwalten
- `Bearbeiter`: Teilnehmer, Zahlungen, Kosten und Abrechnungen bearbeiten
- Die Gruppe `Huebers` verwaltet die Verpflegung. Daraus ergeben sich keine Bearbeiterrechte.

Superuser haben automatisch vollen Zugriff.

## Dokumentation

Die zentrale Projektdokumentation liegt in [`docs/README.md`](docs/README.md). Zusätzlich gibt es statische HTML-Seiten, die direkt im Browser geöffnet werden können:

- [`docs/index.html`](docs/index.html): Gesamtübersicht
- [`docs/architecture.html`](docs/architecture.html): Architektur, Datenfluss und Abrechnungslogik
- [`docs/operations.html`](docs/operations.html): Setup, Betrieb, Tests und typische Admin-Abläufe
- [`docs/development.html`](docs/development.html): Entwicklung, Qualität, Security und UI-Konventionen

Beitrags- und Agentenregeln stehen in [`CONTRIBUTING.md`](CONTRIBUTING.md) und [`AGENTS.md`](AGENTS.md). Sicherheitsmeldungen und Release-Sicherheit sind in [`SECURITY.md`](SECURITY.md) und [`docs/release-security.md`](docs/release-security.md) beschrieben.

## Roadmap

- Getränke-/Essens-Workflow: optionale Schnellerfassung und weitere Auswertungen auf Basis der vorhandenen Tages-, Bestell- und Storno-Flüsse.
- Mehr Tests: zusätzliche Regressionstests für komplexe Settlement-, Dienstplan-, Import- und Export-Randfälle.
- UI-Ausbau: weitere Bearbeiten-/Löschen-Flows, Druckansichten und zusätzliche Dashboard-Auswertungen.
- KI-Auslese: Automatisierte KI-Auslese für Rechnungen aus Auslagen implementieren.

## Lizenz

Copyright © 2024–2026 Jan Sellerbeck.

CampTower ist unter der
[PolyForm Noncommercial License 1.0.0](LICENSE.md) source-available.

Nichtkommerzielle Nutzung ist im Rahmen dieser Lizenz gestattet.
Kommerzielle Nutzung erfordert eine separate Lizenz.

Weitere Informationen:
[Commercial Licensing](COMMERCIAL-LICENSING.md)

Beiträge zum Projekt unterliegen dem
[Contributor License Agreement](CLA.md).
