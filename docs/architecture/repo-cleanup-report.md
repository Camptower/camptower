# Bereinigung vor dem SaaS-Start

[Auftrag #669](https://github.com/Camptower/camptower/issues/669) · [Bestandsaufnahme #712](launch-gap-analysis.md#bereinigungsplan-für-669) · [Test-Landkarte](../../tests/TEST_MAP.md) · [Architektur](../architecture.html) · [Betrieb](../operations.html)

Ausgangspunkt ist [`6d94c2fb4e46c0a5063979be460a24f9a2efb5d9`](https://github.com/Camptower/camptower/commit/6d94c2fb4e46c0a5063979be460a24f9a2efb5d9) nach [#827](https://github.com/Camptower/camptower/pull/827). Die [Main-Prüfung](https://github.com/Camptower/camptower/actions/runs/51929233853) klassifizierte #827 als Dokumentation. Der Anwendungscode entspricht der [ausgeführten Baseline](launch-gap-analysis.md#qualitätsbaseline). Alle lokalen Prüfungen verwendeten isolierte synthetische Daten.

Der am 26.12.2026 lokal geprüfte Anwendungs-, Konfigurations- und Teststand ist [`4815829e0890ecea8c7f5432c2585eabdf153400`](https://github.com/Camptower/camptower/commit/4815829e0890ecea8c7f5432c2585eabdf153400). Der anschließende Commit integriert die Dokumentation. [PR #828](https://github.com/Camptower/camptower/pull/828) verknüpft die CI-Nachweise mit dem jeweiligen PR-Stand.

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

**Bestand (Paket 1).** Der Vergleich von `pytest --collect-only -q` nach vollständiger Test-ID ergab 3.850 → 3.861 Fälle, davon unverändert 32 serielle Migrationsfälle. Alle alten IDs sind enthalten. Die elf neuen Fälle prüfen vier Modellvarianten, Einwilligung, drei Abrechnungsfälle, Konfiguration, Coverage und die Gruppenrolle. Die JSON-Listen von Playwright nach Datei, Testtitel, Engine und Tags sind identisch. Pro Engine sind es 210 Fälle, davon 89 mit `@cross-browser`. Dazu kommt der direkte Node-Test. Die Sammlung allein belegt keine Ausführung.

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

### Testumgebungen

**SQLite mit Coverage.** In beiden Läufen verteilten zwei xdist-Worker die Module per `--dist=loadfile`. Die Basis ergab 3.753 bestandene und 65 übersprungene Fälle in 963,94 s. Nach der Bereinigung bestanden 3.764, 65 wurden übersprungen (721,67 s). Beide Läufe meldeten 1.909 Warnungen. Je ein Gesamtlauf an unterschiedlichen Zeitpunkten, zusätzliche Tests und wechselnde Maschinenlast erlauben keine Zuordnung der gesamten Zeitdifferenz zum Cleanup. Für die Einsparungen gelten die gepaarten Messungen.

**Erster Gesamtlauf.** Die 32 seriellen SQLite-Migrationsfälle bestanden in 326,58 s. `npm run test:e2e -- --workers=1` benötigte einschließlich Prozessstart 4.230 s ohne Wiederholungen. Chromium und WebKit bestanden je 210 Fälle, Firefox 209. [`fliegerlager.spec.js`](../../tests/e2e/fliegerlager.spec.js) nimmt die Emulation der Systemfarbpräferenz in Firefox ausdrücklich aus. Die lokale WebKit-Umgebung verwendete ergänzte Bibliotheken aus dem in der CI festgelegten Playwright-Image. Nach Prüfung des dynamischen Ladens entfiel nur die Host-Paketprüfung (`PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1`). WebKit selbst lief vollständig. Die verifizierten Anwendungsdateien blieben während dieses Durchlaufs unverändert.

Danach wurden die zusätzliche Coverage-Korrektur für Typangaben, die getesteten Voraussetzungen der PostgreSQL-Migrationsproben und die Entfernung der ungenutzten lokalen Variablen in der Playwright-Konfiguration übernommen. Die Anwendungslogik blieb unverändert. Die erneute Sammlung bestätigt dieselben 3.861 Python-IDs und 630 Browservarianten. Die unten ausgewiesene Abdeckung verwendet die korrigierten Regeln auf den Rohdaten des instrumentierten Laufs.

**Abschließender Sammellauf.** `PYTEST_WORKERS=2 npm run test:local` und anschließend `.venv/bin/python -m mypy src --warn-unreachable` bestanden. Für die Python-Zeiten ist die jeweilige pytest-Meldung maßgeblich. Die Browserzeit umfasst den Aufruf über npm. Der Sammellauf verwendet zwei Browser-Worker und keine Coverage-Instrumentierung. Die Zeiten der beiden Gesamtläufe sind deshalb nicht direkt vergleichbar.

| Prüfung | Resultat | Laufzeit |
| --- | --- | ---: |
| SQLite ohne Migrationsmodul | 3.764 bestanden, 65 übersprungen, 1.907 Warnungen | 675,62 s |
| SQLite-Migrationen, seriell | 32 bestanden | 330,20 s |
| Playwright, alle drei Engines | 210 Chromium, 209 Firefox und 210 WebKit bestanden. Derselbe Firefox-Fall wurde übersprungen. | 2.735 s |

**PostgreSQL 16.16.** Die isolierte Instanz war vor dem Lauf leer. Die [CI-Auswahl](../../.github/workflows/ci.yml) umfasst 71 Fälle in drei Modulen und sechs Fälle aus fünf expliziten Einwilligungs-IDs. 76 bestanden, ein Negativfall erfordert ein anderes Backend. Einschließlich Auszahlungen, Uploads, Einzel- und Familienabrechnung, Mahlzeiten, Tarifen, Kostenstellen sowie zusätzlicher Sperrtests für Betreiberregeln, Laufzeitlimits und Belegquote bestanden **274**, elf wurden übersprungen (145,95 s). Die zehn weiteren Skips betreffen SQLite-spezifische Betragsgrenzen. Die vier geänderten Synchronisationsfälle liefen erfolgreich auf PostgreSQL.

Zur Wiederholung nur eine leere, isolierte PostgreSQL-Testinstanz an `DATABASE_URL` binden. Dem pytest-Aufruf aus dem CI-Schritt `PostgreSQL concurrency regression tests` die folgenden Argumente hinzufügen. Die regulären 77 CI-Fälle sind in den 285 enthalten.

```text
tests/test_operator_policy.py::test_postgres_concurrent_policy_writes_only_one_winner
tests/test_receipt_quota.py::test_one_remaining_request_slot_is_reserved_once
tests/test_runtime_limits.py::test_concurrent_updates_from_same_revision_only_append_one_row
tests/test_credit_payout.py tests/test_consent_uploads.py tests/test_settlements.py
tests/test_family_billing.py tests/test_meal_booking_overrides.py
tests/test_cost_center_management.py tests/test_tariff_management.py
```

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

## Übergabe für #713 und #154

- Keine der Änderungen definiert einen Mandanten. Aktives Lager, Gruppen, Betreiberregeln, Worker, Belegpfade, Sitzungen und die drei PWA-Oberflächen sind weiter installationsbezogen zu untersuchen. Für #713 bleiben #703, #714, #718 und die Lizenzanforderungen frühe Eingaben. Die Architekturentscheidung und ihre Umsetzung brauchen getrennte Freigaben.
- Unbekannte externe Nutzer, Alt-Icons, optionale Integrationen, die historische Getränketabelle, Versionsleser und öffentliche Hilfen bleiben erhalten. Ein späterer Rückbau erfordert Belege zu Verbrauchern und einen getesteten Upgradepfad. Größere Modulaufteilungen und zusätzliche Leistungsoptimierung gehören nach Messung zu P1. Der Last- und Wiederanlaufnachweis nach #715 und der Finanzabgleich nach #718 bleiben offen.
- **Vorschlag für Jan.** Nach Abnahme und grünem Main bei #669 den Bericht als Nachweis verlinken. In #154 den Bereinigungsschritt mit dem Merge markieren und #713 für die Entscheidung öffnen. Die getrennten Abnahmen für Schutzmaßnahmen, Release und Pilot bleiben erhalten. Die Issue-Texte wurden nicht geändert.
