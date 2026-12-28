# N9 · Prüfbericht

Zum [Vergleich der Oberflächen](README.md) gehören die [Gegenprobe auf Main](gegenprobe-main.csv), [42 bestätigte Abläufe](versuche.csv) und [60 Messungen](messungen.csv). Ausgangspunkt ist [Main 3e763b9](https://github.com/Camptower/camptower/commit/3e763b9e2211c51fed5309ed8b3e15159f65fd11). Alle Schreibproben verwendeten lokale, getrennte Datenbanken und synthetische Ziele. Die Angaben zu Aufträgen beziehen sich auf die gespeicherten Datensätze vor jeder Zustellung.

## Fehler zuerst nachweisen

| Prüfpunkt | Vor der jeweiligen Korrektur | Ergebnis im Entwurf |
| --- | --- | --- |
| [Informationen und Rechnungen](../../../../tests/test_email_delivery.py) | Auf Main scheiterten 21 von 28 gezielten Fällen. Bereits die beiden ersten Chromium-Proben fanden 36 vorausgewählte Personen statt null. | Kein Ziel und kein Kanal sind vorgewählt. Auswahl und Abwahl ändern nur den Entwurf. Eine unvollständige, abgelaufene oder veränderte Bestätigung erzeugt keinen Auftrag. |
| [Kanal, Geräte und Aushang](../../../../tests/test_notifications.py) | Auf Main scheiterten 10 von 16 gezielten Fällen. Der Weg ohne E-Mail endete im Browser vor der Bestätigung. | Eine erreichbare Registrierung genügt bei „Nur Push“. Kanal oder Aushang wechseln, Gerät ersetzen oder abmelden und Lager wechseln verlangen eine neue Prüfung. |
| [Gleichzeitige Bestätigung](../../../../tests/test_security_concurrency.py) | Der neue PostgreSQL-Test scheiterte auf Main. In drei zusätzlichen Wiederholungen ergaben zwei gleichzeitige POSTs je zweimal HTTP 302 und je zwei Versandaufträge, E-Mails und Aushänge. | Dreimal HTTP 302 und 200 pro Paar. Je ein Auftrag, eine vorgemerkte E-Mail, ein Aushang und kein Push. Auch nach dem Zurückschreiben einer älteren Sitzung bleibt die Vorschau verbraucht. |
| Weitere Negativproben während der Arbeit | Zunächst scheiterten 7 von 20 Fällen zu Geräteberechtigung, Schlüsseln, Sitzung und Zeitgleichheit, dann 5 von 23 zu Lagerjahr, Namen und unvollständiger Bestätigung. Bei vorübergehend gesperrtem E-Mail-Versand oder nicht erreichbaren Zielen scheiterten 4 von 7 Fällen. | Nach der Korrektur waren alle drei Gruppen grün. Das Wiederherstellen der Adresse, der Registrierung oder des Kanals reaktiviert die abgelehnte Bestätigung nicht. Zwei getrennt geprüfte Aufträge in derselben Sekunde bleiben unterscheidbar. |
| [Bedienung](../../../../tests/e2e/manual_email.spec.js) und [Offline-Rückweg](../../../../tests/e2e/pwa.spec.js) | Der Tabellenfilter war 40 px hoch. Die mobile Statusbeschriftung war 7 px breiter als ihre Spalte. Alle drei Prüfungen der neuen Cachekennungen scheiterten vor dem Versionswechsel. | Der Filter hat mindestens 44 px Höhe. Enter darin bewirkt keinen POST. Die kurze Beschriftung passt. Geprüft werden die exakten drei Cachekennungen sowie der Abruf nach dem Wechsel in den Offlinebetrieb. |

## Was die Bestätigung abdeckt

- **Gültigkeit.** Die neueste Vorschau je Sitzung und Lager bzw. Lauf gilt höchstens eine Stunde. Die signierte Prüfung umfasst Benutzer, Lagername und Jahr, Formularwerte, Empfängerzuordnung und je nach Kanal die tatsächlichen Registrierungen. Die Laufversion steckt im Dateinamen. Ein anderer Benutzer, eine fremde Auswahl, fehlende Berechtigung, ungültiges CSRF-Token, abweichende Inhalte, mehrere Aktionen, fehlende oder ungültige Vorschau und Wiederverwendung führen zu keinem neuen Auftrag. Der Rollenentzug führt zur Anmeldung, eine fehlende CSRF-Freigabe zu HTTP 403.
- **Einmalige Verwendung.** [Migration 0116](../../../../src/billing/migrations/0116_manual_dispatch_preview.py) speichert nur eine abgeleitete Kennung, einen Zufallswert und ein Ablaufdatum. Ein bedingtes Löschen verbraucht die Freigabe. Eine ältere Registerkarte darf eine jüngere Vorschau weder bestätigen noch ersetzen, indem sie die alte Bestätigung absendet. Nach einer abgewiesenen Zustandsänderung ist eine neue Vorschau nötig.
- **Ziele und Fehlerfall.** Die [Versanddienste](../../../../src/billing/email_delivery.py) gleichen die Zuordnung beim Speichern nochmals ab. Ändert sich ein Gerät während der Vormerkung oder bleibt die Zahl der vorgemerkten Push-Nachrichten hinter der geprüften Zahl zurück, bleibt auch kein E-Mail-Auftrag oder Aushang aus diesem Versuch zurück. Die [Geräteauswahl](../../../../src/billing/notifications.py) berücksichtigt das Lager, die Freischaltung, aktive Personen und Begleitpersonen, die Anbieterregeln und die bestehenden Obergrenzen. Die Vorschau nennt keine Endpunkte. Ohne erreichbares Gerät weist sie auf die fehlende Reichweite hin. Ein ausdrücklich mitgewählter Aushang bleibt eine eigene Wirkung im ganzen Lager.
- **Rechnungen.** Vorgemerkte und in Bearbeitung befindliche Rechnungen blockieren die Auswahl. Der bisherige Versandstatus gehört zum geprüften Stand. Bereits versendete Rechnungen verlangen weiterhin die ausdrückliche Wiederholungsbestätigung. Der bestehende Test für eine geänderte Adresse erreicht mit gewähltem Kanal weiterhin den Abgleich der Zuordnung. Die PDF-Vormerkung bleibt an den unveränderlichen Abrechnungsstand gebunden.

## Lokale Gegenproben

Am 28. Dezember 2026 bestand `npm run test:local` im zweiten vollständigen Lauf alle sechs Schritte. Beim Abgleich vor dem Commit waren die 24 Dateien unter `src/` und `tests/` gegenüber dem Start beider Läufe unverändert. Die separate Prüfung mit `.venv/bin/python -m mypy src` war ebenfalls erfolgreich.

| Prüfung | Ergebnis |
| --- | --- |
| Reguläre Python-Tests mit vier Workern und serielle Migrationen | 3.906 bestanden, 71 durch Backend oder Testart bedingte Ausnahmen und 2.023 Warnungen in 391,98 s. Zusätzlich alle 33 Migrationstests in 552,22 s. Im separaten [Abdeckungslauf](#ausgeführte-anweisungen-und-verzweigungen) enthielt die Warnungsbilanz zusätzlich zwei Hinweise auf offene SQLite-Verbindungen. |
| Vollständiger Playwright-Lauf mit zwei Workern | Alle 699 Fälle bestanden in 45,4 Minuten, je 233 in Chromium, Firefox und WebKit. Keine Wiederholungen innerhalb des Laufs. Die Rücknahme des Partneressens dauerte in WebKit 31,9 s, der SMTP-Fall 17,1 s. |
| E-Mail, Benachrichtigungen, Rollen, Teilnehmerbereiche und -einträge sowie Frühstück unter SQLite | 426 bestanden, 349 Warnungen. Die bereits korrigierten Fälle A7 und N2 bleiben Kontrollfälle. |
| PostgreSQL 17.12 · Parallelzugriffe und Sicherheit nach dem [CI-Workflow](../../../../.github/workflows/ci.yml) | 86 bestanden, eine bestehende Probe für andere Datenbanken ausgenommen, 24 Warnungen. Die gesonderte Reihe zu Versand, PWA, Aufbewahrung, Betreiberregeln, Push-Wiederherstellung und mobilen Formularen ergab 335 bestandene Fälle und 231 Warnungen. |
| Migration unter PostgreSQL | 32 bestanden. Ein bestehender Test für SQLite-Rundungsverhalten ist SQLite vorbehalten. Zusätzlich 0115 → 0116 → 0115 → 0116 auf beiden Datenbanken. Der synthetische ausstehende Versand blieb erhalten, eine Vorschau ließ sich je Geltungsbereich nur einmal speichern und kam nach dem Rückbau nicht wieder. |
| Positionsbericht mit 100.000 Einträgen | Beide separaten Leistungstests bestanden. Optimierte Ausführung im Median bei SQLite 1,222 s und PostgreSQL 1,076 s. Das sind lokale Messungen. |
| Qualität | Ruff ohne Befund, Formatprüfung für 738 Dateien bestanden, mypy ohne Fehler in 255 Quelldateien. Django-Systemprüfung, Migrationsabgleich und Abgleich des Playwright-Images mit dem Lockfile erfolgreich. Alle neun direkten Node-Tests bestanden. |
| Gezielter Playwright-Lauf mit zwei Workern, ohne Wiederholung | 75 von 75 bestanden in 6,0 Minuten. Je Engine 16 Versandfälle, ein vollständiger SMTP-Test mit beiden Formularen, fünf N2-Fälle, zwei Frühstücksfälle und eine Offlineprobe. |
| Ergänzende UI-Kontrollen in Chromium, Firefox und WebKit | Je Engine zwei leere Versandlisten ohne JavaScript. Bei gültigem Inhalt und Kanal löste Enter im Betreff keinen POST aus. Für [A7](../../ui-audit.md#nachprüfung-von-a7) als Leitung und Bearbeitung über die Teilnehmerliste zur Buchungs- und Zahlungshistorie. 30 Seitenabrufe mit HTTP 200. Bei einem fehlenden Bearbeiter stand jeweils „System“. Sechs native Rückfragen als Leitung abgebrochen, keine Wiederherstellungsaktion für die Bearbeitung und keine Änderung. |
| Zusätzliche Rollenprobe bei deaktivierter E-Mail | Bearbeitung mobil und Essensverwaltung am Desktop, jeweils mit und ohne JavaScript in allen drei Engines. Die Warnung verlinkte keine geschützten Einstellungen. Nach Auswahl einer Person ohne E-Mail-Adresse erschien ein Gerät. Zwölf Vorschauen ohne Auftrag, danach zwölf Bestätigungen mit je einem Push im Status `pending`. E-Mail- und Aushangszähler blieben unverändert. Im HTML erschienen weder Zieladressen noch Geräteendpunkte. |

Die Datenbanken der Browser-Worker sind getrennt. Auf Main ließ sich im selben Worker nach dem Frühstücksfall ein ungültiger Kiosk-Zugang beim PWA-Test reproduzieren. Der Frühstücksfall wechselt das aktive Lager. Die Offlineprobe erhält deshalb wie die Teilnehmerproben eine eigene Serverinstanz. Die Prüfungen der Installation, Cacheinhalte und Offlineziele bleiben erhalten.

Bei einem früheren Lauf parallel zu beiden Leistungstests bestand der SMTP-Fall in WebKit das 30-Sekunden-Limit nicht. Bei der Fehleraufnahme kam die in [#836](https://github.com/Camptower/camptower/issues/836) beschriebene CSP-Meldung hinzu. In der gezielten Wiederholung ohne parallele Benchmarks dauerte dieser Fall 16,8 Sekunden. Keine Änderung an Fristen, Fehlerfiltern, Sicherheitsrichtlinien oder dem optionalen Bildmodus.

Beim ersten vollständigen Lauf mit `npm run test:local` bestanden 698 von 699 Browserfällen, darunter alle 48 neuen Versandfälle und die drei SMTP-Proben. In WebKit erreichte [die Rücknahme eines Partneressens](../../../../tests/e2e/fliegerlager.spec.js#L2397) das 90-Sekunden-Limit. Laut Trace brach der zweite POST auf `/kiosk/logout/` nach 18 ms ab. Die Anmeldung begann 21 ms nach diesem POST und führte zum noch angemeldeten Kiosk zurück. Dort fehlte die erwartete Teilnehmerauswahl. Der Fehler ließ sich mit einem Worker in je drei isolierten Läufen auf Main und im Entwurf nicht wiederholen. Alle zwölf Abmeldungen ergaben HTTP 302. Der Kiosktest blieb unverändert.

Lokal lief Playwright 1.66.0 wie im Lockfile festgelegt. Die Hostprüfung über `/sbin/ldconfig` fand die lokal bereitgestellte `libGLESv2` nicht. Die Bibliotheksauflösung der GTK- und WPE-Programme wurde separat geprüft. `PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1` übersprang lokal die Host-Vorprüfung. Der Prüfumfang der Browser blieb unverändert. Firefox benötigte für den Start der Browser-Sandbox Zugriff auf `/proc/self/uid_map` außerhalb der schreibgeschützten Dateisandbox.

## Bestand und Prüfaussagen

| Zählung | Main | Entwurf | Unterschied |
| --- | ---: | ---: | --- |
| pytest-Module / Testfunktionen | 177 / 2.632 | 177 / 2.652 | 20 Funktionen in drei bestehenden Modulen |
| Mit Parametern gesammelte pytest-Fälle | 3.952 | 4.010 | 34 zu E-Mail, 23 zu Benachrichtigungen, einer zu gleichzeitigen Bestätigungen |
| Python-`assert` / Aufrufe von `raises` | 11.580 / 459 | 11.744 / 459 | 87, 73 und 4 zusätzliche Assertions in denselben drei Modulen |
| Playwright-Dateien / Testdeklarationen | 39 / 185 | 40 / 191 | Sechs Deklarationen in [manual_email.spec.js](../../../../tests/e2e/manual_email.spec.js) |
| Browserfälle insgesamt / je Engine | 651 / 217 | 699 / 233 | Je 16 zusätzliche Fälle, alle mit `@cross-browser`. Damit umfasst diese Auswahl je Engine 109 statt 93 Fälle. |
| Playwright-`expect` | 2.336 | 2.432 | Alle 96 zusätzlichen Erwartungen gehören zum Versand. |

Für pytest wurden die gesammelten Testnamen einschließlich der Parameter verglichen. Vier Namen haben geänderte Parameter. Die Kennungen im [Cachetest](../../../../tests/test_pwa.py) steigen von 97/95/94 auf 98/96/95. Das Weiterleitungsziel der Bearbeitung wechselt in der [Rollenprobe](../../../../tests/test_email_delivery.py) von der geschützten Auftragsseite zur erreichbaren Lagerübersicht. Die Prüfung des Ziels und der eingeschränkten Adresssicht bleibt erhalten. Für Playwright wurden die Namen einschließlich Projekt und Datei ohne die verschobenen Zeilen- und Spaltennummern verglichen. Kein bisheriger Browserfall fehlt.

Die statische Gegenprobe vergleicht je Datei die Python-Assertions im Syntaxbaum und die Zeilen mit `expect`, `expect.soft` oder `expect.poll` in den Browserdateien samt ihrer Häufigkeit. Alle bisherigen Prüfaussagen sind enthalten. Schleifen und Parametrisierung zählen bei dieser Messung je Fundstelle einmal.

## Ausgeführte Anweisungen und Verzweigungen

Die Vergleichsläufe nutzten Python 3.13.5, coverage.py 7.18.1, jeweils eine isolierte SQLite-Datenbank und die [Abdeckungseinstellungen des Projekts](../../../../pyproject.toml). Die zwei JSON-Berichte wurden pro Revision mit folgenden Aufrufen erzeugt. Für die getrennten Prozesse gab es je eine eigene `COVERAGE_FILE`.

```bash
.venv/bin/python -m pytest -n 3 --dist=loadfile --ignore=tests/test_migrations.py \
  --cov=src/billing --cov-branch --cov-report=json:regular.json -q -rs
.venv/bin/python -m pytest tests/test_migrations.py \
  --cov=src/billing --cov-branch --cov-report=json:migrations.json -q -rs
```

| Regulärer Lauf · ausgeführt / gesamt | Anweisungen auf Main | Im Entwurf | Zweige auf Main | Im Entwurf |
| --- | ---: | ---: | ---: | ---: |
| `email_delivery.py` · gemeinsame Vormerkung und Statusabgleich | 357/372 | 371/386 | 98/116 | 106/124 |
| `email_forms.py` · Entwurf, Auswahl und Pflichtkanal | 133/138 | 139/144 | 52/56 | 56/60 |
| `email_views.py` · Vorschau, Freigabe, Fehler und Rückwege | 170/180 | 205/206 | 39/44 | 48/50 |
| `models.py` · einmalige Freigabe | 1.914/2.055 | 1.920/2.061 | 299/384 | 299/384 |
| `notifications.py` · Auflösung und Abgleich der Geräte | 380/431 | 397/447 | 137/184 | 142/188 |
| `push_endpoints.py` · gemeinsame Anbieterprüfung | 50/55 | 55/60 | 15/18 | 17/20 |
| `pwa_views.py` · Versionswechsel | 26/26 | 26/26 | 0/0 | 0/0 |
| `templatetags/billing_format.py` · vorhandene Rollenprüfung im Menü | 60/68 | 61/68 | 6/6 | 6/6 |
| **Gesamtes Paket `src/billing`** | **18.225/19.875** | **18.309/19.948** | **5.157/6.278** | **5.185/6.302** |

Die Zeilenzuordnung vergleicht unveränderte Bereiche je Datei mit `SequenceMatcher(autojunk=False)`. Ein Zweig ist vergleichbar, wenn beide Endpunkte zugeordnet werden können. Bei negativen Zielnummern bleibt das Vorzeichen erhalten. Für alle so vergleichbaren und zuvor ausgeführten Anweisungen und Zweige gab es **null Verluste**. Zusätzlich wird der vorhandene Filter `can_manage_meals` in Zeile 63 ausgeführt. In neu geschriebenen oder verschobenen Bereichen stehen 105 ausgeführten alten Anweisungen 188 neue gegenüber, bei Zweigen 37 alten 65 neue. Einschließlich des Filters ergibt das 84 weitere ausgeführte Anweisungen und 28 weitere Zweige.

Die bisher nicht erreichte Rückgabe bei einem verschwundenen Lager in `queue_information_push_batch` bleibt im regulären Lauf außerhalb der Messung. Eine gesonderte lokale Probe mit fehlendem Lager, leerer Auswahl und lagerfremder Person ergab jeweils null Push-Aufträge. In `email_views.py` betreffen die verbliebene Anweisung und die zwei fehlenden Zweige die unveränderte Einrichtung des E-Mail-Kontos.

| Vergleichslauf | Main | Entwurf |
| --- | ---: | ---: |
| Regulär | 3.849 bestanden, 70 übersprungen, 1.968 Warnungen | 3.906 bestanden, 71 übersprungen, 2.025 Warnungen |
| Migrationen seriell | 33 bestanden | 33 bestanden |
| Anweisungen im separaten Migrationslauf | 2.492/19.875 | 2.498/19.948 |
| Zweige im separaten Migrationslauf | 9/6.278 | 9/6.302 |

Die sechs zusätzlichen Anweisungen im Migrationslauf stammen aus der Modelldefinition und der Definition der Anbieterprüfung. Die Migrationen selbst sind wie auf Main von der Zeilenmessung ausgenommen. Die beiden Läufe werden wegen gemeinsamer Ausführungspfade nicht addiert. Von den 71 Ausnahmen unter SQLite entfallen 39 auf die PostgreSQL-Demobindung, 23 auf die PostgreSQL-Semantik, vier auf Parallelzugriffe, vier auf Zeilensperren und eine auf den separat ausgeführten Leistungstest. Die Zunahme um eins ist die neue Prüfung der doppelten Bestätigung, die im PostgreSQL-Lauf ausgeführt wurde.
