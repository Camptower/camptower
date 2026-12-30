# Paket 2 · Prüfbericht

Die [sechs Befunde](README.md) lassen sich über die [Bildpaare](bilder.md) und die [Messungen](messungen.md) nachverfolgen. Der Vergleich beginnt auf [Main nach #841](https://github.com/Camptower/camptower/commit/e97c4cb65235f1bfb53d6ca3fc2a91de28c3b60e). [#842](https://github.com/Camptower/camptower/pull/842) kam vor dem ersten Commit per Fast-forward hinzu. [Dieser Stand](https://github.com/Camptower/camptower/commit/7462e4c605a38d225011bf22ca5e309ee0744e5a) enthält die WebKit-Lösung für die Frühstücksaufnahmen unverändert. Die [Basis des PR nach #843](https://github.com/Camptower/camptower/commit/24ebcba74fb72ae09b79511344e86f2c8b2b9b45) ergänzt ausschließlich die Ladeprüfung vor dem Aufruf des Versands in WebKit. [Anwendungsstand und erste Testfassung](https://github.com/Camptower/camptower/commit/f29c116379619d8a9fc05046b56da2ca14fe7952) sind die Grundlage des Vergleichs. Die spätere Änderung am Testeinstieg ist in der [Nachprüfung der Freigabe](#nachprüfung-der-freigabe-mit-verzögertem-dialogskript) ausgewiesen.

## Vor der jeweiligen Korrektur

| Fall | Zuerst fehlgeschlagene Kontrolle | Gegenprobe |
| --- | --- | --- |
| [A9 · Vorlagen](../../../../tests/test_shift_templates.py), [Ablehnung](../../../../tests/test_settlements.py), [Freigabe](../../../../tests/test_view_permissions.py) und [Menge](../../../../tests/test_contextual_forms.py) | Beide Vorlagenwege verloren die Eingaben. Auch Leerzeichen, Tabulator und geschütztes Leerzeichen lösten eine Ablehnung aus. Eine ungültige Freigabe leitete weiter. Bei 0 und −0,01 fehlte der Feldfehler. | Fehlerantworten mit unverändertem Datenbankstand. Ein bereinigter Grund löst die Rückmeldung einmal aus. Die Kennung der Position bleibt bei der Korrektur gleich. Bei der späteren Gegenprobe speicherten beide Vorlagenwege null Personen trotz Mindestangabe im Browser. Beide direkten POSTs enden jetzt mit 422 und Fokus am Feld. |
| [A12](../../../../tests/test_camp_list_and_create_design.py) | Das Formular akzeptierte das frühere Enddatum. Nach Korrektur eines doppelten Namens in den Testdaten scheiterten beide Prüfungen am tatsächlichen Datenbankstand. | Anlage und Änderung lassen nach einem Fehler die Aktivierung und den bisherigen Stand unangetastet. 24 gezielte Prüfungen für A9, A12 und die Cachewerte bestanden nach den ersten Änderungen. |
| [N6](../../../../tests/test_importers.py) | 13 von 29 Prüfungen scheiterten. Zwei Spalten in der Hilfe, sechs erforderliche Werte bei der Übernahme, Bestätigung ohne gültige Zeile. | Alle 29 bestanden. Weitere Mischdateien deckten nicht endliche Zahlen, numerische Datumsnullen, die Zahl der Nächte sowie zu lange Namen und Kontaktdaten auf. Ein Nullzeichen in Notizen und eine Zahl zusammen mit einer Zusatzspalte scheiterten ebenfalls. Alle 56 Prüfungen für Import und Vorlagen bestanden. Die abschließende Gegenprobe prüft auch den Fall, dass nach der Vorschau ein gleichnamiger Eintrag archiviert wird. Die gesamte Übernahme wird zurückgenommen, einschließlich einer vorherigen gültigen Zeile. |
| [C1](../../../../tests/test_error_pages.py) | Nach Ergänzung des anonymen Testnutzers gaben Verwaltung und Kiosk für Fehler weiterhin die Rolle `status` aus. Ein weiterer Test fand die Registrierungsfehler hinter dem geöffneten Fenster. | Die Meldung steht dort, wo die Korrektur erfolgt. Fehler verwenden `alert`, die übrigen Stufen `status`. Zeichen, Farbe und Text wurden [getrennt geprüft](../../../../tests/e2e/contrast_mode.spec.js). |
| [K6](../../../../tests/test_kiosk_camp_phases.py) und [403](../../../../tests/test_error_pages.py) | Private und zentrale Direktziele lieferten bloßen Text oder zeigten keine Erklärung. Ein altes Abmeldeformular vom Zentralgerät beendete nach einem Identitätswechsel die neu angemeldete Sitzung. | Der [alte POST](../../../../tests/test_kiosk.py#L231) führt nach der Tokenrotation zu 403. Die Sitzung und die zulässigen Rückwege bleiben erhalten. Die CSRF-Antwort setzt auch vor den Bestätigungsviews `strict-origin`. Bei der E-Mail-Änderung wurde die Gegenprobe auf diesen bestehenden Header berichtigt. Wechselt ein Konto nach der Anfrage in die externe Verwaltung, darf der Gast den Link nicht verbrauchen. Die bisherige Adresse und die Zahl der Aufträge bleiben gleich. |
| [N7](../../../../tests/test_account_recovery.py) | Für beide Gastfälle fehlte der neue Antrag. | Unverändert HTTP 400. [Der Klick führt per GET zum Antrag](../../../../tests/e2e/account_recovery_csrf.spec.js), ohne Kontoauskunft und ohne Versand. |

Bei den Direktzugriffen wurden auch Leerraum, fremde Rollen und bereits bearbeitete Anträge geprüft. Die [Browserfälle](../../../../tests/e2e/validation_paths.spec.js) prüfen die tatsächliche Abfolge der Anfragen, Tastatur, Touchziele, Neuladen und das Ergebnis der Korrektur. Der Dienst und das Formular verwenden die bisherigen Sperren. Die Bestätigung der Preismerkmale und die PIN blieben erforderlich.

## Darstellung und Bedienung

Für die [310 Messreihen](messwerte.csv) liefen zehn Zustände je Profil. Chromium, Firefox und WebKit durchliefen 1280 × 1024 hell und dunkel, 390 × 884 hell und dunkel, 768 × 1024 dunkel, 1024 × 768 und 844 × 390 hell, 320 × 568 hell sowie Systemfarben und echten 200-%-Seitenzoom. Die Zoomprobe ergab in allen drei Engines 640 × 512 CSS-Pixel mit Pixeldichte 2. Die Browser meldeten im Profil für hohen Kontrast aktive Systemfarben. Bis auf den hellen Desktop war reduzierte Bewegung eingestellt.

- In Firefox liefen die Texteingaben und die Auswahl bei 200 % per Tastatur, da die automatisierten Zeigerkoordinaten versetzt waren. Dazu kamen zehn Kontrollfälle bei 640 × 512 ohne Zoom. Eine vollständige Touch-Bestätigung unter Firefox-Zoom bleibt offen.
- Die Messung umfasst 1.724 Zielrechtecke und 279 Aktionsprüfungen einschließlich der Treffer neben der Mitte. Die geprüften Ziele erreichten mindestens 44 × 44 px. Kein horizontaler Seiten- oder Dialogüberlauf. Die vier erwarteten Dialoge pro Profil waren modal. Die Fehlerreferenzen verwiesen auf vorhandene Elemente. Bei N7 bleibt der Sprunglink am Anfang der Tabreihenfolge. Der Kalenderhinweis übernimmt beim Einstieg keinen Fokus.
- Vor der Korrektur verdeckte eine feste Aktion bei 320 px das Hilfssatzfeld. Das Mengenfeld war am Desktop nur 40,5 px hoch. Beide Tests scheiterten in Chromium und bestanden danach in allen drei Engines. Ohne JavaScript war die Menge in WebKit zuerst nur zu rund 72 % sichtbar. Bei der Korrektur bleibt jetzt auch unterhalb des Felds Platz. In Firefox führt der Sprung zum Enddatum ohne Skript zum richtigen Ausschnitt. Die Tab-Taste erreicht dort das Feld. Mit Skript liegt der Fokus direkt auf dem Feld.
- Die abschließenden Stichproben zu null Personen bei Anlage und Bearbeitung sowie zur überlangen Telefonnummer ergaben je sechs weitere Zustände pro Engine. Beim ersten WebKit-Lauf wechselte das Dokument nach der erfolgreichen Vorschauantwort noch während der Messung. Die Wiederholung wartete explizit auf die Navigation.
- Bei C1 wurden in jeder Engine ergänzend 20 Zustände über Desktop und Mobil verglichen. Dazu gehören die lokal abgelehnte und die im Testpostfach angenommene Einladung, die Kioskregistrierung, Rechtsangaben, Gerätename, Push-Auswahl, der Passkey-Fehler und das Elternportal. Die simulierte Ablehnung am Zustelladapter löste keine externe Nachricht aus.
- In der Messreihe waren Service-Worker-Registrierungen gezielt gesperrt. Die Konsole zeigte diese Sperre, die erwarteten Fehlerantworten 400, 403 und 422, einen veralteten Meta-Hinweis und Meldungen zu vorzeitigem Layout. Es gab keinen JavaScript-Ausnahmefehler und keine Antwort ab 500. Firefox meldete zweimal `NS_BINDING_ABORTED` für das Logo. Die begrenzte Wiederholung beider Profile ergab 20 vollständige Messungen und 88 von 88 abgeschlossene Logoabrufe. Die Ursache ist damit nicht abschließend belegt. Die getrennten [PWA-Prüfungen](../../../../tests/e2e/pwa.spec.js) laufen mit den echten Workern.

Die spätere Prüfung von [A7](../../ui-audit.md#nachprüfung-von-a7) führte in jeder Engine mit Leitung und Bearbeitung über Lager, Liste und Person zur Buchungs- und Zahlungshistorie. Die fünf Dokumente je Weg antworteten mit 200. Historische Einträge ohne aktives Bearbeiterkonto zeigten „System“. Nur die Leitung erreichte die beiden Rückfragen und schloss sie ohne Änderung. Bei beiden leeren Versandarten von N9 ohne Skript löste auch Enter im Betreff keinen POST aus. Der Vergleich von zehn Tabellen für Lager, Person, Buchungen, Zahlungen, Historie, Versand und Aushänge ergab keine Änderung. Vor dem Lauf musste die isolierte Kopie der älteren N9-Testkonten auf den aktuellen lokalen Fixture-Stand gebracht werden.

## WebKit getrennt betrachtet

**Versand ohne JavaScript.** Die Aufzeichnungen auf [e97c4cb](https://github.com/Camptower/camptower/actions/runs/52328047778/job/161839779684) und [7462e4c](https://github.com/Camptower/camptower/actions/runs/52337708748/job/161873208316) zeigen den abgebrochenen GET von `splinesansmono-400-700-latin.woff2`. Auf dem älteren Stand betraf der Fehler zwei Fälle. Der [erneute Job](https://github.com/Camptower/camptower/actions/runs/52328047778/job/161870794544) wurde abgebrochen. Auf der neueren Basis trat der Fehler bei Push ohne JavaScript im ersten Versuch und in der Wiederholung auf. Die Prüfungen der Versandaufträge und der Datenbank waren vor der abschließenden Netzwerkprüfung erfolgreich.

Beim Wechsel von der Lagerliste ins Lager und von dort zur Versandseite lief noch der jeweilige Schriftabruf. Im ersten Trace endete er nach 36 bzw. 34 ms beim folgenden Dokumentwechsel. Die Formularantworten lauteten 200, 200 und 302. Der letzte Schriftabruf endete mit 200. Eine isolierte Verzögerung von 420 ms nur für diese lokale Schrift reproduzierte beide Abbrüche auch ohne GitHub. Eine lokale Gegenprobe wartete in WebKit ohne JavaScript vor beiden Klicks mit der vorhandenen Ladeprüfung auf die Schriften. Mit derselben künstlichen Verzögerung bestand der Versuch, danach auch die weiteren geprüften Fälle ohne Skript.

[PR #843](https://github.com/Camptower/camptower/pull/843) hat diesen Ablauf separat für alle WebKit-Fälle abgesichert. Beim zweiten Klick zählt die tatsächlich erreichte Adresse, weil die Rolle mit Zugang zur Essensübersicht ein anderes Ziel hat. Die lokale Variante wurde verworfen. Der [Versandtest](../../../../tests/e2e/manual_email.spec.js) ist im Paket 2 identisch mit Main nach #843. Im eingecheckten Test gibt es keine künstliche Verzögerung. Die Fehlerliste, Versandprüfungen, Datenbankprüfungen und Zeitgrenzen sind unverändert. Der Anwendungsversand wurde dafür nicht geändert.

**Aufnahmen und [#836](https://github.com/Camptower/camptower/issues/836).** Der direkte Screenshot im separaten WebKit-Messskript löste die bekannten Meldungen zu gesperrten Inline-Stilen aus. Für diese Aufnahmen wurde anschließend wie in [#842](https://github.com/Camptower/camptower/pull/842) der Browserbildstrom verwendet. Die Sicherheitsrichtlinie blieb aktiv. Die verlinkten PNG-Paare stammen aus Chromium. Die übrigen Engines sind durch die Messungen und die gesonderten Browserprüfungen belegt.

## Testbestand und Zusicherungen

[Die Test-Landkarte](../../../../tests/TEST_MAP.md) beschreibt die Auswahl. Der Bestandsvergleich nutzt die damaligen Listen beider Stände, einschließlich der sieben Browserfälle pro Engine, die seit dem Zwischenstand im N9-Bericht hinzukamen. Die [K6-Nachprüfung](#k6--sitzungswechsel-in-zwei-tabs) ergänzt eine Python-Variante und einen Fall pro Browser. Die früheren Lauf- und Abdeckungszahlen weiter unten beziehen sich jeweils auf den angegebenen Stand.

| Bestand | Main nach #843 | PR mit K6-Nachprüfung | Differenz |
| --- | ---: | ---: | --- |
| Python-Module und Testfunktionen | 177 und 2.652 | 177 und 2.684 | 32 neue Funktionen in bestehenden Modulen |
| Python-Fälle | 4.010 | 4.086 | 34 Import, 11 Fehlerseiten, 10 Formular- und Kioskphasen, 21 weitere Fälle für Rollen, Sitzung und Speicherung |
| Python-`assert` und Aufrufe von `raises` | 11.744 und 459 | 12.034 und 460 | 290 zusätzliche Zusicherungen und eine zusätzliche Ausnahmeprüfung |
| Browserdateien und Testdeklarationen | 40 und 194 | 41 und 207 | Neue Datei für die Validierungswege. Die Kioskfälle laufen für beide Modi, der Wechsel zwischen zwei zentralen Anmeldungen zusätzlich in zwei Tabs. |
| Playwright-Fälle | 720 | 762 | 14 neue Fälle je Browser, davon zehn für die Validierungswege und je einer für Enddatum, Wiederherstellung, Kontrast und Sitzungswechsel |
| `@cross-browser` je Engine | 112 | 126 | Alle neuen Fälle tragen die Kennzeichnung |
| `expect` einschließlich `soft` und `poll` | 2.476 | 2.605 | 129 zusätzliche Prüfaussagen |

Verglichen wurden die Namen aus `pytest --collect-only -q` einschließlich der Parameter sowie die Browserprojekte, Pfade und Titel aus `npx playwright test --list` mit und ohne `--grep @cross-browser`. Drei geänderte Test-IDs sind die [exakten Cacheversionen](../../../../tests/test_pwa.py#L212) in der Verwaltung von 99 auf 100, privat von 97 auf 98 und zentral von 96 auf 97. Die gemeinsame Basis steigt von 95 auf 96. Mit dieser Zuordnung und ohne die Positionsangaben in der Browserliste blieben sämtliche vorhandenen Fälle erhalten.

Die statische Zählung verwendet den Python-Syntaxbaum und die Zeilen mit `expect` in den Playwright-Dateien jeweils pro Datei samt Häufigkeit. Zwei bisherige Zusicherungen wurden ersetzt. Die [ungültige Freigabe](../../../../tests/test_kiosk.py) erwartet nun HTTP 422 mit exakt den drei betroffenen Feldern, Fokus und weiterhin ausstehendem Status. Vorher wurde die Weiterleitung mit 302 geprüft. Beim [Import einer Person](../../../../tests/e2e/fliegerlager.spec.js#L2763) bleibt die Sichtbarkeitsprüfung erhalten und erwartet die grammatisch richtige Einzahl „1 Teilnehmer wurde importiert.“ Der positive Test für den Ablehnungsgrund enthält zusätzlich Leerraum am Rand. Die Erwartungen an den gespeicherten Grund, die Sperre und die Benachrichtigung blieben gleich.

## Ausgeführte Anweisungen und Verzweigungen

Die Messung verwendet Python 3.13.5, Django 6.1.4, pytest 9.2.0 und coverage.py 7.18.1 auf getrennten SQLite-Datenbanken. Sie schließt `src/config` wegen der neuen 403-Antwort ein. Die [Projekteinstellungen](../../../../pyproject.toml) schließen wie zuvor die Migrationsdateien selbst aus. Die seriellen Migrationstests messen die von ihnen durchlaufenen Teile der Anwendung getrennt.

```bash
.venv/bin/python -m pytest -n 3 --dist=loadfile --ignore=tests/test_migrations.py \
  --cov=src/billing --cov=src/config --cov-branch --cov-report=json:regular.json -q -rs
.venv/bin/python -m pytest tests/test_migrations.py \
  --cov=src/billing --cov=src/config --cov-branch --cov-report=json:migrations.json -q -rs
```

Die Zuordnung vergleicht pro Datei gleiche Zeilenblöcke mit `SequenceMatcher(autojunk=False)`. Für einen vergleichbaren Zweig müssen beide Endpunkte zuordenbar sein. Bei negativen Zielen zählt die zugehörige Funktionsgrenze. Ein verschobener oder umgeschriebener Abschnitt wird gesondert betrachtet. Ein grüner Lauf allein sagt nichts über nicht durchlaufene Zweige aus.

### Reguläre Tests

Die Tabelle zeigt ausgeführte Anweisungen bzw. Zweige im Verhältnis zum Gesamtumfang. Sie nennt alle veränderten Python-Module und unveränderte Dateien mit abweichenden Werten. Die Gesamtzeile umfasst alle 125 Dateien.

| Modul | Anweisungen auf Main | Im Entwurf | Zweige auf Main | Im Entwurf |
| --- | ---: | ---: | ---: | ---: |
| `billing/account_recovery.py` | 279/292 | 281/292 | 83/96 | 85/96 |
| `billing/exporters.py` | 483/494 | 484/495 | 119/126 | 119/126 |
| `billing/finance_export_views.py` | 79/82 | 76/82 | 19/22 | 18/22 |
| `billing/forms.py` | 941/977 | 951/987 | 257/294 | 261/298 |
| `billing/importers.py` | 333/367 | 341/374 | 128/150 | 135/156 |
| `billing/login_email_change.py` | 400/451 | 405/454 | 116/152 | 118/152 |
| `billing/notification_views.py` | 192/220 | 197/220 | 57/74 | 60/74 |
| `billing/profile_views.py` | 83/89 | 85/90 | 37/42 | 38/42 |
| `billing/pwa_views.py` | 27/27 | 27/27 | 0/0 | 0/0 |
| `billing/services.py` | 1.282/1.372 | 1.285/1.375 | 441/522 | 443/524 |
| `billing/updater_settings.py` | 169/179 | 172/182 | 49/56 | 51/58 |
| `billing/urls.py` | 3/3 | 3/3 | 0/0 | 0/0 |
| `billing/views.py` | 2.981/3.164 | 3.015/3.194 | 1.011/1.146 | 1.035/1.166 |
| `config/settings.py` | 173/215 | 174/216 | 32/64 | 32/64 |
| `config/urls.py` | 9/9 | 10/10 | 0/0 | 0/0 |
| `config/views.py` | 20/20 | 35/35 | 0/0 | 4/4 |
| **Gesamt** | 19.046/20.791 | 19.133/20.866 | 5.363/6.550 | 5.413/6.588 |

Bei den umgearbeiteten Bereichen standen 92 ausgeführten Anweisungen und 71 Zweigen auf Main im Entwurf 176 Anweisungen und 117 Zweige gegenüber. In zuordenbaren Bereichen kamen sechs Anweisungen und fünf Zweige hinzu. Das betraf den Einstieg in die Wiederherstellung, die Bestätigung nach einem Wechsel in die externe Kontoverwaltung, gesperrte Benachrichtigungen und den direkten Zugriff auf die Dienstvorlage. Insgesamt wurden 87 Anweisungen und 50 Zweige mehr erreicht. Die Zahl der ausgeschlossenen Zeilen stieg von 20 auf 21. Das zusätzliche alleinstehende `pass` in [parse_int](../../../../src/billing/importers.py#L132) führt zur gemeinsamen Meldung für ungültige Nachtzahlen. Die Ausnahmeregeln der Messung blieben unverändert.

**Unveränderter DATEV-Pfad.** Im parallelen Lauf fehlten in [finance_export_views.py](../../../../src/billing/finance_export_views.py#L49-L74) gegenüber Main drei Anweisungen (57, 73 und 74) und der Zweig 56 → 57. Modul und Tests sind bytegleich. Die [ungültige Konfiguration](../../../../tests/test_finance_export_views.py#L57) enthält die feste Lager-ID 1. Ist sie bereits vergeben, endet der Zugriff beim fehlenden Profil vor der Strukturprüfung. In einem separaten Vergleich liefen alle zwölf Modultests je Stand erfolgreich, jeweils mit denselben 77 ausgeführten Anweisungen und 17 Zweigen, einschließlich der vier fraglichen Treffer. Danach liefen die fünf Konfigurationsfälle pro Stand einmal allein und einmal mit einem vorher angelegten anderen Lager mit ID 1. Alle 20 Fälle bestanden. In der ersten Variante erreichten beide Stände 57 Anweisungen und acht Zweige, in der zweiten 51 und sechs. Die Strukturprüfung entfiel in der zweiten Variante, während der unzulässige Export weiterhin gesperrt war. Die Lager-ID erklärt die Abweichung im kontrollierten Versuch. Die tatsächliche ID des ursprünglichen Parallel-Workers wurde nicht protokolliert.

**Weitere 403-Pfade.** Fünf der geänderten Anweisungen und vier Zweige wurden im regulären Lauf nicht erreicht. Bei einer separaten lokalen Gegenprobe wurde der Datenbankzustand unmittelbar vor dem tatsächlichen `select_for_update` gewechselt. Die Prüfung selbst lief mit den regulären ORM-Abfragen und Sperren. Die Gegenprobe simuliert die Reihenfolge der beiden Vorgänge. Sie misst keinen gleichzeitigen Betrieb.

- Die Anmeldung wechselte vor der Änderung der E-Mail-Adresse in externe Verwaltung. [Keine Anfrage und keine Zustellung](../../../../src/billing/login_email_change.py#L728).
- Die Rolle der angemeldeten Begleitperson war vor der Profiländerung nicht mehr gültig. [Kein geänderter Name](../../../../src/billing/profile_views.py#L195).
- Die Freigabe entfiel vor der [Stornierung](../../../../src/billing/views.py#L5790) oder vor der [Essensbuchung](../../../../src/billing/views.py#L5970). Positionen, Protokolle und Essensauswahl blieben unverändert.
- Der direkte Aufruf der [Registrierungsview](../../../../src/billing/views.py#L3457) ohne gesetzten Lagerzugang ergab 403 mit Rückkehr zur Kiosk-Anmeldung. Kein Teilnehmer wurde angelegt. Der Zugang über die reguläre Middleware wurde separat geprüft.

Alle fünf Gegenproben bestanden. Der eigene Abdeckungsbericht enthält alle fünf Anweisungen und vier Zweige. Diese lokalen Zusatzversuche sind in den Zahlen der regulären Tests und im CI-Bestand nicht enthalten.

### Serielle Migrationstests

In beiden Läufen bestanden alle 33 Fälle. Auf Main wurden 2.704 von 20.791 Anweisungen und 30 von 6.550 Zweigen erreicht, im Entwurf 2.708 von 20.866 Anweisungen und 30 von 6.588 Zweigen. Die vier zusätzlichen Treffer betreffen die Definitionen in [forms.py](../../../../src/billing/forms.py) (366 → 369) und die [CSRF-Einstellung](../../../../src/config/settings.py#L114) (155 → 156). Eine vorher ausgeführte Anweisung und fünf jetzt ausgeführte Anweisungen liegen in überarbeiteten Blöcken. In gleichen Blöcken ging kein Treffer verloren und es kam keiner hinzu. Am Migrationsbestand änderte sich nichts.

## Lokale Ergebnisse

Die Daten stammen aus Wegwerf-Datenbanken. Die Stände nach #841, #842 und #843 haben dieselben Python-Quellen und Python-Tests. Der Browserbestand wurde nach jeder Integration erneut verglichen.

| Prüfung | Ergebnis |
| --- | --- |
| Ruff, Django und Migrationserkennung | Lint bestanden, Format von 744 Dateien geprüft, keine Systemfehler, keine ausstehende Migration |
| `.venv/bin/python -m mypy src` und zusätzlich `--warn-unreachable` | Jeweils 255 Dateien ohne Fehler. Bestehende Hinweise auf nicht typisierte Funktionskörper bleiben sichtbar. |
| Playwright-Version und Fehlerfilter, Skripte für Staging und Image-Revision | Image und Lockdatei stimmen überein. Alle 9 Filterprüfungen und 25 + 7 lokale Skripttests bestanden. Kein Deployment. |
| SQLite mit Zweigabdeckung auf Main | 3.906 bestanden, 71 übersprungen, 2.025 Warnungen in 667,38 s. Seriell 33 bestanden in 794,15 s. |
| SQLite mit Zweigabdeckung im Entwurf | 3.981 bestanden, 71 übersprungen, 2.089 Warnungen in 684,84 s. Seriell 33 bestanden in 639,26 s. |
| PostgreSQL 17.12 · Konkurrenzfälle aus [CI](../../../../.github/workflows/ci.yml) | 86 bestanden, ein Fall für andere Datenbanken übersprungen, 24 Warnungen in 416,22 s |
| PostgreSQL 17.12 · Migrationen | 32 bestanden, ein Fall für SQLite übersprungen in 994,76 s |
| PostgreSQL 17.12 · 18 betroffene Module | 935 bestanden, 800 Warnungen in 463,82 s. Der vorangehende Stand mit zwei Tests weniger ergab 933 bestandene Fälle, 796 Warnungen in 963,75 s. |

Die 71 unter SQLite ausgelassenen Fälle stimmen auf beiden Ständen nach Datei, Zeile, Zahl und Begründung überein. 39 brauchen die PostgreSQL-Konfiguration der Testinstallation, 31 eine andere Datenbank oder Sperrsemantik. Einer ist der gesonderte Leistungsvergleich. PostgreSQL lief ausschließlich auf einem lokalen Unix-Socket. Die Kontrolle bestätigte vor und nach den Tests ein leeres Anwendungsschema und keine verbliebene Testdatenbank. Die Warnungen betreffen unter anderem das fehlende lokale Verzeichnis für eingesammelte statische Dateien und die auslaufende Django-Mail-Schnittstelle. Das Protokoll enthält außerdem einen Hinweis auf eine offene SQLite-Verbindung.

**Abweichungen in Zwischenläufen.** Bei gleichzeitig laufender Abdeckungsmessung, Datenbank- und Browserprüfung überschritt der lokale [Migrationstest für den Entwicklungszweig](../../../../tests/test_dev_promotion_migration.py#L170) die bestehende Grenze von zehn Sekunden. 3.974 andere Tests bestanden, 71 waren ausgelassen. In einem weiteren Lauf erhielt der [Test des simulierten Updaters](../../../../tests/test_updater_policy.py#L122) HTTP 503 statt 400 bei 3.978 bestandenen und 71 ausgelassenen Fällen. Der Antworttext wurde nicht aufgezeichnet. Ob die [Begrenzung gleichzeitiger Anfragen](../../../../deployment_agent.py#L3773) ausschlaggebend war, bleibt daher offen. Beide unveränderten Module bestanden zusammen mit 29 Fällen in 13,98 s. Der vollständige Lauf mit Abdeckungsmessung bestand anschließend ohne parallel laufende Browser- und PostgreSQL-Prüfungen.

**Leistungsvergleich.** Der [Positionstest](../../../../tests/test_position_report_performance.py) lief danach für sich mit 10.000, 50.000 und 100.000 Positionen. In jeder Größe stimmte das Ergebnis mit der Referenz überein. Für 100.000 Positionen gilt ein Median von höchstens 5 s bei fünf Messungen und ein Spitzenwert von höchstens 128 MiB im gemessenen Python-Speicher.

| Datenbank | Median 10.000 | 50.000 | 100.000 | Spitzenwert bei 100.000 | Ergebnis |
| --- | ---: | ---: | ---: | ---: | --- |
| SQLite | 0,107 s | 0,478 s | 0,911 s | 1.175.963 Byte | bestanden in 122,53 s |
| PostgreSQL | 0,113 s | 0,317 s | 0,597 s | 1.797.187 Byte | bestanden in 108,09 s |

## Browser und vollständiger lokaler Lauf

Die Überprüfung verwendet Playwright 1.66.0 und seine Browser. Für Firefox war der Start außerhalb der Dateisandbox nötig. Die lokale Browserumgebung verwendet die separat eingebundenen Systembibliotheken. Die automatische Suche nach diesen Bibliotheken war bei der Ausführung abgeschaltet. Die Tests selbst und ihre Zeitgrenzen blieben aktiv.

**Frühstück mit Bildaufnahme.** Im ersten WebKit-Versuch mit `CAMPTOWER_UI_EVIDENCE=1` unter paralleler Last bestand der Weg vor dem Lager. Während des Lagers endete der zweite Weg an der bestehenden 30-s-Grenze beim Prüfen der zurückgenommenen Buchung. Die Vorbereitung brauchte 13,39 s, die Messung der 99 Anfragen enthielt keinen Netzwerkfehler. Allein daraus lässt sich die Ursache des Zeitablaufs nicht sicher bestimmen. Die getrennte Wiederholung mit einem Worker bestand in 2,0 min für alle sechs Fälle, vor und während des Lagers in allen drei Browsern. WebKit benötigte 13,5 bzw. 21,5 s. Das [Aufnahmeverfahren aus #842](../../../../tests/e2e/fliegerlager.spec.js#L1997-L2017) und die Playwright-Konfiguration blieben unverändert. Die zwei Aufnahmen pro Fall liefen als interne Testanhänge. Sie gehören zu #842 und sind kein Teil der Paket-2-Bildpaare.

**Gezielte Kombination.** Vor der Integration von #843 bestanden mit einem Worker in 18,6 min alle 114 Fälle. Das sind je Engine 13 neue Prüfungen, 18 Versandfälle von N9 einschließlich fünf ohne JavaScript, fünf Fälle zu N2 sowie je ein Test des privaten und zentralen Kiosk-Workers. Die [Testfälle für Paket 2](../../../../tests/e2e/validation_paths.spec.js) verwenden die üblichen Django- und Browser-Fixtures. Sie sind getrennt von den [Frühstücksfällen](../../../../tests/e2e/fliegerlager.spec.js#L2020) abgelegt. Dadurch bleibt die Aufnahmefunktion unberührt. Ein früherer Firefox-Einzelversuch mit der Dienstvorlage überschritt während der Abdeckungsmessung beim Neuladen die 30-s-Grenze. Er bestand allein und erneut im genannten Lauf.

**Erster vollständiger Durchlauf vor #843.** `PYTEST_WORKERS=4 npm run test:local` bestand in fünf von sechs Schritten. Die regulären Tests benötigten 802,51 s bei 3.981 bestandenen und 71 ausgelassenen Fällen und 2.087 Warnungen. Die 33 seriellen Migrationstests bestanden in 498,65 s. Für Playwright mit zwei Workern ergaben sich in 5.989 s 705 bestandene, acht ausgelassene und 46 fehlgeschlagene Fälle.

| Browser | Bestanden | Bestehende Einschränkung auf Chromium | Fehlgeschlagen |
| --- | ---: | ---: | ---: |
| Chromium | 253 | 0 | 0 |
| Firefox | 234 | 4 | 15 |
| WebKit | 218 | 4 | 31 |

Die vier bisherigen Ausnahmen je Browser betreffen die Offline-Emulation und das Abfangen von Worker-Anfragen. Bei 44 Fehlern griff die Testzeitgrenze von 30 s, einmal die entsprechende Grenze der Kioskvorbereitung. Unter anderem zeigte die kompakte Finanzübersicht 277 erfolgreiche Antworten und eine Weiterleitung. Die Vorbereitung der Schnellbuchung zeichnete 376 Antworten mit HTTP 200, 302 oder 304 auf. [Beim eigenen Profil am Zentralgerät in Firefox](../../../../tests/e2e/kiosk_profile_stammdaten.spec.js#L69) erhielt die Prüfung nach der Anmeldung nach 7,2 s eine leere URL. Der Trace enthält dort allein den Testablauf, keine Netzwerkaufzeichnung. Ein Zusammenhang mit den Zeitüberschreitungen ist nicht belegt. Alle 39 neuen Fälle und alle 54 Einzelprüfungen in `manual_email.spec.js` bestanden schon in diesem Durchlauf.

**Integration von #843.** Die einzige Änderung an den Quellen und Tests durch den Fast-forward auf `24ebcba` war der Versandtest. Die Test-Landkarte verweist auf diese aktualisierte Basis. Der Dateivergleich bestätigt den unveränderten Inhalt aus #843 sowie den Erhalt der Playwright-Konfiguration und der Aufnahmefunktion aus #842. In einer getrennten Kopie bestand der Push-Fall ohne JavaScript erneut mit 420 ms Verzögerung nur für die lokale Schrift. Auch die regelmäßigen Vergleichslisten und die statischen Prüfungen einschließlich beider mypy-Aufrufe wurden aktualisiert.

Als Wiederholung wurden genau die 46 fehlgeschlagenen Fälle mit `npm run test:e2e -- --workers=1 --last-failed` ausgeführt. Vor dem Start wurden Anzahl, Browser, Datei, Zeile und Titel gegen das erste Protokoll geprüft. Alle 15 Firefox-Fälle und 29 der 31 WebKit-Fälle bestanden in insgesamt 18,3 min. Die ursprüngliche leere Firefox-Adresse trat dabei nicht wieder auf. Der vollständige Ablauf mit dem eigenen Profil bestand in 10,4 s. In WebKit erreichten das [Förderprofil](../../../../tests/e2e/kiosk_profile_subsidy.spec.js#L57) und die [Rechtsseiten](../../../../tests/e2e/legal_pages.spec.js#L147) erneut 30 s. Die zugehörigen Traces enthielten 390 bzw. 501 Anfragen mit Antworten 200, 302 oder 304. Die Zeitgrenzen blieben unverändert.

**Vergleich der zwei verbliebenen Zeitüberschreitungen.** Für beide Stände liefen dieselben zwei Dateien und dieselbe Konfiguration mit einem WebKit-Worker. Eine getrennte Main-Kopie enthielt ausschließlich die Quellen aus `24ebcba`. Der erste Vergleich erreichte beim Förderprofil auf beiden Ständen die Zeitgrenze. Bei den Rechtsseiten bestand Main in 29,5 s. Der Entwurf erreichte die Zeitgrenze. Bei keinem einzelnen Schritt im Trace des Förderprofils dauerte die Browseraktion länger als 1,74 s. Die einzelnen Schritte summierten sich über die 30 s hinaus. Im Trace der Rechtsseiten betraf das mehr als 170 einzelne Aktionen und Prüfungen.

In der Messung der virtuellen Maschine verbrachte CPU 4 während der Versuche rund 3 % der Zeit im Zustand `steal`, die anderen Kerne zwischen 16 und 22 %. Bei der Gegenprobe wurden Node und Browser mit `taskset -c 3,4` auf zwei verfügbare Kerne beschränkt. Die vier Kombinationen bestanden bei unveränderten Zeitgrenzen. Main brauchte 26,3 s für das Förderprofil und 24,1 s für die Rechtsseiten. Der Entwurf benötigte 26,1 s und 25,4 s. Die Abweichung hängt damit auch von den lokalen Ausführungsbedingungen ab. Der Kernvergleich belegt keine alleinige Ursache. Alle ursprünglichen Fehlschläge waren damit mindestens einmal unter denselben fachlichen Bedingungen erfolgreich.

**Gezielte Kombination nach #843.** Vor der letzten Anpassung am Testeinstieg liefen alle sechs Frühstücksfälle mit Bildaufnahme in 1,7 min und alle 114 gezielten Fälle in 15,5 min durch. Jeder Browser führte die 13 neuen und die 25 bestehenden Kontrollen aus. Jeweils ein Worker nutzte die oben genannte Kernzuordnung. Kein Fehler und keine Auslassung.

**Vollständiger Durchlauf mit #843.** Vor dem ersten Commit und auf unverändertem Anwendungsstand lief erneut `PYTEST_WORKERS=4 npm run test:local`. Die regulären Tests und die Migrationstests verwendeten getrennte SQLite-Datenbanken. Erst nach beiden Schritten startete Playwright mit den zwei lokalen Workern.

| Schritt | Ergebnis |
| --- | --- |
| Ruff, Format und Django | Alle drei bestanden |
| Reguläre Tests | 3.981 bestanden, 71 unveränderte Auslassungen und 2.087 Warnungen in 678,61 s |
| Migrationen | 33 bestanden in 945,93 s |
| Chromium | 253 von 253 bestanden |
| Firefox | 232 bestanden, vier Chromium-spezifische Fälle ausgelassen, 17 Zeitüberschreitungen |
| WebKit | 219 bestanden, vier Chromium-spezifische Fälle ausgelassen, 30 Zeitüberschreitungen |

Damit endete der lokale Gesamtbefehl nach fünf erfolgreichen Schritten mit Status 1. Der Browserschritt dauerte 5.959 s bei 704 bestandenen Fällen, acht Auslassungen und 47 Fehlern. 45-mal griff die bestehende Zeitgrenze des Tests und zweimal die der Kioskvorbereitung. Sämtliche 39 neuen und die 54 Fälle aus `manual_email.spec.js` bestanden direkt. Das zuvor auffällige Zentralgerätprofil in Firefox bestand ebenfalls. In der Messung der virtuellen Maschine lag `steal` über die gesamte Browserlaufzeit bei 29,9 %. Das beschreibt die lokale Lastsituation. Daraus lässt sich für einen einzelnen Test keine alleinige Ursache ableiten.

**Begrenzte Wiederholung auf dem gleichen Stand.** Vor dem Start wurde die Liste von `--last-failed` mit allen 47 fehlgeschlagenen Test-IDs und den Titeln, Dateien, Zeilen und Browsern aus dem Gesamtprotokoll verglichen. Es gab keine Abweichung. Mit einem Worker auf CPU 3 und 4 bestanden dieselben 17 Firefox- und 30 WebKit-Fälle in 17,8 min. Die Wiederholung enthielt keine Auslassung. Am Code, an den Erwartungen, Zeitgrenzen und Fehlerfiltern änderte sich nichts. Im vollständigen Lauf und seiner gezielten Wiederholung bestanden somit alle 751 hier ausführbaren Fälle mindestens einmal. Es gab lokal keinen durchgehend grünen Lauf mit zwei Browser-Workern.

## Nachprüfung der Freigabe mit verzögertem Dialogskript

Der [erste vollständige PR-Lauf](https://github.com/Camptower/camptower/actions/runs/52411513781) auf [`f0713f5`](https://github.com/Camptower/camptower/commit/f0713f54624fa2f3950fa99c3b1273038bb7e4e6) war grün. In [Chromium](https://github.com/Camptower/camptower/actions/runs/52411513781/job/162124690626) bestanden 252 der 253 Fälle direkt. „Freigabe öffnet dieselbe Anfrage“ erreichte nach Enter beim Warten auf die Checkbox „Kind“ im modalen Dialog die Zeitgrenze. Der automatische zweite Versuch bestand in 2,2 s. Die [CI-Konfiguration](../../../../.github/workflows/ci.yml#L191-L207) lädt einen Browsertrace nur bei einem fehlgeschlagenen oder abgebrochenen Job hoch. Die genaue zeitliche Abfolge dieses ersten CI-Versuchs ist daher unbekannt.

Ein getrennter lokaler Versuch verzögerte ausschließlich die Antwort für `contextual-dialog.js` auf der Anfrageliste um 480 ms. Beim frühen Enter öffnete der Link die vorgesehene Vollseite mit `?review=3`. Die erste Navigation auf die Liste war nach 148 ms, die Vollseite nach 515 ms protokolliert. Der ursprüngliche Test erwartete dort weiterhin `#review-3:modal`. Er scheiterte mit derselben Meldung wie in GitHub.

Der [Einstieg der Browserprüfung](../../../../tests/e2e/validation_paths.spec.js#L45-L56) wartet nach dem Wechsel zur Zielseite auf `DOMContentLoaded`. Dann sind die per `defer` geladenen Dialogfunktionen eingerichtet. Die Aufzeichnung der POST-Antworten beginnt vor dem Warten. Die Prüfung erwartet weiter den modalen Dialog, die gespeicherten Werte, den Feldfokus, das Ausbleiben privater Adressen und die genaue Folge 422 → 302. Der Test enthält keine künstliche Verzögerung.

Für beide Gegenproben blieb die Verzögerung von 480 ms am Dialogskript aktiv. Der Dialogweg bestand nach dem Ladeereignis. Beim absichtlich frühen Enter öffnete sich die richtige Vollseite ohne POST. Auch nach dem ungültigen Versuch blieb das Formular in diesem Modus. Eine erste Auswertung, die beim Fehler erneut einen Dialog erwartet hatte, war an dieser Stelle zu korrigieren. Die eigenständige Prüfung der Vollseite bestätigte dieselbe Anfrage, den fehlerhaften Wert und Fokus sowie den korrigierten Versuch. Alle bisherigen Prüfaussagen, die Zeitgrenzen und die Anwendung blieben unverändert.

Ohne künstliche Verzögerung bestand der Freigabetest anschließend dreimal in Chromium in 48,3 s. Alle 30 Fälle der betroffenen Datei bestanden in 4,0 min, je zehn in Chromium, Firefox und WebKit. Die Listen der Fälle und Prüfaussagen blieben gleich. Das ist der gezielte lokale Nachweis für die Teständerung.

**Abgebrochener lokaler Lauf.** Vor der Umstellung auf ausschließlich gezielte lokale Prüfungen war ein weiterer Gesamtlauf gestartet. Ruff, Format, Django, die regulären Tests (3.981 bestanden, 71 bestehende Auslassungen und 2.087 Warnungen in 631,06 s) und 33 Migrationstests in 948,33 s waren abgeschlossen. Playwright wurde bei der Umstellung kontrolliert beendet. Bis dahin bestanden 253 Chromium- und 136 Firefox-Fälle. 13 andere Firefox-Fälle erreichten die 30-s-Grenze. Eine bestehende Auslassung, zwei unterbrochene Fälle und 354 noch nicht ausgeführte Fälle sind getrennt zu zählen. Das Teilergebnis ist kein abgeschlossener Browserlauf. Für den neuen Stand führt nur die GitHub-Pipeline die vollständige CI aus.

## Nachprüfung der Position auf der Detailseite

Im [Folgelauf auf `65d7ad6`](https://github.com/Camptower/camptower/actions/runs/52424616573/job/162173066365) bestanden 124 der 125 Firefox-Fälle, darunter die Freigabe. „Position behält die Kennung“ erreichte in beiden Versuchen die Grenze von 30 s beim Lesen der Kennung. Beide Traces zeigen nach Enter einen Dokumentabruf von `/participants/1/charges/new/` mit HTTP 200 und keinen POST. Die Vollseite war geöffnet, während der Test im modalen Dialog suchte.

Der Test wechselt nach der Teilnehmerliste auf die Detailseite. Erst dort richtet [das verzögert geladene Skript](../../../../src/templates/base.html#L20) den [Klickhandler](../../../../src/static/billing/contextual-dialog.js#L317-L331) für „Position buchen“ ein. Mit 480 ms Verzögerung ausschließlich für dieses Skript auf der Detailseite ließ sich der Wartezustand lokal in Firefox reproduzieren. Die [Dialogprüfung](../../../../tests/e2e/validation_paths.spec.js#L187-L219) wartet jetzt auch nach diesem zweiten Seitenwechsel auf `DOMContentLoaded`. Weder die POST-Aufzeichnung noch die Prüfungen, Zeitgrenzen oder Anwendung ändern sich.

Unter derselben Verzögerung öffnete der korrigierte Test den Dialog per Enter. Der Formularabruf erfolgte per Fetch, die beiden POSTs ergaben 422 und 200. Eine getrennte Gegenprobe mit frühem Enter bestätigte den Weg über die Vollseite mit JavaScript. Das Öffnen löste keinen POST aus. Nach Menge null gab es noch keine Position. Auf beiden Wegen blieben Feldfehler, Fokus und ursprüngliche Kennung erhalten. Nach Korrektur gab es je genau eine Position mit Menge 0,25.

Ohne künstliche Verzögerung bestanden alle zwölf gezielten Fälle in 2,0 min. Chromium, Firefox und WebKit prüften jeweils den Positionsdialog, die Vollseite ohne JavaScript, die Wiederholung bei verlorener Serverantwort und die Freigabe per Enter. Der Dateivergleich mit `65d7ad6` bestätigt, dass alle bisherigen Prüfaussagen unverändert sind.

## K6 · Sitzungswechsel in zwei Tabs

Der [Review-Hinweis](https://github.com/Camptower/camptower/pull/845#discussion_r5096514337) ließ sich auf [`ee5b146`](https://github.com/Camptower/camptower/commit/ee5b146d68473a4de2f99102b0af6524bde971a7) nachstellen. Tab A öffnet nach der Anmeldung am Zentralgerät die gesperrten Dienste. In Tab B meldet sich die erste Person ab und eine andere an. Eine Tastatureingabe pro Minute hält den Countdown in B aktiv. Der [Browsertest](../../../../tests/e2e/kiosk_mobile_balance_session.spec.js#L62) steuert die gemeinsame Browseruhr. Die Serveruhr läuft unverändert.

| Zeitpunkt ab der ersten Sperrseite | Vorher | Nachher |
| --- | --- | --- |
| 120 Sekunden | Der alte POST an `/central/kiosk/logout/` scheitert korrekt mit 403. Die Antwort übernimmt den Timer der neuen Sitzung und enthält ein frisches Abmeldeformular. | Der POST scheitert mit 403. [„Formular erneut öffnen“](bilder.md#k6--gesperrte-kioskwege) enthält den Rückweg, aber weder Abmeldeformular noch Timer oder automatische Navigation beim Wiederherstellen der Seite. |
| 240 Sekunden | Chromium protokollierte einen zweiten POST aus A mit 302. B landete beim Neuladen auf der Anmeldung. | Es bleibt bei einem POST. B zeigt nach dem Neuladen weiterhin die zweite Person mit ihrem eigenen Saldo. Der Link in A öffnet denselben Kiosk. |
| Erneuter Aufruf der gesperrten Dienste | Reguläre Abmeldung nach Inaktivität | Nach 119 Sekunden steht der Countdown auf 00:01. Nach einer weiteren Sekunde meldet der gültige POST mit 302 ab. |

Die [Django-Prüfung](../../../../tests/test_kiosk.py#L231) erzwingt die CSRF-Prüfung. Vor der Korrektur scheiterten beide Varianten. Bei einer neuen zentralen Anmeldung war der Timer aktiv, bei einem Wechsel in den privaten Kiosk enthielt die Antwort noch ein Abmeldeformular. Der Test prüft zusätzlich Modus, Identität, den jeweils zulässigen Rückweg, `no-store` und `strict-origin`. Der [Fehlerpfad](../../../../src/config/views.py#L64) gibt den bereits erkannten Formularfehler an den [Kiosk](../../../../src/billing/views.py#L760) weiter. Die Prüfung der Sitzung, des Lagerzugangs und der Berechtigung bleibt erhalten.

Nur der neue Browserfall liest den ursprünglichen POST direkt ohne Service Worker. Mit Worker erreichte Firefox die Anmeldung, lieferte dem Test beim regulären Logout aber nur das Weiterleitungsziel. Das Serverprotokoll bestätigte 302. Der direkte Test prüft beide HTTP-Statuscodes in allen drei Browsern. Die bisherigen Kioskfälle behalten ihre Worker-Konfiguration.

**Gezielte lokale Prüfung.** 32 Django-Fälle und 27 Browserfälle bestanden. Die Bildkontrolle zeigte danach eine leere Zeile im Kopf. Beide Django-Varianten erkannten den leeren Aktionsbereich. Nach seiner Entfernung bestanden die 13 betroffenen Django-Fälle sowie die neun Fälle für den Sitzungswechsel und die beiden Kioskwege in Chromium, Firefox und WebKit. Die Teilmengen sind in den ersten Zahlen enthalten. Django warnte lokal über das fehlende Sammelverzeichnis `src/staticfiles/`. Die Testserver lieferten die benötigten Dateien aus. Die vollständige Prüfung dieser Korrektur läuft ausschließlich auf GitHub.

## Geltungsbereich

Die Kontrolle der offenen Änderungen auf GitHub ergab am 28.12.2026 um 23:29 UTC keine weitere Überschneidung. [#844](https://github.com/Camptower/camptower/pull/844) betrifft `docs/README.md` und die Offline-Architektur. Die offenen PRs #821 bis #826 ändern nur Abhängigkeitslisten. Die Übernahme von #842 und #843 sowie der Vergleich der betroffenen Dateien sind oben dokumentiert.

Die Ergebnisse gelten für die aufgeführten lokalen Routen, Rollen, Beispieldaten, virtuellen Fenster und Browser. Die [gemeinsamen Prüfgrenzen](../../ui-audit.md#gemeinsame-abnahme) gelten weiter. Ein emulierter Browser belegt weder das Öffnen auf einem bestimmten iPhone noch das Verhalten einer echten Bildschirmtastatur, Vorlesen, Systemdialoge, Android-Zurück-Geste, Hardware-Schlüssel, Installation oder Zustellung per System-Push. Geprüft wurden berechnete Stile, DOM-Zustand, Fokus, Bedienung und gespeicherter Stand. Es gab keine echten Registrierungen, produktiven Konten, externen E-Mails oder Push-Nachrichten, Zahlungen oder Änderungen an einem laufenden Lager. Die mitgelieferten Bilder und die Messwerte verwenden ausschließlich synthetische Beispiele.

Der Abschluss der GitHub-Prüfungen steht mit dem genauen Commit und den Links zu den einzelnen Läufen in der [Beschreibung von PR #845](https://github.com/Camptower/camptower/pull/845). Die sechs Befunde behalten bis zur geprüften Übernahme auf Main den Status „In Arbeit“.
