# Lokale Probe des Vereinsstacks

[Entscheidung und offene Abnahmen](../../docs/architecture/tenant-stack.md) · [Prüfplan](../../docs/architecture/tenant-verification.md)

Nur für einen **wegwerfbaren lokalen Linux-Docker-Host**. Ein isolierter Versuch an zwei synthetischen Vereinen. Kein Bestandteil des Startpfads, kein Produktionsimage und keine Anweisung zur Umstellung einer Installation.

## Reproduzieren

Aus der Repository-Wurzel mit der Projektumgebung (Python 3.13 und [bestehende Pakete](../../requirements.txt)), lokalem Docker mit BuildKit und Zugriff auf die Container-PIDs in `/proc` ausführen. Nur zum Vorbereiten des Images sind die Basisimages, die Python-Pakete und das öffentliche CA-Bündel des Buildhosts nötig. Für den Test keine `PG*`-Variablen setzen. Der Runner verwendet ausschließlich den lokalen Docker-Socket und eine neu erzeugte, private PostgreSQL-Socketadresse. Er nimmt keine fremden Verbindungsdaten an.

```bash
unset DOCKER_CONTEXT DOCKER_HOST DOCKER_TLS DOCKER_TLS_VERIFY DOCKER_CERT_PATH
docker --host=unix:///var/run/docker.sock pull postgres:16-alpine
docker --host=unix:///var/run/docker.sock build \
  --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt \
  -f experiments/tenant-stack/Dockerfile -t localhost/camptower-stack-lab:local .
.venv/bin/python experiments/tenant-stack/run.py --measure
```

Ohne `--measure` entfallen die neun Lastfenster. Erwartet wird am Ende `PASS, disposable cluster removed`. Der Runner erstellt ein internes Docker-Netz ohne veröffentlichte Ports, nur temporäre Schlüssel, Sitzungen, Datenbanken und Dateien. Er entfernt seine markierten Container samt anonymen Volumes, Netz und Arbeitsverzeichnis beim Verlassen. Die Images bleiben lokal. Bei hartem Abbruch nur die Ressourcen der betroffenen zufälligen `ctlab.run`-Kennung prüfen. Nie globale Aufräumbefehle verwenden.

- [run.py](run.py) provisioniert und prüft. Allein der Testtreiber ist privilegiert. Die [Labor-Tabellen](schema.sql) entstehen nach den unveränderten Django-Migrationen. [Rechte](grants.sql) decken nur die geübten Originalpfade ab.
- [runtime.py](runtime.py) bindet die WSGI-Anwendung pro Verein an DB, Host, Generation und eine markierte Testdatei. Die beiden internen HTTPS-Dienste verwenden gegenseitiges TLS. Der Testoperator braucht Zertifikat und Passwort. Die Freigabe ist ein Online-Abgleich über `/self`. Der interne Testpfad `POST /probe/` erzeugt einen fiktiven Auftrag mit fünf Outbox-Einträgen. Es gibt keine Teilnehmerbuchung und keine Zahlung. Das schreibgeschützte Webimage benötigt keinen administrativen Gunicorn-Socket.
- [worker.py](worker.py) nutzt je Familie eine DB-Rolle, eine Clientidentität und einen separaten Fortschrittsnachweis. Der Supervisor gibt jedem Kind nur seinen Anteil per Pipe. Jedes Kind läuft unter eigener UID ohne zusätzliche Gruppen und prüft, dass es den Startkanal des Supervisors nicht mehr öffnen kann. Der Einprozessvergleich hält dagegen alle fünf Konfigurationen im selben Adressraum. Er führt ausschließlich die synthetische Last aus.

**Übergabe der Testzugänge.** Einmalige Befehle lesen von der Standardeingabe. Für Dauerläufer bindet der Treiber pro Container einen eigenen Unix-Socket in einem privaten Verzeichnis ein. Er schließt ihn vor der Übergabe an den letzten Leser. Für Gunicorn sind genau zwei Leser vorgesehen, für den Supervisor einer. Bei Ersatz eines Webprozesses muss der Treiber den Webcontainer neu starten und die Zugänge neu übergeben. Die Startkonfiguration liegt in keiner Hostdatei. Portal und Register verlangen mindestens TLS 1.3 und ein gültiges Clientzertifikat.

