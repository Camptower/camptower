# Projektdokumentation

Diese Dokumentation fasst CampTower zusammen und verweist auf die Detaildokumente im Repository.

## Überblick

CampTower ist eine Django-Webapp zur Verwaltung, Organisation und Abrechnung von Vereinslagern, Jugendfreizeiten und Fliegerlagern. Sie unterstützt Lager, Nutzer und Teilnehmer, Preisregeln, Förderlogik, Zahlungen, Auslagen, Import/Export, Dienstplanung und einen Kiosk-Modus für Teilnehmer.

Der typische Ablauf:

1. Ein Admin legt ein Lager an und pflegt Preise mit individuellen Fördersätzen.
2. Teilnehmer werden manuell angelegt oder per CSV/XLSX importiert.
3. Preisregeln werden im Adminbereich gepflegt, inklusive Lagerpauschalen für 1/2 Wochen und Teilnehmer/Begleitpersonen.
4. Admins erzeugen Dienste aus täglichen Vorlagen oder pflegen einzelne Dienste; Teilnehmer übernehmen oder tauschen Dienste im Kiosk.
5. Teilnehmer entsperren den Kiosk mit dem gemeinsamen Lager-PIN und melden sich anschließend mit ihrer persönlichen PIN an.
6. Die Abrechnung berechnet Brutto, Förderung, Soll, Zahlungen, vorgestreckte Beträge, Guthabenauszahlungen und den offenen Saldo.
7. Ergebnisse können als CSV, Excel-Arbeitsmappe oder PDF exportiert werden.

## Wichtige Funktionen

