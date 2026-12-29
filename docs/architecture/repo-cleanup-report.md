# Bereinigung vor dem SaaS-Start

[Auftrag #669](https://github.com/Camptower/camptower/issues/669) · [Bestandsaufnahme #712](launch-gap-analysis.md#bereinigungsplan-für-669) · [Test-Landkarte](../../tests/TEST_MAP.md) · [Architektur](../architecture.html) · [Betrieb](../operations.html)

Ausgangspunkt ist [`6d94c2fb4e46c0a5063979be460a24f9a2efb5d9`](https://github.com/Camptower/camptower/commit/6d94c2fb4e46c0a5063979be460a24f9a2efb5d9) nach [#827](https://github.com/Camptower/camptower/pull/827). Die [Main-Prüfung](https://github.com/Camptower/camptower/actions/runs/51929233853) klassifizierte #827 als Dokumentation. Der Anwendungscode entspricht der [ausgeführten Baseline](launch-gap-analysis.md#qualitätsbaseline). Alle lokalen Prüfungen verwendeten isolierte synthetische Daten.

Der erste lokal geprüfte Stand in #828 vom 26.12.2026 ist [`4815829e0890ecea8c7f5432c2585eabdf153400`](https://github.com/Camptower/camptower/commit/4815829e0890ecea8c7f5432c2585eabdf153400). Der anschließende Commit [`e131f2b`](https://github.com/Camptower/camptower/commit/e131f2b7021daae1d48d65be03c059ac6bc1408f) ergänzt die Dokumentation und bildet den zweiten Vergleichsstand für die Testoptimierung. [PR #828](https://github.com/Camptower/camptower/pull/828) verknüpft die CI-Nachweise mit dem jeweiligen PR-Stand.

**Ergebnis für #669.** Die [sechs vollständigen Vergleichsläufe](#ergebnis-der-sechs-vollständigen-läufe) ergaben im Median 4110,7855 s auf Main vor #828 und 3197,527 s auf dem optimierten Stand. Das entspricht 1,2856×. Das zusätzliche Ziel von 100× wurde verfehlt. Die dritte Runde wurde auf dem früheren PR-Stand abgebrochen. Alle ursprünglichen Test-IDs sind enthalten. Die [Testverträge](#geänderte-testverträge) und die [CI-Nachweise](#github-nachweise-zu-778cbf0) beschreiben den geprüften Umfang.

## Was sich für den Betrieb ändert

Es gibt keine neue Datenbankmigration, keine geänderte Route und keine Umstellung von Datenformaten, Rollen, Worker-Rechten oder Deployment. Vorhandene Installationen können den bisherigen Upgradepfad verwenden. Für eine Rücknahme genügt aus Sicht dieser Änderungen die vorige App-Version mit den zugehörigen Workern und statischen Dateien. Bei weiteren Änderungen im Release gilt die [Prüfung der Migrationskompatibilität](../release-security.md#32-minimaler-sicherer-rollback-pfad).

Der Abgleich korrigiert die [Betriebsanleitung](../operations.html). Im Compose-Stack liegen aktuelle Sicherungen unter `PERSISTENCE_DIR/backups`. Die Stack-Variable `BACKUP_DIR` dient der Übernahme des Altbestands. Manuelle Sicherungsskripte lesen die gleichnamige Variable aus ihrer Shell. Vor einer Wiederherstellung müssen alle schreibenden Dienste ruhen. Ein Wechsel des App-Images macht Datenbankmigrationen nicht rückgängig. Ein produktiver Rollout oder Restore war kein Teil der Prüfung. Für alte PostgreSQL-Installationen mit abweichenden Stornospalten gilt der [Sonderfall aus #48](#sonderfall-alte-stornospalten-auf-postgresql).

## Entfernungen und Ersatz

Die Pfade der Anwendung sind relativ zu `src/billing/`, die der Tests zu `tests/`. Die Nummern entsprechen dem [Bereinigungsplan](launch-gap-analysis.md#bereinigungsplan-für-669).

| Paket | Befund und Änderung | Erhaltener Vertrag und Nachweis |
| --- | --- | --- |
| 2 · Abrechnung | `services.py` führt Summen, Saldo und Aufbau von `SettlementResult` in `_build_settlement_result` zusammen. Einzelabfragen und Vorladen im Stapel bleiben getrennt. | Das Ergebnis umfasst dieselben gerundeten Positionen und Familienziele. **Saldo = Soll − Zahlungen − anerkannte Auslagen + Auszahlungen.** In `test_settlements.py` stimmen beide vollständigen Ergebnisse auch nach Wiederherstellung überein. Das Soll steigt von 62,50 auf 161,50 Euro, die Zahlungen von 30 auf 129 Euro. Der Saldo bleibt 26,50 Euro. Der Test zum Tarifwechsel erwartet 9,00 bzw. 9,60 Euro. Leere Listen lösen keine DB-Abfrage aus. |
| 4 · Profile | In `models.py` teilen `Participant` und `ParticipantFamilyMember` Altersberechnung und Feldbereinigung. Beide öffentlichen Methoden und der Aufruf von `super().clean()` bleiben erhalten. | `test_daily_attendance.py` deckt beide Profile ohne Datenbankaufbau ab, einschließlich Geburtstag, fehlendem Datum, Zukunft, lokaler Zeit, Feldfehler und PLZ. Bestehende Schalttag-, Formular- und Familienfälle bleiben separat. |
| 4 · Einwilligung | Der private Helfer `_age_on_camp_start` in `consent_views.py` hatte keinen Aufrufer. Auf der Basis liefert `git grep -w _age_on_camp_start 6d94c2f -- src tests` nur die Definition. Kein Dekorator, keine Registrierung, 0 von 6 Anweisungen in der Baseline ausgeführt. | `consent_requirements.py` ermittelt das Alter bereits über das Profil. `test_consent_requirements.py` prüft Volljährigkeit am Stichtag, Minderjährigkeit am Vortag sowie die ungeklärte Anforderung bei fehlendem oder künftigem Geburtsdatum. |
| 5 · Konfiguration | Drei funktionsgleiche private Leser in `email_credentials.py`, `importers.py` und `receipt_storage.py` wurden durch `secret_settings.get_configured_secret_keys` ersetzt. Alle bisherigen Aufrufe lagen innerhalb der jeweiligen Module. | Primärwert unverändert, Ersatzwerte ohne Leerraum an den Rändern, ohne Leerwerte und Duplikate, in ursprünglicher Reihenfolge und bei jedem Zugriff neu gelesen. Schlüsselzwecke, Versionen, historische Leser und Schreibformate bleiben je Modul getrennt. `test_pqc_crypto_hygiene.py`, `test_upload_storage_hardening.py` und `test_importers.py` sichern Wechsel und Altbestand. |
| 9 · Kiosk | [`7813965`](https://github.com/Camptower/camptower/commit/7813965) entfernte die letzten drei Einbindungen von `src/templates/billing/kiosk_meal_calendar_days.html`. Auch die Prüfung der Loader, dynamischen Namen und Dokumentation ergab keinen Verbraucher. Das obsolete Fragment ist entfernt. | `kiosk_home.html` rendert Kalender, Buchungsdialog und Tagesdetails selbst. `test_kiosk.py` prüft Tage, Preise, Auswahl, Sperren, getrennte Mahlzeiten und Detaildialog. |
| 9 · Spende | [`bb5c0be`](https://github.com/Camptower/camptower/commit/bb5c0be) entfernte die Einbindung von `src/static/js/confetti.browser.min.js`. Es gab keinen weiteren Aufruf, dokumentierten API-Vertrag oder Eintrag in einer der drei Cache-Listen. Das verbliebene Skript ist entfernt. | `test_kiosk_donation_creates_charge` prüft private und zentrale Buchung, Bestätigung und das Ausbleiben des Skripts und des alten Sitzungsmerkmals. Der ungültige Betrag bleibt ein eigener Fall. Zusammen mit den Kalenderfällen bestanden 12 gezielte Tests nach der Entfernung. |

Die Finanztests charakterisierten die Übereinstimmung vor dem Umbau. Dort war bereits Gleichheit zu erwarten. Die getrennten Sollwerte verhindern, dass derselbe Rechenfehler in beiden Wegen unbemerkt bleibt. Die Verträge für die neue Konfigurationsfunktion, die Admin-Fixture und die Coverage-Regel scheiterten zunächst am alten Stand. Die Profilprüfung läuft nach der Zusammenführung über die öffentlichen Modellmethoden. Die bestehenden Negativtests bleiben erhalten.

## Inventur und bewusste Grenzen

Basis der Sichtung waren 2.031 versionierte Dateien. Neben der Quelltextsuche wurden die Django-Registrierungen nach `django.setup()` mit einer leeren SQLite-Datenbank ausgewertet. Messungen von Erreichbarkeit belegen nur die tatsächlich geprüften Zugänge. Externe Betreiberanpassungen lassen sich aus dem Repository allein nicht ausschließen.

| Prüffeld | Ergebnis und Entscheidung |
| --- | --- |
| Python, Models und Forms | Der [AST-Vergleich aus #712](launch-gap-analysis.md#bereinigungsplan-für-669) findet bei mindestens vier Anweisungen je Funktionskörper in Billing und Tests 9 → 0 exakt gleiche Gruppen. Erfasst wurden 284 → 286 Python-Dateien außerhalb der Migrationen. Semantisch ähnliche Teilstücke bleiben gesondert zu beurteilen. 7 Apps, 73 registrierte Modelle, davon 67 in Billing, und 27 im Django-Admin registrierte Modelle blieben gleich. `clean_<feld>` und `ModelAdmin.get_fields` sind Framework-Aufrufe. |
| Zugriffe und Optionen · 3 | Alle 202 Muster aus `billing.urls` ließen sich vor und nach der Änderung umkehren und auf dieselbe View und denselben Namen auflösen. 21 Namen ohne vollständig ausgeschriebenen Aufruf außerhalb der URL-Dateien wurden gesondert betrachtet. Beispiele sind zusammengesetzte Push- und Kiosknamen, `debug-ip` und `shift-delete`. `test_kiosk_companion_session_hardening.py` und `test_shifts.py` benutzen die beiden letzten Routen. Es entfällt kein Endpunkt. Die 13 Schalter in `feature_controls.FEATURE_LABELS` gehören zu Lagerkonfiguration, Zugriffen und Warteschlangen. |
| Dynamische Verbraucher | 12 Middleware-Einträge importiert, 19 Billing-Commands über Djangos Befehlsregister geladen. Die zwei privaten Demo-Module sind Hilfen. `BillingConfig.ready` lädt die Empfänger für PINs, aktives Lager und Belege. Vier Bibliotheken in `templatetags/` sind registriert. Die registrierte Filterfunktion `can_manage_meals` und die öffentliche Berechtigungshilfe `require_editor` bleiben trotz fehlender direkter Aufrufer als mögliche Erweiterungspunkte erhalten. Eine Änderung der IAM-Grenzen gehört zu #714. |
| Templates und Frontend · 9 | Der Django-Loader übersetzte 140 → 139 Vorlagen. Die Overrides `admin/index.html` und `admin/change_list.html` werden per Namenskonvention geladen. Djangos Finder fand alle 81 → 80 Dateien in `src/static`, darunter danach 19 JavaScript- und 28 CSS-Dateien. Die neun lokal aus CSS aufgelösten Dateiziele existieren. Klassen aus Skripten, Admin und bedingten Templates wurden nicht pauschal gelöscht. |
| PWA, Branding und [#673](https://github.com/Camptower/camptower/issues/673) | Das Redesign-Issue war beim Abgleich am 26.12.2026 geschlossen. Je Oberfläche sind 26 statische Cache-Ziele und die Offline-Seite vorhanden. Die Versionen Verwaltung 95, privat 93 und zentral 92 bleiben gleich. `app-v8.css`, die CampTower-Symbole, lokale Schriftarten und Lizenzdateien bleiben erhalten. Für alte Icon-URLs und `logo.jpg` ist die Nutzung durch frühere Installationen nicht abschließend verifizierbar. Der Standard verwendet `camptower-logo.svg` und CampTower-Icons. |
| Abhängigkeiten und Build | Die zwölf App-Pakete decken Django, DB-URL und PostgreSQL-Treiber, Gunicorn, WhiteNoise, Dateien, Berichte, Web Push, WebAuthn und geschützte Speicherung ab. Der Updater benötigt sein eigenes `cryptography` im separaten Image. Entwicklungswerkzeuge und pytest-Plugins werden auch über CLI und Plugin-Registrierung geladen. `uv pip check` prüfte 69 installierte Pakete ohne Konflikt. `npm ls --depth=0` und `check_playwright_image.py` bestätigen Playwright 1.66.0. Die Versions-PRs #821–#826 bleiben getrennt. |
| Playwright-Konfiguration · 8 | [`a7de998`](https://github.com/Camptower/camptower/commit/a7de998) verlagerte die Serverwahl aus der Konfiguration. Drei ungenutzte Variablen in `playwright.config.js` entfielen. Der exportierte Konfigurationswert blieb bei sieben Varianten mit und ohne CI, `PLAYWRIGHT_PORT`, `PLAYWRIGHT_BASE_URL` und `PLAYWRIGHT_USE_EXTERNAL_SERVER` identisch (`assert.deepStrictEqual`). Die letzten beiden Variablen hatten den Server schon zuvor nicht umgeschaltet. Der Port bleibt in den [Fixtures](../../tests/e2e/README.md) und im Startskript wirksam. |
| Betrieb und Dokumentation · 10 | Alle 126 Migrationsmodule, die Compose-Dienste, die Outboxen, optionale SSO-, Mail- und Push-Anbindungen sowie Updater und Altpfade bleiben erhalten. `CONTRIBUTING.md` verweist auf den vorhandenen Adapter. Entwicklungs- und Betriebsanleitung unterscheiden lokale Einrichtung, CI-Auswahl und Serverbetrieb. Die Rollen- und Tarifbeschreibungen berücksichtigen `Huebers`, Gruppenfaktor und Auszahlungen. |

Zur Gegenprobe für URL-Muster und Befehle im isolierten Checkout dienen folgende Schritte. Die Markerwerte laufen ausschließlich durch Djangos URL-Auflösung. Die Prüfung ruft keine View und keinen Verwaltungsbefehl auf.

```bash
PYTHONPATH=src DJANGO_SETTINGS_MODULE=config.settings DATABASE_URL=sqlite:///:memory: .venv/bin/python - <<'PY'
import django
django.setup()
from django.core.management import get_commands, load_command_class
from django.urls import resolve, reverse
from django.urls.converters import UUIDConverter
from billing.urls import urlpatterns

for pattern in urlpatterns:
    values = {}
    for name, converter in pattern.pattern.converters.items():
        raw = "00000000-0000-0000-0000-000000000001" if isinstance(converter, UUIDConverter) else "1"
        values[name] = converter.to_python(raw)
    match = resolve(reverse(pattern.name, kwargs=values))
    assert match.func is pattern.callback and match.url_name == pattern.name
print(len(urlpatterns), sum(bool(load_command_class(app, name))
                           for name, app in get_commands().items() if app == "billing"))
PY
```

## Testaufwand und fachliche Abdeckung

Die [Landkarte](../../tests/TEST_MAP.md#gemeinsame-vorbereitung-seit-669) ordnet die fünf Paare lokaler Testhilfen ihren zehn weiterhin unabhängigen Fällen zu (Paket 7). Bei einer Auszahlung unterscheiden sich die Erwartungen an gleiche und geänderte Wiederholungen. Bei der Partnerfreigabe unterscheiden sich Einladung und Annahme. Bei Mahlzeiten bleiben Buchung und Rücknahme sowie manuelle Sperre und versandte Bestellung getrennte Fälle. Die vier PostgreSQL-Tests behalten konkurrierende Verbindungen und die bisherigen Wartegrenzen.

Für beide Profiltypen sind die Erwartungen an Alter und Feldbereinigung gleich. Durch Parametrisierung meldet pytest das betroffene Modell einzeln. Diese Fälle brauchen weder Datenbankzugriff noch die vollständige Objektstruktur aus `factories.py`. Die angemeldete Gruppenrolle verwendet weiterhin `GroupFactory` und einen eigenen Client je Test. `UserFactory` setzt für andere Anmeldetests absichtlich ein Passwort. Der neue Aufbau nutzt hier gezielt Djangos `create_user(password=None)`. Eine geteilte Sitzung oder ein gemeinsamer Datenbestand würde Rechte, bestehende Buchungen und die Reihenfolge der Tests koppeln. Die Migrationstests ändern sogar das Schema und laufen deshalb weiterhin getrennt. Es entfällt kein fachlicher Test.

**Bestand bis `e131f2b` (Paket 1).** Der Vergleich von `pytest --collect-only -q` nach vollständiger Test-ID ergab 3.850 → 3.861 Fälle, davon unverändert 32 serielle Migrationsfälle. Alle alten IDs sind enthalten. Die elf neuen Fälle prüfen vier Modellvarianten, Einwilligung, drei Abrechnungsfälle, Konfiguration, Coverage und die Gruppenrolle. Die JSON-Listen von Playwright nach Datei, Testtitel, Engine und Tags sind identisch. Pro Engine sind es 210 Fälle, davon 89 mit `@cross-browser`. Dazu kommt der direkte Node-Test. Die Sammlung allein belegt keine Ausführung.

### Messung für Pakete 6 und 8

Basis und Änderung liefen auf demselben Linux-Rechner mit vier verfügbaren CPU-Kernen und 16 GiB Speicherlimit, Python 3.13.5, Django 6.1.4, pytest 9.2.0 und Playwright 1.66.0. Je Stand zuerst ein Aufwärmlauf, anschließend drei Paare in der Reihenfolge alt/neu, neu/alt, alt/neu. Jeweils frischer Prozess und eigene SQLite-Testdaten. Die drei Einzelwerte zeigen die Streuung. Verglichen werden die Mediane. Die eingesparten Sekunden gelten ausschließlich für die jeweilige Auswahl.

| Auswahl und Einheit | Vorher in Sekunden | Nachher in Sekunden | Median vorher → nachher | Differenz |
| --- | --- | --- | --- | --- |
| 24 Rollen- und Verwaltungsfälle, Wandzeit um `pytest.main` | 12,219 / 14,141 / 11,874 | 6,887 / 6,006 / 6,585 | 12,219 → 6,585 | −5,634 s |
| Dieselben Fälle, CPU-Zeit des Python-Prozesses | 12,193 / 14,086 / 11,837 | 6,872 / 5,995 / 6,564 | 12,193 → 6,564 | −5,629 s |
| 17 Chromium-Fälle mit Worker-Start, Playwright-Gesamtdauer | 53,202 / 53,139 / 53,118 | 46,983 / 45,326 / 45,362 | 53,139 → 45,362 | −7,777 s |
| Dieselben Fälle, Summe der einzelnen Testdauern | 37,850 / 38,104 / 37,492 | 31,597 / 29,958 / 29,770 | 37,850 → 29,958 | −7,892 s |

Die Wandzeit der Rollenfälle sank im Median um 46,1 %, die Gesamtdauer der Chromium-Auswahl um 14,6 %. Die beiden Zeitarten je Auswahl überlappen sich. Sie dürfen nicht addiert werden.

- **Rollen.** `logged_in_admin` erzeugt pro Test ein frisches Konto ohne verwendbares Passwort, weist die Gruppe zu und meldet das Konto über `force_login` an. 20 der 24 bisherigen Fälle verwenden diese Vorbereitung. In jedem Lauf fielen die Aufrufe von `PBKDF2PasswordHasher.encode` und die nachträglichen Passwort-Updates von je 26 auf 6. Gezählt wurden Aufrufe bzw. das Präfix des Updates in `CursorWrapper.execute`, ohne Parameter oder SQL zu speichern. Passwortprüfungen, Hasher-Konfiguration, privilegierte Rollen und negative Zugriffe bleiben getrennt. Der neue Fixture-Test läuft regulär mit und war allein für den Vergleich der alten 24 IDs ausgeklammert.
- **Browser.** `admin_mobile.spec.js` ersetzt zwölf Stellen mit `networkidle` durch URL-, Lade- und Schriftbereitschaft. Nach dem Speichern verwendet die Scrollbereich-Prüfung die bereits geladene Liste. Der Server verzeichnete pro Lauf 20 → 19 GETs der Teilnehmerliste, jeweils 17 Aufrufe von Setup und Django-Login sowie einen isolierten Datenbankstart. Der Neuladevorgang nach dem Formatwechsel, Fokus, Fehlerdiagnose, Geräte- und JavaScript-Varianten bleiben bestehen. Die Formulareinrichtung ist geteilt, die Sitzungen sind getrennt.
- **Fehlerprotokoll.** Im ersten geänderten Aufwärmlauf rief sich der neue Navigationshelfer selbst auf. Sieben Fälle bestanden und zehn scheiterten mit demselben Stacküberlauf. Nach Korrektur des Seitenaufrufs bestanden alle 17 in Chromium. Von 46 gezielten Fällen in Firefox und WebKit bestanden anschließend 45. Firefox konnte bei abgeschaltetem JavaScript die Schriftabfrage nicht abschließen. Dieser Fall wartet nun auf das native Laden, prüft die URL und behält die bisherigen Sichtbarkeits- und Navigationsprüfungen. Er bestand in allen drei Engines. Für die Tabelle gilt die abschließende Messreihe nach beiden Korrekturen. Der Zeitrahmen pro Test und die Fehlerfilter blieben unverändert.

Für die Wiederholung im jeweiligen Checkout mit gleicher Werkzeugauflösung und freiem lokalem Testport dienen folgende Befehle. Bei Playwright die JSON-Ausgabe pro Lauf separat speichern. `stats.duration` und die Summe von `results[].duration` sind Millisekunden. Für die Python-Zeitmessung dieselben Argumente an `pytest.main` übergeben und die Differenzen von `time.monotonic()` und `time.process_time()` bilden.

```bash
.venv/bin/python -m pytest -q --nomigrations tests/test_cost_center_management.py tests/test_tariff_management.py \
  -k 'not test_logged_in_admin_fixture_has_admin_role_and_no_usable_password' --junitxml=role.xml
npx playwright test tests/e2e/admin_mobile.spec.js tests/e2e/admin_accessibility.spec.js \
  --project=chromium --workers=1 --reporter=json
```

## Verifikation und Restrisiken

### Abfragen und Positionsbericht

Die vier [SQL-Messungen](launch-gap-analysis.md#lokale-gegenproben-und-abfragezahlen) blieben exakt gleich. Der Positionsbericht benötigte 5 / 5 Abfragen, der Finanzexport 21 / 21, die Sammelabrechnung mit Anwesenheit 11 und die Kiosk-Zusammenfassung 9. Kein neuer Index und kein zusätzlicher Cache. Diese kleinen Abfragebudgets messen keine gleichzeitige Last mehrerer Vereine.

Für `test_position_report_performance.py` gelten [Aufbau und Wiederholungsbefehl aus #712](launch-gap-analysis.md#positionsbericht-und-ressourcenbedarf). Fünf Messungen pro Variante und Größe, getrennte Messung der Python-Allokationen mit `tracemalloc`. Alle Zeitangaben sind Sekunden. Die Referenz im Test stammt von `faad22a`. Sie misst den historischen Algorithmus. Aus dem Abstand zur Referenz lässt sich kein Zeitgewinn von #669 ableiten.

| Backend | Positionen | Median Referenz | Median aktueller Stand | Maximum aktueller Stand | Speichermaximum aktuell in Bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| SQLite | 10.000 | 0,471 | 0,084 | 0,087 | 879.157 |
| SQLite | 50.000 | 1,638 | 0,412 | 0,478 | 1.176.225 |
| SQLite | 100.000 | 3,223 | 0,858 | 1,096 | 1.175.889 |
| PostgreSQL | 10.000 | 0,381 | 0,081 | 0,084 | 1.638.074 |
| PostgreSQL | 50.000 | 1,552 | 0,384 | 0,404 | 1.801.682 |
| PostgreSQL | 100.000 | 2,652 | 0,572 | 0,615 | 1.798.181 |

Beide 100.000er-Fälle halten die Budgets von 5 s Median und 128 MiB ein. Die lokalen JSON-Berichte nennen die Arbeitsstände auf `6d94c2f` und dem reinen Dokumentationscommit `6db07c4` jeweils mit `worktree_dirty=true`. Der SHA-256-Wert von `src/billing/services.py` ist in beiden Berichten `d8fbe9997e9902d2cf60c3738b0a3f9cdf715f9767cd33ecf596f3af2d1538a1`. Die frühere Messung auf GitHub verwendet einen anderen Rechner und dient nur zur Einordnung der Größenordnung.

### Testumgebungen bis `e131f2b`

**SQLite mit Coverage.** In beiden Läufen verteilten zwei xdist-Worker die Module per `--dist=loadfile`. Die Basis ergab 3.753 bestandene und 65 übersprungene Fälle in 963,94 s. Nach der Bereinigung bestanden 3.764, 65 wurden übersprungen (721,67 s). Beide Läufe meldeten 1.909 Warnungen. Je ein Gesamtlauf an unterschiedlichen Zeitpunkten, zusätzliche Tests und wechselnde Maschinenlast erlauben keine Zuordnung der gesamten Zeitdifferenz zum Cleanup. Für die Einsparungen gelten die gepaarten Messungen.

**Erster Gesamtlauf.** Die 32 seriellen SQLite-Migrationsfälle bestanden in 326,58 s. `npm run test:e2e -- --workers=1` benötigte einschließlich Prozessstart 4.230 s ohne Wiederholungen. Chromium und WebKit bestanden je 210 Fälle, Firefox 209. [`fliegerlager.spec.js`](../../tests/e2e/fliegerlager.spec.js) nahm die Emulation der Systemfarbpräferenz in Firefox damals ausdrücklich aus. Die lokale WebKit-Umgebung verwendete ergänzte Bibliotheken aus dem in der CI festgelegten Playwright-Image. Nach Prüfung des dynamischen Ladens entfiel nur die Host-Paketprüfung (`PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1`). WebKit selbst lief vollständig. Die verifizierten Anwendungsdateien blieben während dieses Durchlaufs unverändert.

Danach wurden die zusätzliche Coverage-Korrektur für Typangaben, die getesteten Voraussetzungen der PostgreSQL-Migrationsproben und die Entfernung der ungenutzten lokalen Variablen in der Playwright-Konfiguration übernommen. Die Anwendungslogik blieb unverändert. Die erneute Sammlung bestätigt dieselben 3.861 Python-IDs und 630 Browservarianten. Die unten ausgewiesene Abdeckung verwendet die korrigierten Regeln auf den Rohdaten des instrumentierten Laufs.

**Sammellauf vor der Erweiterung.** `PYTEST_WORKERS=2 npm run test:local` und anschließend `.venv/bin/python -m mypy src --warn-unreachable` bestanden. Für die Python-Zeiten ist die jeweilige pytest-Meldung maßgeblich. Die Browserzeit umfasst den Aufruf über npm. Der Sammellauf verwendet zwei Browser-Worker und keine Coverage-Instrumentierung. Die Zeiten der beiden Gesamtläufe sind deshalb nicht direkt vergleichbar.

| Prüfung | Resultat | Laufzeit |
| --- | --- | ---: |
| SQLite ohne Migrationsmodul | 3.764 bestanden, 65 übersprungen, 1.907 Warnungen | 675,62 s |
| SQLite-Migrationen, seriell | 32 bestanden | 330,20 s |
| Playwright, alle drei Engines | 210 Chromium, 209 Firefox und 210 WebKit bestanden. Derselbe Firefox-Fall wurde übersprungen. | 2.735 s |

**PostgreSQL 16.16.** Die isolierte Instanz war vor dem Lauf leer. Die [damalige CI-Auswahl](https://github.com/Camptower/camptower/blob/e131f2b7021daae1d48d65be03c059ac6bc1408f/.github/workflows/ci.yml) umfasste 71 Fälle in drei Modulen und sechs Fälle aus fünf expliziten Einwilligungs-IDs. 76 bestanden, ein Negativfall erfordert ein anderes Backend. Einschließlich Auszahlungen, Uploads, Einzel- und Familienabrechnung, Mahlzeiten, Tarifen, Kostenstellen sowie zusätzlicher Sperrtests für Betreiberregeln, Laufzeitlimits und Belegquote bestanden **274**, elf wurden übersprungen (145,95 s). Die zehn weiteren Skips betreffen SQLite-spezifische Betragsgrenzen. Die vier geänderten Synchronisationsfälle liefen erfolgreich auf PostgreSQL.

Die [Anleitung zur Wiederholung](#wiederholung) hält die erweiterte Auswahl fest. Sie enthält die 77 bisherigen CI-Fälle sowie die vier ergänzten Sperrtests des neuen CI-Jobs. Der parallele Auszahlungsfall ist dort bereits im ganzen Modul enthalten.

**Wiederholter Start.** In einer leeren PostgreSQL-Datenbank wurden die drei Django-Schritte aus [`app-entrypoint.sh`](../../docker/app-entrypoint.sh) zweimal ausgeführt. Nach `migrate --noinput`, `bootstrap_roles` und `collectstatic --noinput` blieben die 144 Migrationseinträge einschließlich der 126 Billing-Migrationen, alle drei Gruppen und ihre Berechtigungszuordnungen identisch. Beide Läufe sammelten 210 Dateien in einem isolierten Verzeichnis. Es entstanden keine Benutzer. `migrate --check` und der Systemcheck bestanden. Für [Compose](../../docker-compose.yml) und das [Deployment-Beispiel](../../deploy/docker-compose.example.yml) bestanden `docker compose config --quiet` und der Vergleich der neun Dienste mit der jeweiligen `.env.example` und allen Profilen. Dies prüft die Startbefehle und die Konfiguration separat vom Container-Build.

**Werkzeuge.** Ruff 0.17.8 einschließlich Formatprüfung, mypy 2.5.0 mit `--warn-unreachable` über 253 Quelldateien, Django-Systemcheck, `makemigrations --check --dry-run` und Migrationsmanifest bestanden. Alle Anwendungs- und Testskripte im geprüften JavaScript-Bestand bestanden `node --check`. Der direkte Test `node --test tests/requestFailureFilter.test.js` bestand. Die mypy-Hinweise zu untypisierten Funktionskörpern in `importers.py`, `admin.py` und `views.py` bleiben bestehen. Der Graphify-Graph und das Werkzeug waren im Checkout nicht verfügbar. Für die Referenzprüfung dienten Git, AST, Django und die Laufzeittests.

### Sonderfall alte Stornospalten auf PostgreSQL

[`0009_charge_soft_delete`](../../src/billing/migrations/0009_charge_soft_delete.py) legt `deleted_by` als Fremdschlüssel an. Im regulären Schema bis `0012_mealorder` fehlen vier Spalten aus einem früheren konkurrierenden Zweig. [#48](https://github.com/Camptower/camptower/pull/48) beschreibt die damalige Reparatur auf SQLite. Die aktuelle [Migration 0013](../../src/billing/migrations/0013_remove_legacy_charge_cancellation_columns.py) überträgt vorhandene Stornos und entfernt die Altspalten. Sie ist von der ebenfalls mit 0013 nummerierten Profilmigration zu unterscheiden.

Der bisherige Test in `test_migrations.py` scheiterte auf PostgreSQL bereits an der SQLite-Typangabe `datetime`. Mit Djangos Datumsfeldtyp und dem booleschen Standardwert `FALSE` erreichte er die eigentliche Migration. Dort blockierten ausstehende Fremdschlüsselprüfungen nach dem Umschreiben von `deleted_by_id` das nachfolgende `ALTER TABLE`. Zur Trennung von Testaufbau und tatsächlichem Upgrade dienten drei leere PostgreSQL-16.16-Datenbanken. Jeweils mit `MigrationExecutor` vorwärts bis `billing.0012_mealorder` migrieren und über dessen historische Modelle eine synthetische Buchung anlegen. Nur `billing.0013_remove_legacy_charge_cancellation_columns` als nächsten Schritt anfordern.

| Ausgangsfall | Beobachtung und Kontrolle |
| --- | --- |
| Reguläres Schema | Der Schritt wurde eingetragen. Der Betrag blieb unverändert. |
| Zusätzliche Spalten `cancellation_note`, `cancelled_at`, `cancelled_by_id`, `is_cancelled` mit gesetztem Storno, Benutzer und Audit-Eintrag | PostgreSQL meldete `pending trigger events`. Der atomare Abbruch ließ Altspalten, Stornodaten und Audit-Aktion `cancelled` intakt. Die Migration wurde nicht eingetragen. |
| Dieselben zusätzlichen Spalten und Werte, nur für diesen Schritt sofortige Prüfung | In einer eigenen `transaction.atomic()` vor dem Aufruf des Executors `SET CONSTRAINTS ALL IMMEDIATE` ausführen. Die Fremdschlüssel werden früher geprüft. Die Migration wurde eingetragen, Zeitstempel und Benutzer stimmten, die Audit-Aktion lautete `deleted` und die Altspalten entfielen. |

**Betriebsgrenze.** Der reguläre App-Start enthält diese Sonderbehandlung nicht. Bei noch offenem 0013-Schritt und Altspalten das automatische Upgrade anhalten. Nach [Sicherung und Wiederherstellungsprobe](../release-security.md#32-minimaler-sicherer-rollback-pfad) den Verlauf und die Behandlung der alten Notiz gesondert klären. Die Migration übernimmt den Freitext aus `cancellation_note` nicht. Vor einer Freigabe den einzelnen Schritt im isolierten Nachbau prüfen und Konten, Zeitstempel, Beträge sowie Audit abgleichen. Bereits eingetragene Schritte nicht wiederholen. Keine bestehende Datenbank wurde untersucht.

Der Regressionstest prüft die alte Spaltenkombination unter der genannten PostgreSQL-Voraussetzung und den regulären SQLite-Weg. Der Test für das aktuelle Schema und der für die Teilausprägung bleiben separat. Die [Manifestbildung](../../scripts/build_migration_manifest.py) erfasst Datei-Hashes. [`migration_compatibility`](../../deployment_agent.py) klassifiziert eine nachträgliche Änderung einer solchen Migration als `divergent`. Daher bleiben alle historischen Dateien unverändert. Für #713 ist vor einem Altimport festzustellen, ob diese Schemaabweichung existiert.

### Rückwärtsmigrationen der Kontowiederherstellung

Nach der Prüfung der Altspalten liefen alle 32 Migrationsfälle seriell auf PostgreSQL. 29 bestanden, einer setzt SQLite voraus, zwei scheiterten wegen ausstehender Trigger-Ereignisse. Anders als beim Vorwärtsfall betreffen beide Fehler den Rückweg mit vorhandenen Daten aus [#608](https://github.com/Camptower/camptower/pull/608).

- Der Rückweg von [0075](../../src/billing/migrations/0075_remove_pushsubscription_push_subscription_exactly_one_owner_and_more.py) auf 0074 entfernt Gerätezuordnungen von Begleitpersonen vor dem Wiederherstellen der früheren Eigentümerbedingung. Die Zuordnungen für Verwaltungsnutzer und Teilnehmende müssen erhalten bleiben.
- Der Rückweg von [0074](../../src/billing/migrations/0074_account_recovery.py) auf 0073 entfernt ausschließlich Wiederherstellungsbatches samt Zustellungen, bevor wieder die frühere Bedingung für Mailbatches gilt. Reguläre Nachrichten und Zustellungen müssen erhalten bleiben.

[`test_migrations.py`](../../tests/test_migrations.py) begrenzt die sofortige Fremdschlüsselprüfung auf diese zwei einzelnen Rückwärtsschritte und den Altstornofall. Sie gilt nur innerhalb der jeweiligen PostgreSQL-Transaktion. Der Test schaltet keine Prüfung ab. SQLite verwendet den bisherigen Transaktionsablauf. Diese Tests prüfen die beschriebenen Bedingungen für eine Wiederherstellungsprobe. Ein gewöhnlicher rückwärts gerichteter `migrate`-Aufruf erhält diese Behandlung nicht. Für einen betrieblichen Rückfall gilt das [Rollback-Verfahren](../release-security.md#32-minimaler-sicherer-rollback-pfad) mit Sicherung und abgestimmter Image-Version. Die beiden älteren Schemata können Teile des neueren Datenbestands nicht abbilden.

**Nachprüfung.** Die drei betroffenen Fälle bestanden auf PostgreSQL in 48,02 s. Auf SQLite bestanden dieselben Fälle und die zwei weiteren Altschemafälle in 44,45 s. Im anschließenden vollständigen PostgreSQL-Lauf mit `.venv/bin/python -m pytest -q -rs tests/test_migrations.py` bestanden **31 Fälle in 358,37 s**. Ein Test für Untercent-Beträge und übergroße Werte ist SQLite-spezifisch. Der reguläre CI-Job für PostgreSQL enthält diese zusätzlichen Migrationsprüfungen nicht.

### Vergleichbare Abdeckung

Die bisherigen Ausschlüsse in `pyproject.toml` konnten vollständige Funktionen aus der Auswertung entfernen. `pass` traf auch `password` und `user_passes_test`. Das Muster für drei Punkte erfasste Typangaben wie `tuple[str, ...]`. Im zweiten Schritt erscheinen auf der Basis 14 vorher vollständig ausgeblendete Funktionseinträge, darunter der Transaktionsschutz für Einwilligungen, die Kiosk-Middleware und die drei Konfigurationsleser. Die neuen Regeln treffen nur Zeilen, die außer Leerraum genau `pass` oder `...` enthalten. `test_coverage_configuration.py` prüft beide Platzhalter und die Erfassung des tatsächlich ausführbaren Codes.

Die ersten drei Zeilen werten dieselben Rohdaten von [#712](launch-gap-analysis.md#abdeckung-kritischer-pfade) aus. Im Checkout von `6d94c2f` stimmen alle 106 Quelldateien mit der gemessenen Basis überein. Nach Zuordnung der absoluten Pfade zum sauberen Basisverzeichnis reproduzierte die erste Korrektur jeden Dateieintrag einschließlich Zweiglisten exakt. Erst die letzten beiden Zeilen haben vergleichbare Regeln. Die zusätzlichen 940 Anweisungen und 354 Zweige auf der Basis zeigen, wie stark die bisherigen Ausschlüsse die Messung beeinflussten.

| Stand und Auswertung | Getroffene Anweisungen | Getroffene Zweige |
| --- | ---: | ---: |
| Basis mit ursprünglichen Ausschlüssen | 17.326/18.903 | 4.835/5.914 |
| Basis mit korrigiertem `pass` aus #712 | 17.970/19.616 | 5.046/6.166 |
| Basis mit beiden Korrekturen | 18.182/19.843 | 5.141/6.268 |
| Bereinigung mit beiden Korrekturen | 18.164/19.813 | 5.131/6.252 |

Damit stieg die Anweisungsabdeckung von 91,63 auf 91,68 %, die Zweigabdeckung von 82,02 auf 82,07 %. Es bleiben 1.649 statt 1.661 nicht getroffene Anweisungen und 1.121 statt 1.127 nicht getroffene Zweige. Die Zahl der ausgeführten Zeilen sinkt unter anderem durch das Entfernen mehrfach vorhandener Logik. Die folgende Auswahl enthält Module sowie Summen disjunkter Funktionskörper einschließlich ihrer neuen Helfer. Angegeben sind Treffer je Gesamtzahl.

| Stichprobe | Anweisungen vorher → nachher | Zweige vorher → nachher |
| --- | ---: | ---: |
| Einzel- und Sammelabrechnung inklusive Ergebnisaufbau | 35/36 → 33/34 | 7/8 → 7/8 |
| `clean` und `age_on` beider Profilmodelle samt Helfern | 17/18 → 14/14 | 11/12 → 6/6 |
| Drei bisherige Leser der Ersatzschlüssel → gemeinsamer Leser | 27/30 → 10/10 | 9/12 → 4/4 |
| `consent_requirements.py` | 95/97 → 97/97 | 38/40 → 38/40 |
| `auth.py` und `permissions.py` | 60/67 → 60/67 | 6/10 → 6/10 |
| `kiosk_access.py` und `kiosk_security.py` | 252/265 → 252/265 | 76/88 → 76/88 |
| Selbstregistrierung und Bestätigung in `views.py` | 52/64 → 52/64 | 17/22 → 17/22 |
| `create_credit_payout` und `restore_payment_from_audit_log` | 50/60 → 50/60 | 18/24 → 18/24 |
| `finance_export.py` und `kjfp_export.py` | 733/786 → 733/786 | 205/254 → 205/254 |

Die Fehlerbehandlung bei ungültigem Geburtsdatum in `consent_requirements.py` wird jetzt erreicht. In der Sammelabrechnung bleibt der Fall eines beim Nachladen nicht gefundenen Teilnehmers ungemessen. Die zwei Zweige in `permissions.require_editor` bleiben ungetroffen. Das ist eine Lücke dieses einzelnen Helfers. Rollenentscheidungen werden auch über die Dekoratoren und die geschützten Views geprüft. Vorher und nachher stimmten die Listen der fehlenden Zeilen und Zweige in beiden Exportmodulen sowie in Login, Rollen, Kiosk-Zugriff und Kiosk-Schutz überein.

Für eine Wiederholung beide Revisionen in getrennten leeren Checkouts mit denselben Abhängigkeitsversionen prüfen. Den Pfad zur korrigierten `pyproject.toml` in beiden Shells als `COVERAGE_RULES` angeben. Der Migrationslauf, PostgreSQL und Playwright liegen außerhalb dieser Messung.

```bash
.venv/bin/python -m pytest -n 2 --dist=loadfile --ignore=tests/test_migrations.py --durations=25 \
  --cov=billing --cov-report= -q
.venv/bin/python -m coverage json --rcfile="$COVERAGE_RULES" -o coverage-comparison.json
```

## Vollständiger Laufzeitvergleich

### Messvertrag

Der Ausgangsstand A ist Main nach #827 (`6d94c2f`). B ist der bereits grün geprüfte [erste Stand von #828](https://github.com/Camptower/camptower/actions/runs/51951394083) auf `e131f2b`. Dieser zweite Vergleich trennt die Laufzeitänderung der Testarchitektur von der vorausgegangenen fachlichen Bereinigung. Die Anwendung, die historischen Migrationen und die Abhängigkeiten sind zwischen B und C identisch.

Jeder Stand hat einen eigenen Git-Arbeitsbaum, eine lokale virtuelle Umgebung und die gesperrten npm-Abhängigkeiten. Alle Messungen liefen nacheinander auf demselben Linux-Rechner mit vier CPU-Kernen als Gruppenlimit und 16 GiB Speicherlimit. Python 3.13.5, Django 6.1.4, pytest 9.2.0, Playwright 1.66.0 und PostgreSQL 16.16 waren gleich. Zwei reguläre xdist-Worker, zwei lokale Browser-Worker, kein CI-Modus, keine Browserwiederholung und keine Auswahl nach geänderten Dateien. Frische Datenbanken und getrennte Ruff- und mypy-Caches je Lauf. Die Installation und die separate Coverage-Messung gehören bei keinem Stand zur gemessenen Zeit. Es gab keinen verworfenen Aufwärmlauf für die Gesamtmessung.

Für die **Gesamtdauer** zählt die monotone Zeit unmittelbar vor dem Start des ersten bis unmittelbar nach dem Ende des letzten Befehls. In der Spalte **Lokal** steht die Zeit um `npm run test:local` einschließlich Ruff, Django-Check, Teststart, Serveraufbau, Browsern und Aufräumen. Python, Migrationen und Browser sind **Bestandteile** dieser Spalte. Ihre Einzeldauern kommen aus dem Skript mit einer Auflösung von einer Sekunde. Parallel laufende Zeiten überschneiden sich. Weitere Checks sind mypy, Migrationsabgleich, Node- und Deployment-Tests. Die beiden Berichte laufen einzeln, ohne konkurrierende Tests. Alle Tabellenwerte sind Sekunden, sofern keine andere Einheit dasteht.

### Ergebnis der sechs vollständigen Läufe

**Das Ziel von Faktor 100 ist verfehlt.** Zwei vollständige Läufe je Stand erlauben keine Aussage über seltene Ausreißer. Im Median verkürzte sich die Gesamtzeit gegenüber Main um 913,2585 s (22,22 %, **1,2856×**). Gegenüber B waren es 957,1565 s (23,04 %, **1,2993×**). Der gesamte lokale Befehl und die ergänzenden Prüfungen sind in beiden Rechnungen enthalten. Der Geschwindigkeitsfaktor ist der Median der Ausgangszeiten geteilt durch den Median der Zeiten auf C. Bei zwei Werten ist der Median das arithmetische Mittel. Die Tabellen nennen gemessene Zeiten in Sekunden. Zeitanteile paralleler Prozesse lassen sich nicht addieren.

C entspricht dem geprüften Baum [`778cbf0`](https://github.com/Camptower/camptower/commit/778cbf08c95d2af10100a6e45d3a507866b47b81) mit der Git-Baum-ID `a3720226a813b1b02b04a8f3a8a0d740d8b99059`. Für die Messung lag genau dieser Baum in einem gesonderten Index auf `e131f2b`. Bei C nennt der Benchmark B als `base_commit` und alle 43 vorgemerkten Dateien in `working_tree_status`. Das Feld `worktree_dirty=false` erfasst mit `git diff --quiet` nur Abweichungen zwischen Verzeichnis und Index. Es belegt keine Identität mit B. Maßgeblich sind der separat geprüfte Indexbaum, dessen unveränderte Dateien vor und nach den Messungen und die Identität mit dem veröffentlichten Commit. Der [Merge von #828](https://github.com/Camptower/camptower/commit/67d08eb5d9eb7b90c640a05003ca3d144d5658e8) hat denselben Dateibaum. Der Nachtrag ergänzt nur die Messwerte und deren Einordnung.

**Einzelwerte in Ausführungsreihenfolge**

| Lauf | Lokal | Python | Migrationen | Browser | Weitere Checks | PG | Bericht SQLite | Bericht PG | Gesamt |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | 3790,859 | 714 | 325 | 2749 | 13,390 | 146,229 | 91,077 | 79,537 | 4121,110 |
| B1 | 3873,218 | 688 | 331 | 2851 | 14,106 | 142,631 | 89,096 | 81,187 | 4200,257 |
| C1 | 2960,995 | 853 | 708 | 2959 | 13,711 | 103,785 | 88,725 | 83,250 | 3250,494 |
| C2 | 2875,364 | 790 | 659 | 2873 | 13,107 | 99,657 | 81,701 | 74,714 | 3144,560 |
| B2 | 3762,347 | 667 | 333 | 2760 | 15,662 | 146,159 | 97,999 | 86,911 | 4109,110 |
| A2 | 3777,288 | 700 | 317 | 2758 | 12,888 | 143,589 | 86,372 | 80,290 | 4100,461 |

**Median und Spanne vom kleinsten bis zum größten Wert**

| Stand | Gesamt | Lokal | Python | Migrationen | Browser | PG |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 4110,7855 (4100,461–4121,11) | 3784,0735 (3777,288–3790,859) | 707 (700–714) | 321 (317–325) | 2753,5 (2749–2758) | 144,909 (143,589–146,229) |
| B | 4154,6835 (4109,11–4200,257) | 3817,7825 (3762,347–3873,218) | 677,5 (667–688) | 332 (331–333) | 2805,5 (2760–2851) | 144,395 (142,631–146,159) |
| C | 3197,527 (3144,56–3250,494) | 2918,1795 (2875,364–2960,995) | 821,5 (790–853) | 683,5 (659–708) | 2916 (2873–2959) | 101,721 (99,657–103,785) |

Die verkürzte Gesamtzeit auf C ist vor allem auf die Überlappung der drei lokalen Testphasen zurückzuführen. Sie teilen sich die Rechenleistung und dauern einzeln teilweise länger. Die Browserphase beanspruchte im Median 2916 s gegenüber 2805,5 s auf B. Die seriellen Migrationen dauerten unter dieser Last 683,5 s statt 332 s. Der ganze lokale Befehl beschleunigte sich gegenüber A um den Faktor 1,297 und gegenüber B um 1,308. Die summierte CPU-Zeit der gesamten Kontrollgruppe im Messfenster betrug im Median 10566,3 / 10697,0 / 10402,0 s für A / B / C. Darin kann weitere Rechnerlast enthalten sein. Eine kürzere Wandzeit bedeutet keine gleich hohe Einsparung an Rechenarbeit.

**Abbruch der dritten Runde auf B.** Am 27.12.2026 endete der zusätzliche Versuch B3 nach 4177,014 s mit Status 1. Nach den beiden bestandenen Python-Stufen und 45 Browserfehlern wurde der lokale Playwright-Prozess geordnet abgebrochen, weil weitere Testserver zurückblieben. In 32 Fällen überschritt der Start von `djangoServer` das Limit von 30 s, in 13 Fällen die Testausführung. Betroffen waren ein Chromium- und 44 Firefox-Fälle. 327 Fälle bestanden, zwei wurden unterbrochen, eine bekannte Firefox-Ausnahme wurde protokolliert und 255 Fälle waren noch nicht gelaufen. Die acht ergänzenden Stufen starteten nicht. Der Abbruch erfolgte nach dem Merge von #828. Es gibt für B3 keine Gesamtdauer.

Die 45 IDs bestanden in B1 und B2. Bereits die ersten 200 Chromium-Fälle vor dem ersten Fehler benötigten im Median des paarweisen Zeitverhältnisses 1,95× so lange wie in B2. Zum Vergleich betrug dasselbe Verhältnis B2 zu B1 0,93×. Über alle 327 bestandenen Fälle betrug das Verhältnis B3 zu B2 im Median 2,01. In einer anschließenden Gegenprobe auf B liefen die 144 Migrationen mit einer leeren Datenbank in 16,585 s und mit zwei gleichzeitig eingerichteten Datenbanken in 21,905 s. Linux meldete während dieser Proben 5,425 % bzw. 14,415 % `steal` über alle virtuellen CPUs. Das zeigt, dass der Host den virtuellen CPUs zeitweise Rechenzeit entzog. Im abgebrochenen Versuch selbst wurde dieser Wert nicht erhoben. Die genaue Ursache ist daher nicht belegt.

In einer gezielten Diagnose der 45 Fälle mit den üblichen zwei Workern trat das Zeitlimit bei der Servereinrichtung erneut auf. Diese Gegenprobe stoppte beim ersten Fehler (68,445 s, 25,977 % `steal`). Auf demselben Stand bestanden seriell alle 45 Fälle ohne Wiederholung in 883,785 s. Der erste Abgleich der Laufzeitlimits mit der Playwright-Sammlung schlug nach dem erfolgreichen Browserlauf fehl. Zwei Tests setzen ihr Limit erst im Testkörper auf 90 s (`test.setTimeout(90_000)` im Layout- und Barrierefreiheitstest für Kiosk und Auslagen und `test.slow()` im KJFP-Export). Der Abgleich mit den ursprünglichen Quellen bestätigt diese beiden sowie 43 weitere Limits von 30 s. Alle 45 Fälle bestanden auch in sämtlichen vollständigen Vergleichsläufen.

Weitere Gegenproben mit zwei parallelen Migrationen auf frischen Datenbanken ergaben 22,062 / 28,740 / 23,353 / 21,623 s allein für diesen Teil des Serverstarts. Das Limit von 30 s umfasst zusätzlich den fachlichen Datenaufbau und den Serverstart. Unter diesen Bedingungen liegt keine dritte vollständige Vergleichsrunde vor. Gemäß Messplan stoppte die Serie vor A3 und C3. Weder der Abbruch noch die seriellen Diagnosezeiten gehen in die Mediane ein. Limits, Workerzahlen und Assertions der Vergleichsläufe blieben unverändert.

Bei einer weiteren Gegenprobe mit zwei parallelen Starts über das [Startskript auf B](https://github.com/Camptower/camptower/blob/e131f2b7021daae1d48d65be03c059ac6bc1408f/scripts/start-e2e.sh) antworteten die Server ohne gleichzeitigen Browserverkehr nach 26,382 und 26,153 s. Direkt danach trat beim erneuten Aufruf der 45 Fälle mit zwei Workern wieder dasselbe Zeitlimit beim Serveraufbau auf (67,141 s bis zum Abbruch, 23,410 % `steal`). Beide Diagnoseversuche mit zwei Workern endeten mit einem bestandenen, einem fehlgeschlagenen und einem unterbrochenen Fall. 42 weitere Fälle liefen nach dem ersten Fehler jeweils nicht mehr. Die Startprobe allein belegt keine ausreichende Kapazität unter Browserlast.

**Offenes Risiko beim Serverstart.** In [`djangoServer`](../../tests/e2e/fixtures.js) stehen Prozessende und Dateibereinigung hinter dem Warten auf die Serverbereitschaft und der Testausführung. Nach dem Abbruch auf B liefen noch fünf eigene lokale Testserver. Sie wurden gezielt beendet. Auch C braucht für einen Fehler vor Erreichen der Bereinigung eine gesondert geprüfte Absicherung. Dafür Startfehler, frühzeitigen Abbruch und einen zweiten Start mit denselben Ports testen. Der Bericht ändert keine Testinfrastruktur.

**Nachweis je Wiederholung**

| Stand | Regulär SQLite bestanden / ausgenommen | SQLite-Migrationen | PG bestanden / ausgenommen | Python-IDs mit Erfolg | Chromium / Firefox / WebKit bestanden |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 3.753 / 65 | 32 | 270 / 11 | 3.850 | 210 / 209 / 210 |
| B | 3.764 / 65 | 32 | 274 / 11 | 3.861 | 210 / 209 / 210 |
| C | 3.789 / 65 | 32 | 274 / 11 | 3.886 | 210 / 210 / 210 |

Die 65 Ausnahmen in den regulären SQLite-Protokollen bestehen aus 64 PostgreSQL-Fällen und dem separat auf beiden Datenbanken ausgeführten Positionsbericht. Die elf Ausnahmen im erweiterten PostgreSQL-Lauf betreffen zehn SQLite-Betragsgrenzen und die Ablehnung eines lokalen Backends durch den Staging-Seed. Jede dieser IDs bestand auf ihrem vorgesehenen Backend. Es gab keinen neu übersprungenen Fall, keine ungetestete Python-ID und auf C keinen Browser-Skip. Bei A und B war die Firefox-Farbprüfung je einmal ausgenommen. Die neun direkten Node-Untertests bestanden in jedem Lauf.

Alle ursprünglichen Python-IDs aus A und alle IDs aus B sind Teil von C. Zusätzlich zu B enthält C 13 Fälle für den lokalen Ablauf, sechs für die Serverdaten und -pfade, fünf für die Factories und den Kiosk sowie einen für die PostgreSQL-Auswahl. Die 210 Fälle je Browser einschließlich jeweils 89 markierter Fälle behalten ihre Titel, Tags, Zeitlimits und Wiederholungsregeln. Die Auswahl je Stand blieb zwischen den Wiederholungen stabil. C enthält zusätzliche Prüfungen. Die Laufzeitberechnung kürzt dafür keine Zeit heraus. Verglichen wurden sowohl die Sammlung als auch die Ergebnisse je ID.

<details>
<summary>Prüfsummen der vollständigen Testlisten</summary>

Für Python zählt jede gesammelte pytest-ID genau einmal mit relativem Pfad ab `tests/` einschließlich Parametern. Die PostgreSQL-Spalte umfasst die IDs des erweiterten Laufs einschließlich der dort ausgenommenen SQLite-Fälle. Für Playwright verwenden wir aus dem Listenreporter je Variante die Zeichenfolge `Engine|Datei|Titel`. Die Datei ist relativ zu `tests/e2e/`. Der Titel enthält die Gruppennamen mit ` › ` als Trenner und die Tags. Ort im Quelltext und Dauer entfallen. Je Liste gilt `sha256(("\n".join(sorted(ids)) + "\n").encode("utf-8")).hexdigest()`. Die Prüfsummen kontrollieren die Auswahl. Die Prüfung der Ergebnisse und Assertions erfolgt zusätzlich.

| Stand | Python | PostgreSQL |
| --- | --- | --- |
| A | `51122a394a5cb24e439906fdca6a7e2577b86ae7840a9d6cbd1212130a3a834f` | `c6b040c7acc8ea056ead1f7761bc256e41fcffe8483d64bcd3bf2c9f8ea8b039` |
| B | `0d5837ccaa0ecef22d2c008a23cb3e90268e85f545c1596fb057cf0a5ee621e5` | `454c2582d0155425cd76c7aff4ab44be521de0e0ebbc4f9845a791a9e7c07013` |
| C | `1b32eab5d0bee37d7da48764e8ae4110929c5dfdb65bf20f1b09863ba5125c22` | `454c2582d0155425cd76c7aff4ab44be521de0e0ebbc4f9845a791a9e7c07013` |

Die Liste aller 630 Browservarianten hat in allen sechs Läufen die Prüfsumme `8951c8d755c6723d421a3fa8bdfade1799f98564c13587bcf224635c6eede742`.

</details>

**Grenzen der Beschleunigung**

| Stand | Nur Referenz | Zeitstichproben zusammen | SQLite 100.000 | PG 100.000 | Spitze bei 100.000 in MiB, SQLite / PG |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 42,932 (42,462–43,402) | 53,010 (52,135–53,885) | 0,634 (0,624–0,644) | 0,508 (0,500–0,516) | 1,12 / 1,71 |
| B | 45,721 (42,767–48,675) | 56,478 (52,698–60,258) | 0,705 (0,644–0,766) | 0,523 (0,467–0,580) | 1,12 / 1,71 |
| C | 41,445 (39,734–43,156) | 51,095 (48,872–53,317) | 0,642 (0,600–0,684) | 0,491 (0,446–0,536) | 1,12 / 1,71 |

Die Zielzeit aus A beträgt 41,108 s. Schon die isolierten Zeitstichproben für den Positionsbericht auf C beanspruchten zwischen 48,872 und 53,317 s. Darin stecken 60 Messungen mit zwei Implementierungen, drei Größen, fünf Wiederholungen und zwei Datenbanken. Die Referenzspalte ist darin enthalten. Datenaufbau, Aufwärmen, Ergebnisgleichheit und Speichermessung kommen hinzu. Die Spalten für 100.000 Positionen zeigen die Mediane der optimierten Implementierung je Wiederholung als Median und Spanne über die zwei Läufe. Die Speicherwerte sind die höchsten beobachteten Spitzen der optimierten Berechnung. Die Grenzwerte von 5 s und 128 MiB blieben eingehalten.

Auch ohne die zusätzlichen Prüfungen dürfte `npm run test:local` für 100× gegenüber A nur 37,841 s dauern.

Auch eine Verteilung ganzer Tests auf getrennte Rechner hätte bei den beobachteten Einzeldauern die Zielzeit überschritten. Der unveränderte [Benchmark des Positionsberichts](../../tests/test_position_report_performance.py) benötigte auf C allein im Testkörper laut pytest (`--durations=0`, Phase `call`) **70,55 bis 76,89 s auf SQLite** und **62,70 bis 70,15 s auf PostgreSQL**. Diese Zeiten enthalten die Messstichproben und sind bereits in der Gesamtdauer enthalten. Selbst die parallele Ausführung beider Datenbanken auf je einem eigenen Rechner würde einen dieser Tests vollständig abwarten müssen.

Die 630 gerundeten Einzeldauern der Browserfälle auf C ergeben je Durchlauf in Summe 5530,761 bis 5689,213 s. Bei 100 gleichzeitig arbeitenden Prozessen, konstanten Einzeldauern, perfekter Aufteilung und kostenlosem Start blieben rechnerisch 55,31 bis 56,89 s allein für diese Fälle. Die vier bewusst [seriellen Ersteinrichtungen](../../tests/e2e/camp_list_and_create.spec.js) benötigen bereits für die jeweils langsamste Engine zusammen 48,9 bis 49,7 s. Ein solcher Verbund wurde nicht betrieben. Die [Kontrollversuche](#welche-alternativen-wurden-geprüft) zeigen die Kosten leerer Kontexte und die Sättigung dieses Rechners. Keine dieser Modellrechnungen belegt eine allgemeine Geschwindigkeitsgrenze. Geteilte Sitzungen, unterdrückte Prüfungen, verkürzte Datenmengen oder gespeicherte Ergebnisse hätten den Testvertrag verändert.

### Wiederholung

1. Jeden Stand mit denselben installierten Abhängigkeiten und Engines bereitstellen. Leere synthetische PostgreSQL-16-Instanz mit der für die Staging-Tests erwarteten Datenbank `camptower_staging` nur auf Loopback. Die Verbindungs-URL privat als `TEST_PG_URL` für die beiden betroffenen Aufrufe bereitstellen. Vor und nach jedem Lauf auf leeres öffentliches Schema und fehlende Testdatenbanken prüfen.
2. Ohne `.env`, voreingestellte `DATABASE_URL`, externe Server, Demo-Seed und CI-Variablen starten. Freie lokale Ports, schreibbares privates Verzeichnis pro Lauf und neue Testprozesse verwenden. Die installierten Browser und die [lokale WebKit-Bibliotheksumgebung](#testumgebungen-bis-e131f2b) sind bei allen Ständen identisch. Bei diesen sechs Läufen entfiel ebenfalls nur die Host-Paketprüfung nach Prüfung der Bibliotheken. Die Reihenfolge des Versuchsplans ist A1, B1, C1, dann C2, B2, A2 und anschließend B3, A3, C3. Nach einem Fehler die Reihe anhalten und den unvollständigen Versuch separat dokumentieren.
3. Die folgenden Befehle in dieser Reihenfolge ausführen. `PG_TESTS` bleibt auf allen drei Ständen gleich, `OUT` ein neues privates Verzeichnis außerhalb des Arbeitsbaums. Die Zuordnung der Test-IDs und Statuswerte je Stufe getrennt auswerten. Ein Fehler schließt einen erfolgreichen Lauf aus.

```bash
set -eu
: "${OUT:?Neues privates Ausgabeverzeichnis angeben}"
: "${TEST_PG_URL:?Leere isolierte PostgreSQL-Testinstanz angeben}"
PG_TESTS=(
  tests/test_security_concurrency.py
  tests/test_seed_staging_demo.py
  tests/test_extend_staging_demo.py
  tests/test_consent_guardian_access.py::test_issue_stores_only_scoped_digests_and_link_or_code_consumes_same_ticket
  tests/test_consent_guardian_delivery.py::test_admin_send_delivers_neutral_link_and_code_without_persisting_plaintext
  tests/test_consent_guardian_delivery.py::test_admin_can_revoke_invitation_but_foreign_camp_cannot
  tests/test_consent_guardian_submissions.py::test_guardian_portal_submission_is_pending_and_records_verified_contact_not_child_self
  tests/test_consent_guardians.py::test_admin_can_revoke_contact_and_foreign_camp_contacts_are_hidden
  tests/test_operator_policy.py::test_postgres_concurrent_policy_writes_only_one_winner
  tests/test_receipt_quota.py::test_one_remaining_request_slot_is_reserved_once
  tests/test_runtime_limits.py::test_concurrent_updates_from_same_revision_only_append_one_row
  tests/test_credit_payout.py
  tests/test_consent_uploads.py
  tests/test_settlements.py
  tests/test_family_billing.py
  tests/test_meal_booking_overrides.py
  tests/test_cost_center_management.py
  tests/test_tariff_management.py
)
export PYTEST_WORKERS=2 PLAYWRIGHT_PORT=15160
export PYTEST_ADDOPTS='-v --durations=0 -rs'
export MYPY_CACHE_DIR="$OUT/mypy-cache" RUFF_CACHE_DIR="$OUT/ruff-cache"
npm run test:local
.venv/bin/python -m mypy src --warn-unreachable
.venv/bin/python src/manage.py makemigrations --dry-run --check
node --test tests/requestFailureFilter.test.js
.venv/bin/python scripts/ci/test_deploy_staging.py
.venv/bin/python scripts/ci/test_image_revision.py
DATABASE_URL="$TEST_PG_URL" .venv/bin/python -m pytest "${PG_TESTS[@]}" --junitxml="$OUT/pg.xml"
for backend in sqlite postgresql; do
    db=sqlite:///:memory:
    if [[ $backend == postgresql ]]; then db=$TEST_PG_URL; fi
    DATABASE_URL="$db" POSITION_REPORT_PERFORMANCE=1 POSITION_REPORT_BENCHMARK_JSON="$OUT/$backend.json" \
      .venv/bin/python -m pytest tests/test_position_report_performance.py -m position_report_performance
done
```

Die Sammlung `.venv/bin/python -m pytest --collect-only -q` ergibt die Sollmenge aus Datei, Testname und Parametervariante. Die regulären SQLite-IDs und die 32 Migrations-IDs müssen disjunkt sein und zusammen exakt dieser Menge entsprechen. Die Vereinigung der **bestandenen** IDs aus regulärem Lauf, Migrationen, PostgreSQL und explizitem Benchmark muss ebenfalls die gesamte Sollmenge ergeben. Der Browserabgleich verwendet Engine, relative Spezifikationsdatei, vollständigen Titel und Tags. Eine fehlende Variante oder ein Wechsel von bestanden auf übersprungen wäre ein Fehler. Die neun Untertests der Node-Datei und die beiden Deployment-Testprogramme werden zusätzlich über den jeweiligen Prozessstatus und ihre Zusammenfassungen geprüft.

### Geänderte Testverträge

- **Rollen und Audit.** Die Aufrufe in `test_admin_audit_db_integrity.py`, `test_admin_redesign.py`, `test_admin_shift_assignments.py`, `test_booking_audit.py`, `test_consent_review.py`, `test_credit_payout.py`, `test_custom_cost_centers.py`, `test_dashboard_ui.py`, `test_exporters.py`, `test_family_billing.py`, `test_finance_export.py`, `test_kjfp_export.py`, `test_meal_overview.py`, `test_payment_audit.py`, `test_settlement_runs.py`, `test_settlements.py` und `test_view_permissions.py` benötigen an 316 Stellen ausschließlich eine Rolle oder eine Identität für das Protokoll. Die Factory erzeugt je Konto einen eigenen unbenutzbaren Kennwortwert. Gruppen, Rechte, Sitzungsprüfung und alle Aufrufe von `force_login` bleiben erhalten. Nach Rückbenennung der beiden neuen Factories und Sortieren der Factory-Importe sind die Python-Syntaxbäume der 17 Module identisch mit B, einschließlich 430 Testfunktionen und 1.875 `assert`-Anweisungen. Konten für Kennwortänderungen, Anmeldung, Passkeys und Wiederherstellung behalten die echte Kennworteinrichtung.
- **Vorab autorisierter Kiosk.** `kiosk_client` setzt bereits im Ausgangsstand vor jeder Anfrage absichtlich einen gültigen Lager-Cookie. Für den ersten neuen Zugang dieses Clients erzeugt die Fixture den Hash der festen synthetischen Test-PIN einmal je pytest-Prozess mit `CampKioskAccess.set_pin`. In jedem Test entstehen ein eigener Datenbankeintrag, eine eigene Generation und neue signierte Cookies. Das spart die vorherige zweite Schreiboperation. Bestehende Zugangsdaten bleiben erhalten. Bei einem zweiten Lager im selben Test oder einer Rotation wird erneut mit eigenem Salt gehasht. Tests der Zugangssperre verwenden weiter den nicht vorab autorisierten Client. Es gibt keinen Wechsel des produktiven Hashers und keine gespeicherten Prüfergebnisse.
- **Historische Schemata.** Direkt nach der Preisförderung bzw. dem Kiosk-Audit sah ein nachgeschalteter Test 111 bzw. 74 ausstehende Migrationen. Eine Probe mit dem echten `MigrationExecutor` vor dem folgenden Fall `test_legacy_charge_cleanup_is_a_noop_for_current_schema` machte beide Reihenfolgefehler sichtbar. Nach dem Aufräumen waren es jeweils null. `restore_current_schema` stellt für diese Fälle sowie Jugendgruppe und Dienstzuordnung den aktuellen Stand auch nach einem Assertionsfehler vor der Datenbankbereinigung wieder her. Sämtliche Rückwege, Vorwärtsoperationen, historischen Daten, Constraints und Datenprüfungen laufen weiterhin gegen die jeweilige Datenbank.
- **Zeitplanung.** Ab zwei regulären Workern führt `test-local.sh` den intern seriellen Migrationslauf neben den übrigen Python-Tests aus. Er verwendet eine eigene SQLite-Datenbank im Arbeitsspeicher und einen eigenen pytest-Cache. Bei mindestens zwei zusätzlichen CPUs gemäß `os.availableParallelism()` starten auch die beiden Playwright-Worker gleichzeitig. Eine konfigurierte Datenbank, eine `.env`, abweichende Django-Einstellungen oder weniger als zwei Worker aktivieren die bisherige Reihenfolge. `test_local_test_script.py` prüft beide Ablaufvarianten und die Auswertung von bis zu drei gleichzeitigen Fehlern. Im Abbruchversuch erhielten alle drei Prozessgruppen das Signal und der Runner endete mit Status 143.
- **Leere Browserdatenbank.** Einmal je Aufruf entsteht die Vorlage durch vollständige Migration. Die geprüfte SQLite-Kopie jedes Workers und jedes isolierten Ersteinrichtungsfalls erhält erneut `migrate --noinput` und eine eigene minimale Einrichtung. Im Vergleich mit einer frisch migrierten Datenbank stimmten 298 Tabellen-, Index- und Triggerdefinitionen, 144 Migrationseinträge, alle 284 Berechtigungseinträge und die leere Gruppenliste überein. Kein Konto, Lager, Teilnehmer, Zugang oder Sitzungseintrag war vorhanden. Die Fremdschlüsselprüfung blieb leer. Ein Schemaeingriff in einer Kopie ließ die Vorlage unverändert. Einzelprobe in Sekunden mit 12,647 für das einmalige Erzeugen, 12,350 für eine unabhängige leere Migration und 1,465 bzw. 1,315 für Kopie samt erneutem Migrationsaufruf. Die Vorlage ist ausschließlich für Playwright bestimmt. `server_settings.py` trennt auch Medien und Backups je Server. Der Test mit drei echten Django-Dateiablagen speicherte denselben Dateinamen dreimal ohne fremden Lesezugriff. Nach dem Aufräumen waren alle drei Verzeichnisse entfernt. Der anschließende Lauf der vier Ersteinrichtungen und des KJFP-Exports bestand alle 15 Browserfälle ohne Wiederholung. Der gesamte Migrationstest bleibt davon unabhängig.
- **Browserinteraktion.** Nach der Weiterleitung von `/setup/` verwendet `setupFirstAdmin` das bereits geladene Formular. Nur der erfolgreiche Erstzugriff auf das gemeinsame Testkonto wird je Worker vermerkt. Neue Browserkontexte, echte Anmelde-POSTs, Setup-Token und Rollenwechsel bleiben getrennt. Nach Abmeldung oder Fehlversuch öffnet `loginAsAdmin` weiter die Anmeldeseite. KJFP und Kiosk warten auf die konkrete Zielseite, Schriftarten und sichtbare Inhalte. Die frühere Ausnahme für die Firefox-Farbpräferenz entfällt nach einer echten Probe mit Hell–Dunkel–Hell. Eine zusätzliche Assertion überprüft die emulierte Systemeinstellung. Alle bisherigen `expect`-Zeilen, Browser, Tags, Zeitlimits und Fehlerprüfungen in den drei geänderten Spezifikationen bleiben erhalten.
- **CI.** Die Abdeckung der PostgreSQL-Fälle wurde mit den unter SQLite ausgelassenen IDs abgeglichen. Der vorhandene Job prüft jetzt zusätzlich gleichzeitige Auszahlungen, konkurrierende Betreiberregeln, Belegquoten und Laufzeitlimits. Der neue Vertrag in `test_actions_workflows.py` scheiterte mit der früheren Auswahl. Mit allen bisherigen Staging-, Sperr- und Einwilligungsfällen und den vier neuen IDs besteht er.

### Abdeckung und separate Datenbankproben

Der instrumentierte reguläre SQLite-Lauf auf C mit zwei xdist-Workern meldete 3.789 bestandene Fälle, 65 backend- oder benchmarkabhängige Ausnahmen und 1.910 Warnungen in 555,45 s. Der im [ersten Vergleich](#vergleichbare-abdeckung) angegebene Messumfang bleibt gleich. Mit coverage.py 7.18.0 und identischen Regeln ergaben B und C jeweils **18.164 von 19.813 Anweisungen** sowie **5.131 von 6.252 Zweigen** bei 16 ausgeschlossenen Zeilen. In jeder der 107 Dateien stimmen die Listen der ausgeführten, fehlenden und ausgeschlossenen Zeilen sowie der ausgeführten und fehlenden Zweige exakt überein. Das ist eine Messung des Python-Pakets `billing`. Browser-, Migrations- und Datenbankverträge werden separat geprüft.

In einem zusätzlichen, separat gemessenen Lauf auf PostgreSQL 16.16 bestanden 31 Migrationstests in 353,00 s. Der einzige dort übersprungene Fall prüft die Speicherung unterhalb der Cent-Grenze speziell in SQLite. Er ist im vollständigen SQLite-Migrationslauf enthalten. Die [Voraussetzungen alter Stornospalten](#sonderfall-alte-stornospalten-auf-postgresql) und der [Rückwege bei der Kontowiederherstellung](#rückwärtsmigrationen-der-kontowiederherstellung) bleiben unverändert.

### Welche Alternativen wurden geprüft?

**Gleichzeitige Python- und Browserläufe.** Zwei xdist-Worker führten die 297 Fälle in `test_account_recovery.py`, `test_account_recovery_workers.py`, `test_auth.py`, `test_login_email_change.py` und `test_notifications.py` aus. Die 32 SQLite-Migrationstests liefen in einem eigenen Prozess. Bei gleichzeitigem Start der 45 unten beschriebenen Browserfälle dauerte die Auswahl 537,188 s. Beim Browserstart nach den beiden Python-Prozessen dauerte sie 813,202 s. Alle 374 Fälle bestanden in beiden Varianten ohne Auslassungen oder Wiederholungen. Die Wandzeit sank in dieser Probe um 33,9 %. Die einzelnen Browserläufe dauerten unter dieser Last länger (483,947 statt 386,314 s). Die CPU-Zeit der gesamten Prozessgruppe stieg von rund 1.853 auf 1.925 s. Das begründet die Kapazitätsprüfung vor dem überlappenden Start.

**Parallelität im Browser.** Dieselben 15 Szenarien je Engine liefen mit echten Django-Servern und allen drei Browsern. Enthalten sind vier isolierte Lagereinrichtungen, der KJFP-Export und zehn Abläufe in `fliegerlager.spec.js`, darunter Abrechnung, Berechtigungen, Frühstück, Kiosk, Layout und Farbpräferenz. Jede Variante lief einmal mit frischen Daten. Der lokale Standard bleibt bei zwei Workern.

| Worker | Bestanden | Timeout | Wandzeit | Median je Fall | Längster erfolgreicher Fall mit 30-s-Limit |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 45 | 0 | 378,612 | 14,225 | 19,257 |
| 3 | 45 | 0 | 354,602 | 18,599 | 28,788 |
| 4 | 39 | 6 | 377,084 | – | – |

Drei Worker verkürzten die Wandzeit in diesem Versuch um 6,3 %. Bei drei WebKit-Fällen waren bereits über 85 % des Zeitbudgets aufgebraucht. Bei vier Workern überschritten die manuelle Buchung und die Frühstücksvorbestellung in Firefox und WebKit sowie Archivierung mit Abrechnungslauf und Layoutprüfung in WebKit das Zeitlimit. Längere Timeouts, weitere Wiederholungen und eine kleinere Browserauswahl wurden ausgeschlossen. Die misslungene Variante bleibt als Belastungsversuch ausgewiesen.

**Anmeldevorbereitung.** Sechs identische Chromium-Fälle mit einem Worker prüften Archivierung, manuelle Buchung, Editorrechte, Preisdialog, Profiländerung und Sammellöschung. Vorher und nachher gab es sechs Aufrufe von `/setup/`, einen Einrichtungs-POST und sechs Anmelde-POSTs. Die GETs auf `/login/` sanken von zwölf auf sieben und die zusätzlichen Django-Prozesse zur Kontosuche von fünf auf null. Die Summe der Fallzeiten sank von 37,773 auf 34,192 Sekunden. Einschließlich Server- und Vorlagenstart stieg die Dauer dieses kleinen Ein-Worker-Laufs von 53,748 auf 54,377 Sekunden. Das ist bei einem einzelnen Server eine Mehrzeit von 0,629 Sekunden.

**Rollen und Kiosk.** Je Stand lief dieselbe Auswahl einmal seriell mit frischer Datenbank. Die Wandzeit reicht vom Eintritt in `pytest.main` bis zur Rückkehr. Dünne Zähler um `PBKDF2PasswordHasher.encode` und `CursorWrapper.execute` gaben alle Argumente unverändert an die echten Methoden weiter. Erfasst wurden nur Anzahlen. Die per JUnit-XML verglichenen Test-IDs und Ergebnisse waren je Auswahl identisch.

| Auswahl | Wandzeit B → C | CPU-Zeit B → C | Passwort- und PIN-Ableitungen B → C | Schreibzugriffe B → C |
| --- | ---: | ---: | ---: | --- |
| 17 Rollenmodule | 220,901 → 71,972 | 220,268 → 71,672 | 627 → 124 | Je 618 Kontoanlagen, 602 → 104 Kennwort-Updates |
| Vier Kioskmodule | 208,350 → 109,129 | 208,009 → 108,963 | 487 → 193 | Je 328 Zugangsanlagen, 688 → 393 Zugangs-Updates |

Von den 649 Rollenfällen liefen je 648 auf SQLite. Der parallele Auszahlungsfall benötigt den PostgreSQL-Nachweis. Die Kioskauswahl umfasst alle 360 Fälle aus `test_kiosk.py`, `test_kiosk_partner_access.py`, `test_kiosk_camp_phases.py` und `test_kiosk_access.py`. Alle bestanden in beiden Läufen. Das sind Beobachtungen ganzer Module einschließlich anderer Fixtures und echter Prüfungen. Die Einsparungen dieser Stichproben dürfen weder untereinander noch zum Gesamtergebnis addiert werden.

**Kosten der Browserisolation.** Als bewusst kleiner Kontrollversuch startete jeweils eine Gruppe mit zwei bzw. vier Prozessen derselben Engine. Jeder Prozess legte nacheinander eigene Browserkontexte mit jeweils einer leeren Seite an, prüfte `about:blank` und schloss den Kontext. Je Engine waren es 200 Kontexte. Die drei Engines liefen nacheinander, ohne Anwendung, Navigation, Tracing oder fachliche Assertions.

| Prozesse | Chromium | Firefox | WebKit | 600 leere Kontexte gesamt |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 5,481 | 54,668 | 24,588 | 84,737 |
| 4 | 4,427 | 47,302 | 20,545 | 72,274 |

Der Versuch illustriert die Größenordnung auf diesem Rechner. Er misst keine Anwendungstests und begründet keine allgemeine theoretische Untergrenze.

### GitHub-Nachweise zu `778cbf0`

Der [Workflow Tests](https://github.com/Camptower/camptower/actions/runs/52000980009) bestand einschließlich [CI gate](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160787080628). Die Zeiten der GitHub-Runner gehören zu einer anderen Umgebung und gehen nicht in die lokalen Faktoren ein.

| Prüfung | Beobachtung |
| --- | --- |
| [Qualität](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011514) und [Python](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011496) | Ruff und Format über 718 Dateien, mypy über 253 Quelldateien, Django ohne Befund. 3.789 reguläre Fälle bestanden, 65 backend- oder optionsabhängig übersprungen (249,45 s). 32 Migrationstests bestanden (195,94 s). |
| [PostgreSQL](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011506) | 80 bestanden, ein Negativfall setzt einen anderen Datenbanktyp voraus (64,04 s). Die vier zusätzlichen Sperrtests liefen mit. |
| [Chromium](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011604), [Firefox](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011524), [WebKit](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011498) | 210 / 89 / 89 bestanden, einschließlich der Firefox-Systemfarbe. Die PR-Auswahl ergänzt die ungekürzte lokale Matrix. |
| Positionsbericht [SQLite](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011561) und [PostgreSQL](https://github.com/Camptower/camptower/actions/runs/52000980009/job/160781011517) | Je ein Benchmark bestand in 83,38 bzw. 75,69 s. |
| [Trivy](https://github.com/Camptower/camptower/actions/runs/52000980026), [OWASP ZAP](https://github.com/Camptower/camptower/actions/runs/52000980023), [Docker](https://github.com/Camptower/camptower/actions/runs/52000980117) und [Folgelauf](https://github.com/Camptower/camptower/actions/runs/52002925528/job/160787161062) | Prüfschritte erfolgreich. Der Folgejob für Build und Containertests bezieht sich laut Checkout auf den geprüften PR-Commit. Ein Deployment wurde in diesem Lauf nicht ausgeführt. |

Der [Codex-Review](https://github.com/Camptower/camptower/pull/828#issuecomment-8106954823) für diesen Commit endete am 27.12.2026 ohne Befund.

**Main nach #828 und #830.** Der [Testlauf zu `67d08eb`](https://github.com/Camptower/camptower/actions/runs/52029519312) wurde durch den folgenden Push abgelöst und abgebrochen. [`47540f6`](https://github.com/Camptower/camptower/commit/47540f6cc1608a570fb79a81ab2bb94957ee1a15) ergänzt die Agentenanleitung aus [#830](https://github.com/Camptower/camptower/pull/830). Anwendung, Tests, Abhängigkeiten und Workflows sind gegenüber dem Merge von #828 unverändert. Das [CI-Gate](https://github.com/Camptower/camptower/actions/runs/52029991829/job/160880211107) für den gemeinsamen Stand bestand.

- [Python](https://github.com/Camptower/camptower/actions/runs/52029991829/job/160874194543) mit 3.789 bestandenen, 65 datenbank- oder optionsabhängig übersprungenen Fällen und 32 bestandenen Migrationstests. [PostgreSQL](https://github.com/Camptower/camptower/actions/runs/52029991829/job/160874194586) mit 80 bestandenen Fällen und einem SQLite-Fall außerhalb dieses Laufs.
- [Chromium](https://github.com/Camptower/camptower/actions/runs/52029991829/job/160874194698), [Firefox](https://github.com/Camptower/camptower/actions/runs/52029991829/job/160874194635) und [WebKit](https://github.com/Camptower/camptower/actions/runs/52029991829/job/160874194765) mit jeweils 210 bestandenen Fällen. Auf Main laufen alle drei Engines ohne Tag-Einschränkung.
- [Qualität und beide Benchmarks](https://github.com/Camptower/camptower/actions/runs/52029991829), [Trivy](https://github.com/Camptower/camptower/actions/runs/52029991898) und [OWASP ZAP](https://github.com/Camptower/camptower/actions/runs/52029991861) bestanden.
- Der [anschließende Docker-Workflow](https://github.com/Camptower/camptower/actions/runs/52031946718) einschließlich [Build und Containertests](https://github.com/Camptower/camptower/actions/runs/52031946718/job/160880280747) bestand für denselben Main-Commit. Das ersetzt keine Betriebsfreigabe.

## Übergabe für #713 und #154

- Keine der Änderungen definiert einen Mandanten. Aktives Lager, Gruppen, Betreiberregeln, Worker, Belegpfade, Sitzungen und die drei PWA-Oberflächen sind weiter installationsbezogen zu untersuchen. Die [Architekturentscheidung](adr-tenant-isolation.md) legt die geplanten Grenzen fest. Der [Prüfplan](tenant-verification.md) beschreibt die noch offenen Sicherheits-, Betriebs- und Migrationsnachweise. Die Architekturentscheidung und ihre Umsetzung brauchen getrennte Freigaben.
- Unbekannte externe Nutzer, Alt-Icons, optionale Integrationen, die historische Getränketabelle, Versionsleser und öffentliche Hilfen bleiben erhalten. Ein späterer Rückbau erfordert Belege zu Verbrauchern und einen getesteten Upgradepfad. Größere Modulaufteilungen und zusätzliche Leistungsoptimierung gehören nach Messung zu P1. Der Last- und Wiederanlaufnachweis nach #715 und der Finanzabgleich nach #718 bleiben offen.
- Für #154 die [aktuelle Reihenfolge](launch-roadmap.md#bearbeitungsreihenfolge) und den Bericht als Nachweise übernehmen. Die Bereinigung in #828 ist gemergt. Das verfehlte 100×-Ziel bleibt getrennt ausgewiesen. Die Issue-Texte wurden nicht geändert.