## Was die Einzelinstallation heute tut

[Compose](../../docker-compose.yml) und [Portainer-Vorlage](../../deploy/docker-compose.example.yml) sind als YAML gleich. Sie starten **sieben** Dauerläufer, optional acht. `storage-migrate` übernimmt einmalig alte Persistenzpfade. Das [Inventar der 90 Umgebungsvariablen](../../docs/runtime-settings.md#inventar-und-erweiterte-einstellungen) beschreibt die Einzelinstallation auf `24ebcba`.

| Dienst | Tatsächliche Aufgabe und Abhängigkeit |
| --- | --- |
| `app` und `db` | PostgreSQL im internen Netz. Nach Speicherübernahme und DB-Start erledigt der [App-Entrypoint](../../docker/app-entrypoint.sh) Schlüssel, Migration, Rollen und statische Dateien. Gunicorn startet zwei Worker mit je zwei Threads. Die App sieht Medien, Backups, VAPID und das Updater-Token. |
| `updater` | Wartet auf die App. [Deployment-Agent](../../deployment_agent.py) mit Portainer-Zugriff, DB-Dump, Sicherungsverzeichnis und Zustand. Derselbe Bearer schützt Installation und Archivaufruf. |
| `daily-settlement-backup` | Wartet zusätzlich auf den Updater. Standardmäßig abgeschaltet, Prüfung alle 300 s. Erstellt bei Fälligkeit einen [Abrechnungsstand](../../src/billing/daily_settlement_backups.py) für das aktive Camp und fordert ein Archiv an. |
| `email-worker` | [Mail-Outbox](../../src/billing/email_delivery.py), 25 Einträge je Durchlauf, 10 s Pause, stündliche Bereinigung. SMTP oder Cloudflare, Empfängerregeln und Anhänge berücksichtigen. |
| `push-worker` | [Planung, Versand und Bereinigung](../../src/billing/notifications.py), 50 Einträge, standardmäßig alle 60 s. Liest die Regel auch bei deaktiviertem Kanal erneut. Braucht VAPID für den Versand. |
| `account-recovery-worker` | [Öffentliche Anfragen](../../src/billing/account_recovery.py) auflösen, Tokens und Mail- oder Push-Aufträge anlegen, Artefakte und Sitzungen bereinigen. 25 Einträge, 10 s Pause. Hat auch Zugriff auf VAPID. |
| `consent-publication-notice-worker` | Optionales Profil `consent-notices`, 300 s, fünf Jobs und Empfängerchargen von 25. Eigener Versand mit fünfminütiger Übernahmefrist. Erbt den App-Entrypoint und die allgemeine `DATABASE_URL`. |

Die vier regulären Hintergrunddienste überspringen den Entrypoint und fallen von `WORKER_DATABASE_URL` auf `DATABASE_URL` zurück. Alle fünf warten auf App und DB, ihre Container-Healthchecks sind aus. `restart: unless-stopped` erkennt keinen hängenden Versand.
**Reproduzierbarer Archivfehler.** Dem Tagesdienst fehlen in beiden Vorlagen `UPDATE_AGENT_URL` und `UPDATE_AGENT_TOKEN`. Zwei Versuche erzeugten je Testverein einen Abrechnungsstand und zwei Fehlermeldungen vor dem [Archivaufruf](../../src/billing/deployment_updates.py). Ein Abbruch im Zustand `RUNNING` hat zudem keine automatische Übernahmefrist. Künftig den Tagesabschluss mit Camp, Datum und Zeitzone eindeutig planen, den Stand wiederverwenden und einen reinen Archivauftrag quittieren lassen. Kein Installations-Token an den Timer geben.

## Was geprüft wird

| Probe | Ergebnis und Aussagegrenze |
| --- | --- |
| Einstieg | Zwei frische Datenbanken durchlaufen `migrate` und `bootstrap_roles`. Jeweils ein Camp mit ID 1, gleicher Benutzername und Dateiname, eigene UUID, eigener Anzeigename und eigene Domain unter `.test`. Über Gunicorn mit zwei Workern und je zwei Threads auf privatem Unix-Socket funktionieren Loginseite, Kiosk-POST mit CSRF und PIN sowie Recovery-Anfrage. Die Loginseite ist kein vollständiger Browser-Login. Falscher Host, Weiterleitungs- oder Tenant-Header scheitern. |
| Rollen | 16 Dienstrollen mit erfolgreicher eigener Verbindung. Je vier fremde DB-Ziele abgewiesen, darunter die jeweils andere Vereins-DB und `control`. Dazu je ein verweigerter Rollenwechsel, DDL und Änderungsversuch der Bindung bzw. Leseversuch der fremden Kontrolltabelle. Zusammen **112 Ablehnungen**. Alle zehn Workerrollen sehen und ändern per Zeilenschutz ausschließlich die eigene Queue. |
| Betreiber | Getrennte Prozesse und DB-Rollen für Portal und Register in einer gemeinsamen `control`-Datenbank. Passwort oder Zertifikat allein reichen nicht. Auch der authentisierte Testoperator kann weder Vereinsstatus abrufen noch Vereine auflisten oder Support starten. Das simuliert zwei Faktoren an einem Testendpunkt. Es gibt keine produktive Anmeldung, Delegation oder Schlüsselverwaltung. |
| Portal gestoppt | Beide Vereine erreichen ihre echten Django-Einstiege. Recovery erzeugt pro Verein einen Mailauftrag, der Mailbefehl genau eine Nachricht mit richtiger Zieladresse und eigener Domain im Speicher. Die Originalbefehle für Push, Einwilligung und Tagesabschluss laufen deaktiviert bzw. ohne fällige Datensätze. Ihre positiven Fachpfade haben eigene [Einzeltests](../../tests/TEST_MAP.md). |
| Register gestoppt | Bei beiden Vereinen HTTP 503 für Kiosk-POST, Loginseite und neue Testaufträge. `/healthz/` bleibt 200. Fünf bereits eingereihte Jobs warten ohne Zustellbeleg und laufen nach erneuter Freigabe. Fünf weitere starten mit sieben vergeblichen Prüfungen und bleiben nach der achten gesperrt. Falsche Generation, alte Revision, zukünftiger Beginn, Ablauf und Sperre verhindern neue Aufträge. Worker von A verweigern die UUID von B und eine alte Generation. |
| Fortschritt | Pro Familie Alter der letzten Prüfung, Überfälligkeit, Alter des letzten Erfolgs, höchster Versuch, Fehler- und Klärungsbestand. Eine absichtlich gesperrte Mailzeile fällt bei fünf frischen Prüfzeiten als einzig überfällige auf. Vier andere Jobs enden vor Freigabe der Sperre. Danach verarbeitet Mail den Rückstand. |
| Wiederholung | Je Familie erster Fehler mit Erfolg im zweiten Anlauf, dauerhafter Fehler nach drei Versuchen, unklarer Ausgang sofort gesperrt. Absturz nach Annahme vor Quittierung einmal beim ersten, einmal beim letzten Versuch. Zehn Kindprozesse enden kontrolliert mit 75 und werden neu gestartet. Ein eindeutiger Empfangsbeleg je Auftrag und Familie. Die Attrappe speichert dafür eine separate Transaktion in derselben Vereins-DB. Keine Garantie für externe Provider. |
| Konkurrenz | Eine wiederholte Anfrage mit gleichem Inhalt erhält 200, abweichender Inhalt 409. Zwei Supervisoren verarbeiten gemeinsam 25 Aufträge mit 125 einzelnen Wirkungen. `SIGTERM` während fünf laufender Jobs lässt alle abschließen. Ein zwischen Stopp und Ersatz eingestellter Auftrag überlebt den Containerwechsel. |

**Grenzen ab Main `69fc97d`.** Mit den früheren Laborrechten lieferten beide Loginseiten HTTP 500. Nur Web und Recovery erhalten unter den Anwendungsrollen Leserechte auf die vier von [`branding.current()`](../../src/billing/branding.py) abgefragten Spalten. Der Test prüft die effektiven Spaltenrechte und fehlende Schreibrechte sowie den eigenen Vereinsnamen im Seitentitel und in der lokalen Recovery-Mail. Die Logo-Binärdaten bleiben diesen Rollen verschlossen. Die separate Sicherungsrolle liest weiterhin die gesamte eigene DB.

Die Migrationen legen auch Tabellen für [PWA-Anfragen](../../docs/architecture/offline-betrieb.md) und [DATEV-Revisionen](../../docs/finance-export.md#datev-einrichten) an. Die Probe stellt keine Kataloge aus und legt keine Kontierungen an. Der HTTP-Einstieg erlaubt weder die Offline-API noch die Profilpflege oder Logoauslieferung. Ein erfolgreicher Restore leerer Tabellen belegt keine Wiederaufnahme offener PWA-Vorgänge oder historischer DATEV-Exporte.

**Gefundener Fehler im Labor.** Ein Zwischenlauf lieferte alle 125 Belege, brauchte aber zusätzliche Übernahmen. Eine separate PostgreSQL-Probe reproduzierte den Fall mit zwei Verbindungen und einer kurz gesperrten Zeile. `SKIP LOCKED` übersprang den gerade selbst übernommenen Auftrag bis zum Fristablauf. Jetzt gilt es nur für die Auswahl neuer Arbeit. Der Eigentümer wartet begrenzt auf die eigene Zeile und prüft erst dann die Freigabe. Die Regression hält alle fünf Familien nach der Übernahme an. Ohne Widerruf entstehen fünf Belege im ersten Versuch, mit Widerruf während der Sperre keiner.

Die verkürzten **Laborzeiten** sind 100 ms im Leerlauf, 500 ms für Prüfmeldungen, drei Sekunden Übernahmefrist, 200 und 400 ms Fehlerpause. Bei unklarem Registerstand erfolgt eine getrennte erneute Prüfung nach 1, 2, 4 und dann maximal 8 Sekunden. Nach acht fehlgeschlagenen Prüfungen bleibt der Fall zur Klärung gesperrt. Der Supervisor erlaubt höchstens drei Neustarts je Kind mit wachsender Pause.

## Betriebsgrenzen der bestehenden Pfade

- `run_email_worker`, `run_push_worker` und `run_account_recovery_worker` übernehmen verwaiste Arbeit nach 15 Minuten. Die Kanäle haben eigene Wiederholungsregeln. Der [Push-Test](../../tests/test_notifications.py) zeigt, dass die Wiederholung nach Annahme denselben Einmalnachweis nutzt. Das schließt eine zweite Anzeige beim Empfänger nicht aus. Beim [Einwilligungsversand](../../src/billing/consent_publication_notifications.py) gelten eigene Regeln für verwaiste Zustellungen.
- Der [Updater](../../deployment_agent.py) erzeugt vor dem Update einen SQL-Dump und für den Tagesabschluss ein Archiv mit Dump und bereitgestellten Exporten. Verschlüsselung hängt von der Konfiguration ab. Es fehlt eine vollständige Sicherung der privaten Medien. [`pg_dump`](https://www.postgresql.org/docs/16/app-pgdump.html) erfasst eine Datenbank. Rollen separat rekonstruieren. Auch das [manuelle Sicherungsskript](../../scripts/postgres-backup.sh) erzeugt eine komprimierte SQL-Datei. Das [Restore-Skript](../../scripts/postgres-restore.sh) verlangt eine ausdrückliche Bestätigung.
- Die [Release-Prüfung](../../.github/workflows/release.yml) sichert die zusammengehörigen App- und Updater-Digests. Die Rücknahme der Image-Zeiger allein stellt keine Daten wieder her. Bei [Wiederherstellung](../../docs/release-security.md) alle Anwendungen und Worker aus den geprüften Digests neu erstellen. Start eines alten Containers kann erneut migrieren. Im Versuch bleibt der gesamte produktive Releasepfad unverändert.

## Vergleichsmethode

Am 30.12.2026 auf Linux x86-64 (AMD EPYC 9V74, Kontingent 4 CPU-Kerne und 16 GiB), Docker 29.9.2 rootless mit `vfs`, PostgreSQL 16.16, Python 3.13.18, Django 6.1.4, psycopg 3.3.11, Gunicorn 27.0.1. `CgroupDriver=none` verhindert belastbare Einzellimits über Docker. [Hinweise zu rootless Docker](https://docs.docker.com/engine/security/rootless/tips/#limiting-resources).

**Gleiche Arbeit für alle drei Varianten.** Das gemeinsame Fundament umfasst DB, Portal und Register. Je Verein ein Webcontainer und fünf aktiv geprüfte Warteschlangen. Die Referenz verwendet fünf getrennte Workercontainer. Sie ist ein normierter Vergleich und keine Messung der beiden produktiven Compose-Vorlagen. Der Versuchsaufbau braucht weder Portainer noch externen Versand.

1. Feste Reihenfolge getrennt, beaufsichtigt, gemeinsamer Prozess. Jeweils drei Wiederholungen. Vor jeder Wiederholung vorherige Messaufträge entfernen, einen Auftrag je Verein aufwärmen, vier Sekunden Leerlauf erfassen. Zwei Vereine gleichzeitig, ein serieller HTTP-Client pro Verein.
2. Je Verein 20 Startaufträge und 80 weitere mit einem Sollabstand von 100 ms ab Zeitpunkt null. Je Auftrag fünf Jobs. Die Webanwendung und jeder Job fragen das Register **jedes Mal neu**. Nur die mTLS-Verbindung wird pro Dienstidentität und Thread bis zu 15 Sekunden wiederverwendet. Für eine abgerissene Verbindung gibt es höchstens einen neuen Leseversuch. Der synthetische Empfänger schreibt nur einen DB-Beleg. Keine Anhänge, externen Provider, Browser oder Finanztransaktionen in der Last.
3. Nach acht Sekunden erfolgreiche HTTP-Antworten und vorhandene Empfangsbelege zählen. Verspätete Anfragen und Rückstau bis zum Abschluss mitmessen. Joblatenz von der Anlage in der DB bis zum Beleg, getrennt davon POST-Latenz ab geplantem Start einschließlich Wartens im Client. Die Zeit bis zur letzten Quittung enthält das Abtastintervall.
4. Alle rund 200 ms Prozessbäume unter `docker inspect` → `State.Pid` in `/proc` und DB-Verbindungen in `pg_stat_activity` erfassen. Pro Fenster Spitzenwerte für Prozesse, RSS und Verbindungen, CPU-Zeit je verstrichener Sekunde (100 % = ein Kern). Gemeinsame Speicherseiten zählen in der RSS-Summe mehrfach. Gesamt enthält die drei gemeinsamen Dienste samt PostgreSQL-Prozessen und vier Beobachterverbindungen. Beim Verein zählen nur seine Anwendungsprozesse und eigenen Verbindungen. Die Hostwerte umfassen auch Dateicache und weitere Prozesse.

Kurze Messfenster, feste Reihenfolge, Datenbank- und Systemcaches sowie Docker-Speichertreiber beeinflussen den Vergleich. Der [Lastplan für #715](../../docs/architecture/tenant-verification.md#last-und-notbetrieb) mit längeren wechselnden Durchläufen, echten Nutzungsmischungen, Einzel- und Überlaststufen und zusätzlichen Vereinen steht aus.

**Abgebrochene Vorprobe.** Mit einer neuen TLS-Verbindung für jeden der 1.200 Abrufe pro Lastfenster benötigten die getrennten Worker zunächst 26,89 und 23,33 Sekunden. Im dritten Durchlauf fehlte nach der Abbruchgrenze von 68 Sekunden der vollständige Abschlussnachweis. Die genaue Ursache war im damaligen Protokoll nicht erkennbar. Die folgenden Werte stammen aus einer eigenen vollständigen Reihe mit derselben Last und Grenze. Daraus lässt sich kein isolierter TLS-Effekt ableiten.

## Ergebnisse

In der ersten vollständigen Messreihe auf `23917e5` endeten **9.000 von 9.000 Jobs** im ersten Versuch mit genau einem Beleg. 5.486 waren im jeweiligen Acht-Sekunden-Fenster quittiert. Der Rückstand wurde in allen neun Durchläufen abgearbeitet. Die letzten Quittungen lagen durchgehend außerhalb des Sollfensters.

Je Zelle der Median aus drei Durchläufen. In der ersten Tabelle steht jeweils **Leerlauf / Last**. Die zweite Tabelle zählt während der geplanten acht Sekunden höchstens 100 POST-Antworten und 500 Belege pro Verein. Latenzen umfassen auch verspätete Anfragen und Jobs. Gesamtwerte sind separat ermittelte Mediane, daher können sie von der Summe der Vereinswerte abweichen.

| Aufteilung | Bereich | Container | Prozesse | RSS MiB | CPU % | Verbindungen |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Getrennt | A | 6 | 8 / 8 | 695,1 / 695,2 | 6,7 / 72,0 | 9 / 9 |
| Getrennt | B | 6 | 8 / 8 | 697,2 / 697,4 | 7,0 / 73,0 | 9 / 9 |
| Getrennt | Gesamt | 15 | 48 / 48 | 2165,5 / 2192,1 | 26,6 / 290,1 | 24 / 24 |
| Beaufsichtigt | A | 2 | 9 / 9 | 738,8 / 738,9 | 8,7 / 73,4 | 9 / 9 |
| Beaufsichtigt | B | 2 | 9 / 9 | 739,1 / 739,1 | 9,4 / 75,2 | 9 / 9 |
| Beaufsichtigt | Gesamt | 7 | 50 / 50 | 2285,5 / 2306,4 | 33,4 / 294,3 | 24 / 24 |
| Ein Prozess | A | 2 | 4 / 4 | 347,1 / 347,1 | 3,1 / 36,9 | 9 / 9 |
| Ein Prozess | B | 2 | 4 / 4 | 348,8 / 349,0 | 3,4 / 36,5 | 9 / 9 |
| Ein Prozess | Gesamt | 7 | 40 / 41 | 1518,5 / 1554,5 | 17,4 / 155,3 | 24 / 24 |

| Aufteilung | Bereich | POST im Fenster | Belege im Fenster | POST p95 ms | Job p50 / p95 / p99 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| Getrennt | A | 88 | 401 | 2548 | 437 / 923 / 1115 |
| Getrennt | B | 89 | 399 | 2550 | 438 / 1382 / 1617 |
| Getrennt | Gesamt | 179 | 800 | 2550 | 444 / 1256 / 1557 |
| Beaufsichtigt | A | 63 | 281 | 4838 | 430 / 1287 / 1582 |
| Beaufsichtigt | B | 55 | 266 | 5214 | 334 / 891 / 1291 |
| Beaufsichtigt | Gesamt | 118 | 542 | 5154 | 372 / 1248 / 1535 |
| Ein Prozess | A | 100 | 191 | 1053 | 6576 / 7835 / 7921 |
| Ein Prozess | B | 100 | 195 | 996 | 6507 / 7578 / 7690 |
| Ein Prozess | Gesamt | 200 | 386 | 1021 | 6535 / 7739 / 7890 |

**Gesamtdauer der Last je Durchlauf** einschließlich Rückstand in Sekunden

| Aufteilung | Lauf 1 | Lauf 2 | Lauf 3 | Belege nach 8 s über alle drei Läufe |
| --- | ---: | ---: | ---: | ---: |
| Getrennt | 9,55 | 11,81 | 9,51 | 2.269 / 3.000 |
| Beaufsichtigt | 11,98 | 9,51 | 12,65 | 1.925 / 3.000 |
| Ein Prozess | 15,54 | 15,92 | 16,02 | 1.292 / 3.000 |

**Einordnung.** Der Supervisor spart vier Container je Verein und kostet gegenüber den getrennten Prozessen im Vergleich rund 43 MiB zusätzliches RSS je Verein. Die Job-p95-Werte beider Varianten liegen nahe beieinander. Der Abstand bei den HTTP-Antworten und die Schwankungen verbieten eine pauschale Gleichsetzung der Leistung. Der einzelne Prozess nimmt in diesem Versuch alle HTTP-Aufträge im Fenster an, verlagert die Wartezeit aber in die Queues und vereint sämtliche Zugangsdaten.

**Reserve.** Bei 80 PostgreSQL-Verbindungen, drei reservierten und maximal 24 beobachteten Verbindungen blieben konservativ 53 von 77 normalen Plätzen frei (69 %). Rollenlimits von je acht allein verhindern keine Überbuchung. Für den Betrieb die Summe aller Pools einschließlich Wartung, Migration und weiterer Replikate begrenzen. Die höchste mittlere CPU-Nutzung der gesamten Umgebung pro Fenster betrug 329,06 von 400 %, rechnerisch rund 0,71 Kern Abstand zum Kontingent. Von 16.384 MiB waren bis zu 16.146,5 MiB einschließlich Cache belegt. Zieht man nur inaktive Dateiseiten ab, lag die Spitze bei 7.121,8 MiB. Beide Zahlen betreffen die Umgebung einschließlich Docker und liefern keine garantierte Anwendungsreserve.

## Wiederherstellung und Grenzen

In der ersten Messreihe auf `23917e5` wurde A angehalten. Ausschließlich `a_backup` las per `pg_dump` die Datenbank A. Der lokale Prüfprozess bündelte den Dump, die Identitätsdatei und eine zweite Binärdatei unter `records/` und verschlüsselte das Paket mit einem flüchtigen Laborschlüssel (AES-GCM, Vereins-ID als zusätzlich authentisierte Daten). Ein geändertes Archiv und der Bezug auf B scheiterten beide. Dieses Laborformat wird weder vom Updater erzeugt noch von ihm benötigt.

Ein separater Restore-Login stellte A in eine neue abgeschottete DB desselben Wegwerfclusters wieder her. **158 Tabellen und Sequenzen** stimmten bei Zeilenzahl, kanonischem Inhalt bzw. Sequenzstand überein, **zwei Dateien** bytegenau. Die gleichnamigen Dateien in B blieben unverändert. Der Restore-Login wurde deaktiviert. Die Zielbindung blieb mit erhöhter Generation gesperrt, ohne `CONNECT` für die ursprünglichen Dienstrollen.

`pg_restore` dauerte einschließlich Docker-Aufruf 3,902 s. Während des Aufrufs gingen 32 Schreibvorgänge in B ein. Bei **27** davon lag die neue Outbox-Zeile nach Beginn der Restore-Transaktion und war bereits vor deren Ende sichtbar. Über die ganze Sicherungs- und Restore-Probe schrieb B 58 Aufträge mit 290 Belegen.

Das belegt den logischen Abgleich in einem gesperrten Ziel. Offen bleiben ein unabhängiger Standort, Wiederanlauf unter neuen Rechten, produktive Rollenzuweisung, Löschabgleich, KMS/BYOK, Schutz vor Verlust unmittelbar nach Buchungsbestätigung und RTO/RPO. Insbesondere ist die Laufzeit von `pg_restore` keine Wiederanlaufzeit. Auch die gemeinsame Kontrolldatenbank, die interne Netzwerkzone und die PostgreSQL-Verbindungen ohne separates Datenbank-TLS sind auf das lokale Labor begrenzt.

## Frühere Prüfungen auf Basis `24ebcba`

Die Mess- und Restorezahlen oben stammen aus der ersten vollständigen Reihe vor der Umstellung des Startkanals. Die Korrektur betrifft ausschließlich das Labor. Der erneute Funktionstest mit dem Image `sha256:6222e14fde8603a56f552cd48876594e41ac2755fa90421c115b9276669b750f` bestätigte beide Ausfälle, die Rechteprüfung, die Wiederholungen und den Austausch des Workercontainers. Ein separater lokaler TLS-Test akzeptierte 1.3 mit gegenseitiger Authentisierung und lehnte TLS 1.2, falschen Hostnamen, fremde CA und fehlendes Clientzertifikat ab.

- Main `24ebcba74fb72ae09b79511344e86f2c8b2b9b45`, Prototyp `23917e520fb1aff8b38232bc4b02f115fc5aeae3`. `run.py --measure` endete erfolgreich. Anschließend blieben keine Versuchscontainer, Volumes, Netze oder Datenverzeichnisse zurück.
- Lokales App-Image `sha256:c65cd26e881f528b496b7d21bbce5e2501b082ff37204b01345ae9b84a47204b`. PostgreSQL `postgres@sha256:e7642ac3e515e24afb33f63eb6a21f3326e4c0ae6110129f5ef206ee48502c93`. Die Basis-Tags und Paketbereiche können sich bei einem späteren Build verändern.
- Ergänzend 57 gezielte Tests zu Konfiguration, Rechten, DATEV und Versandgrenzen sowie 43 zu Worker-, Backup- und Releasepfaden bestanden. Ruff und mypy für die drei Labordateien bestanden. Eine zusätzliche Prüfung mit `--check-untyped-defs` einschließlich importierter Altmodule meldete 132 Typfehler in sieben unveränderten Dateien unter `src/billing`. Die vollständige Projektsuite läuft ausschließlich in GitHub Actions.

## Prüfung mit Main `69fc97d`

Am 01.01.2027 lief `run.py --measure` mit Main `69fc97d82238f186362a031f695bd2c5697198c4`, den oben beschriebenen Laborrechten und dem lokalen Image `sha256:8db4ec92e131fb7616c94ba52ed6b843f447161e145f8b133e6000495d644f2c`. Gleiches PostgreSQL-Image und gleiche [Vergleichsmethode](#vergleichsmethode). Pro Variante drei Läufe. Die Tabelle zeigt den Median der RSS-Spitzen unter Last (je Lauf Mittel aus A und B), den Median der Job-p95-Werte beider Vereine zusammen und die Summe der Belege im Sollfenster.

| Variante | Container gesamt | RSS je Verein in MiB | Job-p95 in ms | Belege bis 8 s von 3.000 | Laufzeiten in s |
| --- | ---: | ---: | ---: | ---: | --- |
| Getrennt | 15 | 699,50 | 353,1 | 2.963 | 8,25 / 8,23 / 8,39 |
| Beaufsichtigt | 7 | 740,15 | 368,4 | 2.979 | 8,25 / 8,11 / 8,25 |
| Ein Prozess | 7 | 349,75 | 3.422,1 | 2.140 | 12,88 / 11,30 / 9,79 |

Alle 9.000 Jobs erhielten je einen Beleg im ersten Versuch, 8.082 davon innerhalb von acht Sekunden. Die Prozessaufsicht kostete gegenüber der Referenz 40,65 MiB zusätzliches RSS pro Verein. Die gesamte gemessene CPU-Last lag im Median bei 269,03 %, 239,17 % und 149,62 % in Tabellenreihenfolge. Maximal 24 DB-Verbindungen einschließlich Beobachtern waren belegt. Die Laufzeiten schwanken auch bei gleichem Lastprofil. Der Vergleich mit Dezember belegt weder eine Leistungssteigerung durch die Änderungen auf Main noch ausreichende Betriebskapazität.

Der gesperrte Restore von A stimmte in **164 Tabellen und Sequenzen** sowie **zwei Dateien** überein. Zu den früheren 158 Objekten kamen vier Tabellen aus den Migrationen 0117 bis 0120 und zwei Sequenzen hinzu. Während der Restore-Transaktion schrieb B 33 Aufträge. `pg_restore` dauerte 3,438 s. Insgesamt erzeugte B während der Sicherungs- und Restore-Probe 65 Aufträge mit 325 Belegen. Der Lauf endete mit `PASS, disposable cluster removed`. Anschließend blieben keine Laborcontainer, Netze, Volumes oder Datenverzeichnisse zurück.