- Die Gruppe `Admin` verwaltet unter anderem Nutzer, Lager und Preise. `Bearbeiter` pflegen Teilnehmer und Abrechnungen. Die separate Gruppe `Huebers` darf die Verpflegung verwalten, ohne dadurch Bearbeiterrechte zu erhalten. Superuser bestehen die Admin- und Bearbeiterprüfungen.
- Ersteinrichtung bei Docker und Server: Das erste Administratorkonto im App-Container mit `docker compose exec app python manage.py createsuperuser` anlegen. Für die optionale Ersteinrichtung im Browser siehe [Betriebsanleitung](../deploy/README.md#ersteinrichtung). Lokal wird das Konto mit dem Befehl aus „Lokaler Start“ erzeugt.
- Anmeldung: Verwaltungsnutzer können neben Passwort und optionalem Authelia-SSO eigene Passkeys registrieren und benutzernamenlos verwenden.
- Preisverwaltung: eigene Admin-Route für Lagerpauschalen, Getränke, Standard-Mahlzeitenpreise, abweichende Tagespreise und sonstige Preisregeln.
- Im Modus „Persönliche Sätze“ ergibt sich die Förderung für Jugendgruppenmitglieder je Position aus `Element-Fördersatz * Hilfssatz * Berufssatz`. Im Lager kann alternativ „Gruppenfaktor“ gelten. Bei einer Gruppenzuordnung wird der Element-Fördersatz mit dem Lagergruppenfaktor multipliziert. Ohne Zuordnung bleiben persönliche Sätze maßgeblich. Familienmitglieder mit eigener Jugendgruppenkennzeichnung nutzen weiterhin den Positionsfördersatz.
- Kiosk: gemeinsamer Lager-PIN mit persistentem, zentral widerrufbarem Geräte-Cookie vor dem persönlichen PIN-Login; privater Modus unter `/kiosk/` und zentraler Gemeinschaftsmodus mit automatischer Abmeldung unter `/central/kiosk/`.
- PWA und Push: getrennte Installationen für Verwaltung, private Geräte und zentrale Kiosks; Push ist nur auf privaten Geräten verfügbar und wird über eine Datenbank-Outbox zugestellt.
- E-Mail: Admins wählen SMTP oder die Cloudflare Email Sending API im Webinterface und bestätigen Informations- oder Rechnungsversand erst nach einer exakten Empfängervorschau.
- Dienstplanung: tägliche Vorlagen, automatische Generierung über den Lagerzeitraum, manuelle Dienste, Soll-Dienste anhand gebuchter Nächte, Fortschrittsanzeige, Besetzungsauswertung und Tauschangebote.
- Buchungsbearbeitung: Admins können Kostenpositionen stornieren, wiederherstellen und korrigieren; abrechnungsrelevante Änderungen werden im Audit-Protokoll gespeichert.
- Teilnehmerverwaltung: Bearbeiten, verlustfreies Archivieren und Wiederherstellen; archivierte Teilnehmer bleiben historisch nachvollziehbar, sind aber nicht im Kiosk oder in neuen Abrechnungsläufen sichtbar.
- Abrechnung: Live-Berechnung in `src/billing/services.py` sowie unveränderliche, versionierte Lagerläufe mit Bearbeiter, Zeitpunkt und historischen Exporten.
- Import/Export: Teilnehmerimport per CSV/XLSX, Abrechnungsexporte als Lager-CSV, Getränke-CSV, Excel-Arbeitsmappe und Einzelabrechnung als PDF-Vorschau im Browser.

## Projektstruktur

- [Launch-Roadmap](architecture/launch-roadmap.md) mit Abhängigkeiten, kritischem Pfad und getrennten Freigaben für Pilot, Verkauf und Bestandsmigration.
- [Architekturentscheidung zur Mandantentrennung](architecture/adr-tenant-isolation.md) und [Migrations- und Prüfplan](architecture/tenant-verification.md) für das geplante SaaS-Angebot. Die technische Umsetzung steht aus.
- [Bereinigungsbericht zu #669](architecture/repo-cleanup-report.md) mit Fundstellen, Laufzeitvergleich und verbleibenden Risiken.
- [Bestandsaufnahme zum SaaS-Start](architecture/launch-gap-analysis.md) mit Qualitätsbaseline und historischen Einzelbewertungen der Launch-Arbeitspakete (Stand 25.12.2026).
- [`../README.md`](../README.md): Einstieg, Setup, Tests, Rollen und Roadmap.
- [`../FILES.md`](../FILES.md): schnelle Dateiübersicht.
- [`../src/billing/README.md`](../src/billing/README.md): Domain-App mit Modellen, Services, Views, Import/Export und Rollen.
- [`../src/config/README.md`](../src/config/README.md): Django-Projektkonfiguration.
- [`../src/templates/README.md`](../src/templates/README.md): servergerenderte Templates.
- [`../src/static/billing/README.md`](../src/static/billing/README.md): CSS und statische Assets.
- [`../scripts/README.md`](../scripts/README.md): lokale Hilfsskripte.
- [`../tests/README.md`](../tests/README.md): Teststruktur und Testbefehle.
- [`../tests/e2e/README.md`](../tests/e2e/README.md): Playwright-End-to-End-Tests.
- [`passkeys.md`](passkeys.md): Passkey-Betrieb, Sicherheitsgrenzen und Recovery.
- [`pwa-push.md`](pwa-push.md): PWA-Gerätemodi, Offline-Grenzen, VAPID-Konfiguration und Push-Worker.
- [Offline-Betrieb auf installierten Geräten](architecture/offline-betrieb.md) mit automatischem Laden, persönlichen Anfragen für Getränke, Essen und Dienste, Serverabgleich und offenen Freigaben im isolierten Test.
- [`email-delivery.md`](email-delivery.md): manuelle Empfängerauswahl, verschlüsselte Zugangsdaten und E-Mail-Outbox.
- [`../SECURITY.md`](../SECURITY.md): private Meldung von Sicherheitslücken, Offenlegung und offene CRA-Entscheidungen (`#695`).
- [`release-security.md`](release-security.md): Release-Kanäle, Update-/Rollback-Runbook, CI-Gates, GitHub-Rulesets, Ausnahmenregister und Kompatibilitätsmatrix.
- [`sbom.md`](sbom.md): Container-SBOMs (SPDX 2.3), Digest-Kette und Verifikation.

## Zentrale Codebereiche

`src/billing/models.py` enthält das Datenmodell für Lager, Nutzerprofile, Teilnehmer, Preisregeln, Kosten, Zahlungen, Auslagen, den widerrufbaren Lagerzugang, persönliche Kiosk-PINs, Mahlzeiten, Dienstpläne und Abrechnungsläufe.

`src/billing/services.py` enthält die Abrechnungslogik und Audit-Helfer. Hier werden Lagerpauschalen automatisch ausgewählt, Förderung berechnet, Kiosk-Zusammenfassungen erzeugt und Buchungsänderungen vergleichbar protokolliert.

`src/billing/forms.py` enthält die Formulare für Admin, Bearbeiter und Kiosk. Die Preisverwaltung nutzt eine eigene Matrix für die vier Lagerpauschalen und ein separates Formular für Standardpreise von Frühstück und Abendessen.

`src/billing/views.py` enthält die servergerenderten Seiten für Setup, Nutzerverwaltung, Lager, Teilnehmer, Preisverwaltung, Mahlzeiten, Dienstplanung, Import/Export und Kiosk.

## Screenshots

- [Admin-Lagerübersicht](images/admin-camp-overview.png)
- [Dienstplanung im Kiosk](images/kiosk-shift-planning.png)

## Importformat

Unter **Teilnehmende → Importieren** gibt es eine Excel-Vorlage mit Beispielen. Vor dem Hochladen die Beispielzeilen ersetzen. Der Import akzeptiert XLSX und CSV in UTF-8 mit Komma oder Semikolon als Trennzeichen (maximal 5 MB und 5.000 Datenzeilen). Die erste Zeile enthält die Spaltennamen. Dieses CSV-Beispiel zeigt alle sechs Pflichtfelder.

```csv
Vorname;Nachname;Anreise;Abreise;Hilfssatz;Berufssatz
Ada;Beispiel;01.08.2026;04.08.2026;0,25;1
```

Die Spalten dürfen anders angeordnet sein. Auch `first_name`, `last_name`, `arrival_date`, `departure_date`, `hilfssatz` und `berufssatz` werden erkannt. Jedes Feld darf nur einmal vorkommen. Beide Sätze liegen zwischen 0 und 1. Bei Komma als Trennzeichen Dezimalwerte mit Punkt schreiben oder in Anführungszeichen setzen.

Optional sind `status`, `is_child`, `is_youth_group`, `is_companion`, `booked_nights`, `actual_nights` und `notes`. Als Ja gelten unter anderem `1`, `true`, `ja`, `yes` und `x`. Nur Admins können `email`, `phone`, `birth_date`, `postal_code`, `gender` und `kjfp_role` übernehmen. Werte aus unbekannten Spalten landen in den Notizen.

Die Vorschau speichert noch nichts. Sortieren und Filtern ändern nur die Ansicht. Die Bestätigung übernimmt gültige Zeilen in Dateireihenfolge. Stimmen Vor- und Nachname im selben Lager exakt überein, wird dieselbe Person aktualisiert. Dabei können auch leere oder fehlende Felder bisherige Angaben löschen. Ohne Status sind neue Personen „Angemeldet“, vorhandene behalten ihren Status. Bei archivierten Treffern muss vor dem Import die betroffene Zeile entfernt oder die Person wiederhergestellt werden.

## Exporte

- Lagerabrechnung als CSV: Nachname, Vorname, Familienziele, Brutto, Förderung, Soll, Gezahlt, Vorgestreckt, Ausgezahlt und Offen.
- Getränke als CSV: historische `DrinkEntry`-Daten und aktuelle Kiosk-Getränkebuchungen aus `Charge`.
- Excel-Arbeitsmappe: Blatt `Abrechnung` plus Blatt `Teilnehmer`.
- Einzelabrechnung als PDF: Positionen und Summen für einen Teilnehmer, als Browser-Vorschau mit Downloadmöglichkeit im PDF-Viewer.
- Gespeicherte Lagerläufe: versionsgebundene CSV- und Excel-Dateien sowie PDF-Snapshots je Teilnehmer als Browser-Vorschau.
- KJFP-Export (nur Admins): Vorab-Prüfung zu Teilnehmerzahl, Alter, Stammdaten und Belegen sowie Download als 5-Blatt-Excel-Arbeitsmappe (`kjfp-daten-<jahr>.xlsx`) oder vollständiges ZIP-Paket (`kjfp-paket-<jahr>.zip`) mit nummerierten Belegkopien und `README.txt`.

## Lokaler Start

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

Das lokale Administratorkonto wird mit dem lokalen Python-Interpreter angelegt. Danach läuft die Anwendung unter `http://localhost:8000`. Für Docker und Server gelten die Schritte zur [Ersteinrichtung](../deploy/README.md#ersteinrichtung).

Für die gemeinsame lokale Demo- und Testdatenbank (standardmäßig `src/db.sqlite3`) können anschließend die synthetischen Beispieldaten erzeugt werden:

```bash
python src/manage.py seed_local_test_db
```

Der Befehl ist idempotent, verwendet ausschließlich `example.test`-Daten und schreibt keine E-Mails, Push-Nachrichten oder Passkeys. pytest, CI und parallele Playwright-Worker behalten ihre isolierten Datenbanken. Für einen einzelnen E2E- beziehungsweise Review-Server kann `SEED_LOCAL_TEST_DB=1` gesetzt werden.

Die [Tabelle der lokalen Testkonten](#lokale-testkonten) nennt die Zugangsdaten des Startskripts. Der direkte Seed ohne Zusatzoptionen verwendet technische Namen, etwa „AdultComplete Synthetic“ statt „Nora Nordwind“. Er richtet weder die zusätzlichen visuellen Szenarien noch die Kopierhilfe ein.

Der Startbefehl befüllt das aktive Lager mit 36 frei erfundenen Teilnahmeprofilen: etwa Nora Nordwind mit Familienkonto, Alma Aufwind als Lagerleitung sowie Jugendliche, Angemeldete, offene Freigaben und Stornos. Die bisherigen Login-Namen und Demo-PINs bleiben gleich. Die Leitungs-, Kiosk- und Finanzansichten zeigen benannte Dienste, Mahlzeiten und Auslagen. Direkte Seed-Aufrufe und isolierte CI-Tests nutzen weiterhin ihre bisherigen technischen Beispieldaten.

Beim Start mit `scripts/start-testinstanz.sh` erscheint zusätzlich in der Lagerliste **Demo: Lagerregeln und Unterlagen**. Melde dich als `local-admin` an und öffne dort **Lagerregeln und Unterlagen**, die **Einwilligungsübersicht** oder die **Vertretungskontakte**. Die Demo enthält eine veröffentlichte Lagerregel, eine veröffentlichte Ausflugserklärung und einen bearbeitbaren Entwurf. Viktor Vater ist Lea Vater zugeordnet; in der Übersicht gibt es offene, freigegebene und zu korrigierende Unterlagen sowie eine Einreichung in Prüfung.

Die lokale Testinstanz startet mit `./scripts/start-testinstanz.sh` auf `http://localhost:8000`. Der Standardmodus liefert HTML und statische Dateien mit `Cache-Control: no-store`. Sein Service Worker lädt die Oberfläche aus dem Netzwerk und übernimmt auch einen bereits geöffneten Tab. Anmeldungen und lokale Einstellungen bleiben erhalten. `./scripts/start-testinstanz.sh --pwa` verwendet die reguläre Offline- und Cache-Behandlung. Beide Aufrufe nutzen dieselbe SQLite-Datei. Mailaktionen bleiben auf einen Speicher-Backend im gestarteten Prozess beschränkt.

### Lokale Testkonten

Starte im Projektordner `./scripts/start-testinstanz.sh`. Öffne **Testzugänge** unter dem Anmeldeformular. Ein Klick auf einen Namen oder die Eingabetaste auf dem Namensbutton meldet dich über das normale Formular an. Die getrennten Schaltflächen für Benutzername, Passwort oder PIN kopieren jeweils einen Wert. Wenn der Browser die Zwischenablage sperrt, markiert die Seite den Wert zum manuellen Kopieren. Ohne JavaScript kannst du die Werte selbst markieren und eintragen.

- In der [Verwaltung](http://localhost:8000/login/) öffnet **Adam Admin** die Lagerverwaltung. Beim deaktivierten Konto Ivo Inaktiv kannst du die Werte für einen manuellen Fehlversuch kopieren.
- Im [privaten Kiosk](http://localhost:8000/kiosk/login/) und im [zentralen Kiosk](http://localhost:8000/central/kiosk/login/) klickst du zuerst unter **Testzugänge** auf **Gemeinsame Lager-PIN**. Bereits freigeschaltete Browser überspringen diesen Schritt. Öffne anschließend **Testzugänge** bei der Personenauswahl und wähle den Namen.

Im **Local Testlager Active** findest du zwei Regeln zu Nachtruhe und Feuerstelle sowie Hinweise zur Morgenrunde und zum Trinkwasser. Mara, Nils, Nora und Ben haben beide Beispielregeln bereits bestätigt und sind dafür freigegeben. Unter **Bereiche → Lagerregeln und Unterlagen** kannst du den Stand prüfen. Oona startet mit zwei offenen Regeln. Nach dem Einreichen prüft die Lagerleitung die Bestätigung. Beim Neustart bleiben Einreichungen erhalten. Selbst angelegte Regeln und neue Fassungen brauchen eine eigene Bestätigung.

Die Anzeige enthält feste, synthetische Startwerte. Bei geänderter oder gesperrter persönlicher PIN entfällt der jeweilige Schnellzugang. Die Anzeige setzt den lokalen Testmodus mit DEBUG, SQLite und lokalem Host und Client voraus. Ein gewöhnlicher Entwicklungsserver oder der normale Betrieb zeigt keine Testzugänge. Verwende diese Werte ausschließlich für Testdaten.

| Name und Rolle | Lokaler Einstieg | Camp und erwarteter Zustand |
| --- | --- | --- |
| Adam Admin | `/login/`, `local-admin` / `LocalAdmin-417-Only!` | Verwaltung einschließlich System-Update, Positionsauswertung, Regeln und Einreichungen |
| Lina Leitung | `/login/`, `local-lead` / `LocalDemo-417-Only!` | Verwaltungsaufgaben ohne System-Update |
| Eva Einsatz · Bearbeitung | `/login/`, `local-editor` / `LocalEditor-417-Only!` | Teilnehmer und Buchungen, keine Positionsauswertung |
| Hanna Hübers · Verpflegung | `/login/`, `local-huebers` / `LocalHuebers-417-Only!` | Essensverwaltung gemäß Huebers-Rolle |
| Gerd Gast | `/login/`, `local-visitor` / `LocalDemo-417-Only!` | Aktives Konto ohne Verwaltungsrolle |
| Ivo Inaktiv | `/login/`, `local-inactive` / `LocalInactive-417-Only!` | Anmeldung wegen deaktiviertem Konto gesperrt |
| Mara Morgenstern und Nils Nebelung | Beide Kioske, gleiche Startwerte wie Nora | **Local Testlager Active**, beide Beispielregeln freigegeben |
| Oona Ostwind | Beide Kioske, gleiche Startwerte wie Nora | **Local Testlager Active**, offene Regeln selbst einreichen |
| Nora Nordwind | `/kiosk/login/` oder `/central/kiosk/login/`, Lager-PIN `864208`, Personen-PIN `2468` | **Local Testlager Active**, eigenes Profil und Familienmitglieder |
| Elias Eichholz | Beide Kioske, Lager-PIN `864208`, Personen-PIN `8642` | **Local Testlager Active**, nach dem Start für fünf Minuten gesperrt. Bewusster Sperrfall ohne Kopierhilfe |
| Ben Nordwind · Begleitperson | Gleiche Kiosk-Einstiege und Lager-PIN, eigene PIN `9753` | **Local Testlager Active**, eigener Begleitdatensatz |
| Mira Morgen, Maximilian-Alexander Sonnenberg-Westerhagen-Rheinaue | `/kiosk/login/` oder `/central/kiosk/login/`, Lager-PIN `864208`, Personen-PIN `2468` | **Demo: Buchung und Positionsauswertung** aktivieren. Getränke, Essen und Dienste sowie gefüllte Tabellen |
| Paul Vater | Dieselben Kiosk-Einstiege, Lager-PIN `864208`, Personen-PIN `2468` | **Demo: Lagerregeln und Unterlagen** aktivieren. Pflichtregel sperrt Buchungen bis zur Bestätigung |
| Viktor Vater, Nora Ried, David Wald | Verwaltung → Lagerregeln und Unterlagen → Elternkontakte | Gemeinsame Kontakte für Geschwister, separate Kontakte mit Prüfstatus sowie Erwachsene ohne Sorgeberechtigte. Der Seed erzeugt keine Einladungen oder Zugangscodes |

Zum Wechsel im Kiosk in **Lagerdaten & Einstellungen** das gewünschte Demo-Lager aktivieren. Es kann jeweils ein Lager aktiv sein. **Demo: Kiosk in Wartung** zeigt den Wartungszustand, **Local Testlager Pre-Camp** die Vorlager-Ansicht mit eingeschränkten Funktionen, **Local Testlager Archived** abgeschlossene Vorgänge und **Demo: Leeres Lager mit wenigen Funktionen** leere Listen. Das Buchungslager liegt beim Anlegen im aktuellen Zeitraum. Für einen späteren Testtermin lässt sich der Zeitraum im dafür vorgesehenen Formular ändern.

Die erweiterten Szenarien werden nur mit `--visual-demo` in einer lokalen SQLite-Testinstanz mit DEBUG erzeugt. Der normale Seed und die E2E-Fixtures behalten ihren Umfang. Wiederholte Starts erhalten manuelle Änderungen an den zusätzlichen Beispielen und verschicken keine Nachrichten oder Einladungen.

Beim Skriptstart wird das separate **Local Testlager Active** zum aktiven Lager: Es beginnt drei Tage vor dem heutigen Anwendungsdatum und endet sieben Tage danach. An- und Abreise, Anwesenheit, Mahlzeiten und Finanzbeispiele folgen demselben Kalender. Mit `TEST_CAMP_DATE=2027-01-01 ./scripts/start-testinstanz.sh` kannst du für die Beispieldaten ein festes Bezugsdatum setzen; die Uhr der Anwendung ändert sich dadurch nicht. Der direkte Seed-Befehl ohne Datumsoption bleibt deterministisch. Starte die Testinstanz normal neu, um die Demo auch in einer bestehenden lokalen Datenbank anzulegen. Beim erneuten Start werden kalenderbezogene Seed-Daten auf das Bezugsdatum verschoben, vorhandene Seed-IDs und fremde Datensätze bleiben erhalten. Der Start versendet keine E-Mails und erstellt keine Einladungslinks. Der optionale Schalter `--consent-demo` setzt eine lokale SQLite-Konfiguration mit `DJANGO_DEBUG=1` voraus und ist beim E2E-Seed nicht aktiv.

**Kioskumsatz prüfen**. Öffne in der Verwaltung die Übersicht von **Local Testlager Active** oder **Demo: Buchung und Positionsauswertung**. Die Grafik zählt am Kiosk gebuchte Getränke und Mahlzeiten im angezeigten Zeitraum. Manuelle Positionen, Stornos und Anzahlungen bleiben außen vor. Bei einer älteren Testdatenbank genügt ein Neustart mit `./scripts/start-testinstanz.sh`. Das Skript ergänzt die fehlende Kioskzuordnung an den dafür vorgesehenen Demobuchungen. Die SQLite-Datei kann bestehen bleiben.

Seed-Eigentum wird explizit in `LocalSeedOwnership` pro Modell und Datensatz gespeichert. Namen, E-Mail-Adressen und passende Passwörter begründen kein Eigentum. Jede Kollision mit einem unmarkierten oder mehrdeutigen Datensatz bricht den gesamten Lauf transaktional ab; das gilt auch für PINs, Anwesenheit und Finanzdaten. Bestehende gemeinsame Rollenrechte bleiben unverändert.

Alte Seed-Daten ohne Eigentumsmarkierungen werden nicht automatisch übernommen. Für solche lokalen Demo-Daten eine separate neue Testdatenbank anlegen; gemischte Bestandsdaten weder löschen noch anhand ihrer Namen nachträglich markieren. Bei Löschung eines Seed-Datensatzes wird seine Markierung entfernt. Wiederholte Läufe aktualisieren nur explizit zugeordnete Seed-Daten; sonstige zusätzliche Datensätze bleiben erhalten.

## Tests

```bash
.venv/bin/python src/manage.py check
.venv/bin/python -m pytest
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m mypy src
```

Für Browsertests:

```bash
npm run test:e2e
```

Der lokale Sammellauf ist:

```bash
npm run test:local
```

## CI/CD & Automatisierung

Alle automatisierten GitHub-Actions-Workflows liegen in `.github/workflows/`:
- **Tests** (`ci.yml`): Lokale Tests und Playwright.
- **Docker** (`docker.yml`): Image Build, Test & Push zur Container Registry.
- **Sicherheit** (`security.yml`): Trivy Vulnerability Scans (Details: [`release-security.md`](release-security.md)).
- **Release & DAST** (`release.yml`, `dast.yml`): Manuelle Produktions-Promotion mit SBOM-Prüfung sowie report-only OWASP ZAP Baseline Scans.
- **Compliance** (`pr-title.yml`, `changelog-check.yml`): Erzwingt Semantic PR Titles und zwingende Changelog-Einträge bei Code-Änderungen.
Dependabot hält die Abhängigkeiten aktuell.

## Qualitäts- und Sicherheitsregeln

Die Beitragsregeln stehen in [`../CONTRIBUTING.md`](../CONTRIBUTING.md), die Agentenregeln in [`../AGENTS.md`](../AGENTS.md).

- Ruff ist das Standardwerkzeug für Linting und Formatierung.
- pre-commit führt lokale Qualitäts- und Secret-Checks aus.
- Neue Python-Funktionen sollen Type Hints nutzen.
- Django-ORM-Code soll N+1-Abfragen vermeiden und kritische Finanzoperationen transaktional ausführen.
- `.env`-Dateien, personenbezogene Daten, Zahlungsdetails, PINs und Secrets dürfen nicht committed oder geloggt werden.
- Servergerenderte Templates sollen semantisches HTML, mobile-first Layouts, barrierearme Formulare und modernes Vanilla JavaScript verwenden.

## HTML-Dokumentation

Die wichtigsten Übersichten liegen zusätzlich als HTML vor:

- [`index.html`](index.html): Gesamtübersicht.
- [`user_guide.html`](user_guide.html): Benutzerhandbuch für Teilnehmer, Abrechner, Bearbeiter und Admins.
- [`architecture.html`](architecture.html): Architektur, Datenfluss und Abrechnungslogik.
- [`operations.html`](operations.html): Setup, Betrieb, Tests und typische Admin-Abläufe.
- [`development.html`](development.html): Beitragsregeln, Tooling, Security, ORM, Tests und UI-Konventionen.

## Essenskalender

Die Essensübersicht zeigt Abendessen als responsive Tageskarten. Heute und zukünftige Tage können manuell gesperrt oder entsperrt werden; Frühstück bleibt ohne diese Steuerung. Die angezeigte Richtzeit löst keine automatische Sperre aus. Eine als versandt markierte Caterer-Bestellung sperrt den Abendessen-Tag jedoch unabhängig vom manuellen Override, bis sie als nicht bestellt markiert wird.

![Abendessen-Tageskalender auf dem Desktop](images/manual-dinner-booking-calendar-desktop-light.png)

![Abendessen-Tageskalender mobil im Dark Mode](images/manual-dinner-booking-calendar-mobile-dark.png)
