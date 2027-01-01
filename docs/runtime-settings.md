# Betreiberbereich und Deployment

Diese Anleitung gilt für die bestehende Einzelinstallation. Der dortige
Betreiberbereich verleiht keine Rechte im geplanten, getrennten
[SaaS-Betreiberportal](architecture/adr-tenant-isolation.md#rechte-und-identitäten).

## Was vor dem ersten Start vorliegen muss

[Compose](../docker-compose.yml) und der [Portainer-Stack](../deploy/docker-compose.example.yml)
fordern jeweils **neun** verschiedene nichtleere Variablen. Die
[Standardvorlage](../.env.example) enthält genau diese neun Zuweisungen.
Die [Portainer-Vorlage](../deploy/.env.example) ergänzt die Stack-Variable
`APP_IMAGE`, den absoluten Speicherort `PERSISTENCE_DIR` und den Eintrag
`BACKUP_ENCRYPTION_KEY` für die optionale Verschlüsselung.

| Eingabe | Grund |
| --- | --- |
| `ACCOUNT_RECOVERY_PUBLIC_ORIGIN` | Die externe Adresse für Recovery-Links und die Standardkonfiguration der Web-App muss vor der ersten Anfrage feststehen. |
| `DJANGO_SECRET_KEY` | Django benötigt einen langlebigen, zufälligen Schlüssel mit mindestens 50 Zeichen. |
| `UPDATE_AGENT_TOKEN` | Separates zufälliges Bearer-Token zwischen App und isoliertem Updater. |
| `POSTGRES_PASSWORD`, `DATABASE_URL` | PostgreSQL braucht sein Passwort, die Clients eine vollständige URL. Bei der mitgelieferten Datenbank dasselbe Passwort verwenden und in der URL gegebenenfalls prozentkodieren. Externe Datenbanken benötigen die Zugangsdaten vor der Migration. |
| `PORTAINER_URL`, `PORTAINER_API_KEY`, `PORTAINER_ENDPOINT_ID`, `PORTAINER_STACK_ID` | Der Updater braucht Adresse, dedizierten Zugang und eine eindeutige Zielumgebung mit Stack. |

Platzhalter ersetzen und `.env` nur dem Betreiber zugänglich machen (Modus 0600).
Die neun Werte genügen für die Compose-Interpolation. Für den üblichen
**HTTPS-Proxy vor dem App-Container** kommt dessen tatsächliche direkte IP
in `KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES` hinzu. Für den GHCR-Versionskatalog
braucht der Updater außerdem `GHCR_TOKEN` mit ausschließlich `read:packages`.
In Portainer `APP_IMAGE` als Stack-Variable führen. Für den optionalen
Browser-Erstzugang kommt kurzzeitig `FIRST_ADMIN_SETUP_TOKEN` hinzu.
Die [Ersteinrichtung](../deploy/README.md#ersteinrichtung) beschreibt den
alternativen Konsolenweg und das anschließende Entfernen des Codes.

**Warum Portainer vorerst erforderlich ist.** Der [Updater](../deployment_agent.py)
verbindet sich vor dem Start seines HTTP-Servers mit Portainer. Der Dienst
für tägliche Abrechnungs-Backups wartet auf diesen Server. **Stand `69fc97d`**
fehlen dem Dienst in beiden Compose-Dateien jedoch `UPDATE_AGENT_URL` und
`UPDATE_AGENT_TOKEN`. Ein fälliger [Archivauftrag](../src/billing/daily_settlement_backups.py)
scheitert dann schon an der [Konfigurationsprüfung](../src/billing/deployment_updates.py).
Den erstellten Abrechnungsstand daher nicht als gesichertes Archiv werten.
Ein optionaler Betrieb erfordert eine Entscheidung darüber,
welcher Dienst ohne Portainer die Sicherungen erstellt und wie Zeitplan,
Wiederherstellung, Status und Updates dann funktionieren. Eine leere
Zugangskonfiguration würde diese Abhängigkeit nicht auflösen.

## Eine öffentliche Adresse

Bei `DJANGO_DEBUG=0` ohne `DJANGO_ALLOWED_HOSTS` akzeptieren App und Worker
eine exakte HTTPS-Adresse mit kleingeschriebenem DNS-Namen, etwa
`https://camp.example.org`. Ein abweichender Port ist möglich. Keine IP,
Wildcards, Zugangsdaten, Pfade, Querys oder Fragmente verwenden.
[Die Einstellungen](../src/config/settings.py) übernehmen nur diesen Host,
setzen bei leerer CSRF-Liste den exakten Ursprung und aktivieren
HTTPS-Weiterleitung sowie sichere Session- und CSRF-Cookies. Die beiden
internen HTTP-Prüfungen für `GET /healthz/` ohne Query an `127.0.0.1:8000`
und `app:8000` liefern ausschließlich den Datenbankstatus. Diese Hosts
werden dadurch nicht für andere Seiten zugelassen.

Den App-Port nur vom kontrollierten Proxy aus erreichbar machen. Als
Vertrauensgrenze gelten dessen im Container sichtbare direkte IP-Adressen,
kommagetrennt ohne Leerzeichen. Der Proxy muss eingehende Forwarding-Header
entfernen und selbst neu setzen, insbesondere `X-Forwarded-Proto` und genau
eine Client-IP in `X-Forwarded-For`. Die [Startdatei](../docker/app-entrypoint.sh)
übergibt die IPs an Gunicorn. Kein pauschales Header-Vertrauen,
keine Netzbereiche oder Wildcards verwenden. Ohne korrekt erkannte
TLS-Terminierung kann eine Redirect-Schleife entstehen. Die öffentliche
Adresse wird nie aus einem Request-Header abgeleitet.

Bei expliziten `DJANGO_ALLOWED_HOSTS` bleibt die bisherige Konfiguration
einschließlich separater Origins, HTTPS- und Proxy-Schalter erhalten.
Bei einer Umstellung alle Einstellungen gemeinsam prüfen. Für lokales HTTP
beispielsweise `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1`,
`ACCOUNT_RECOVERY_PUBLIC_ORIGIN=http://localhost:8000` und `DJANGO_HTTPS=0`
explizit setzen. Für bestehende Passkeys die bisherige RP ID und den
Ursprung beibehalten. Weichen sie vom neuen Standard ab, die explizite
Hostliste weiterführen.

## Was sich im Betreiberbereich ändern lässt

Aktive Superuser erreichen den [Betreiberbereich](../src/templates/billing/operator_settings.html)
über **Einstellungen**. Die Admin-Gruppe allein reicht dafür nicht.
Migration 0108 legt die leere Versionstabelle für die Betreiberregeln an.
Beim Lesen und Migrieren übernimmt die Anwendung keine Installationswerte
automatisch in diese Tabelle. Zuerst gelten die bisherigen Werte des jeweiligen
Prozesses. Vor der Übernahme individuelle Worker-Konfigurationen mit den im
Formular angezeigten Werten abgleichen. Compose reicht beide Prüfintervalle
auch an die App weiter. Die beiden Aufbewahrungsvariablen waren bisher nur bei
direkter Übergabe an die Python-Prozesse wirksam.

Jedes Regelformular übernimmt ausschließlich seinen Bereich. Beim ersten Speichern
die vollständigen Werte dieses Bereichs prüfen, das aktuelle lokale Passwort
eingeben und anschließend die Änderung in der Historie kontrollieren.
Bei SSO ohne lokales Passwort bleibt der Schreibzugriff gesperrt.
Erst dann die betreffenden Altwerte aus **allen** Dienstkonfigurationen entfernen.
Eine veraltete Revision wird abgelehnt. Das Ändern einer Umgebungsvariable
überschreibt keine gespeicherte Version. Ungültige Startparameter können
weiterhin den Start verhindern. Bei einem Rollback auf ältere Versionen die
dort benötigten externen Werte zuerst wieder bereitstellen.

### Welche Werte nach einem Upgrade gelten

| Bereich | Vorrang und Rückkehr |
| --- | --- |
| Passkeys, Web Push, Aufbewahrung, Sicherungsintervall | Vor dem ersten Speichern gilt je Abschnitt der Umgebungswert, bei fehlender Variable der Standard. Danach gilt die jüngste Revision des gesamten Abschnitts. Externe Freigaben und Identitätsprüfungen gelten weiterhin. |
| Speicher und Kiosk | Die Ersteinrichtung im Browser speichert alle fünf Grenzen zusammen mit dem ersten Konto. Bei einem per Konsole angelegten Konto oder nach einem Upgrade ohne gespeicherte Grenzen gelten die Startwerte bis zum [Speichern oder einmaligen Import](#bestehende-installation). |
| Erscheinungsbild | [Name und Logo](design/instance-branding/README.md) gelten öffentlich für die gesamte Installation. Migration 0119 führt einen eigenen Datensatz mit Revisionsprüfung ein. **Standard wiederherstellen** setzt beides zurück. Frühere Bilder werden nicht archiviert. |
| DATEV | Seit [#857](https://github.com/Camptower/camptower/pull/857) hat das aktivierte [Profil je Lager](#datev-je-lager) Vorrang. Die Rückkehr zur Umgebung erfordert eine eigene bestätigte Revision. |
| Updater | Nur gespeicherte Abweichungen haben Vorrang vor den Startwerten. Unter **Updates und Sicherungen → Erweitert** die letzte Änderung zurücknehmen oder **Startwerte übernehmen**, dann den Updater neu starten und den Status prüfen. |

Für Betreiberregeln und Grenzen vor der ersten Übernahme die gewünschten
Altwerte festhalten. Zum Zurücksetzen
diese Werte oder die unten genannten Standards im jeweiligen Formular erneut
speichern. Auch dabei gelten Passwortprüfung und gegebenenfalls Löschvorschau.
Die App legt eine neue Revision an. Sie kehrt nicht automatisch zur Umgebung
zurück. Der Import überschreibt keine Revision. Die Historie bleibt erhalten.

### Standardwerte und Wirkung

| Bereich | Standard und Eingabegrenzen | Wirksamkeit |
| --- | --- | --- |
| Passkeys | Aus. Anzeigename mit 1 bis 64 Zeichen. | Anmeldung, Verwaltung und WebAuthn-Prüfung lesen die aktuelle Version. |
| Web Push | Aus. Eine öffentliche `mailto:`-Adresse ohne Zusatzparameter. Prüfung alle 60 Sekunden, einstellbar von 15 bis 900. | Geräteanmeldung, Warteschlange, Wiederherstellung und Push-Worker lesen dieselbe Entscheidung. Der Worker wacht auch im ausgeschalteten Zustand auf. Vor jedem Versand wird erneut geprüft. Bereits laufende Netzwerkanfragen können abgeschlossen werden. Ausstehende Nachrichten können nach Reaktivierung versendet werden. |
| Aufbewahrung | Abgeschlossene E-Mail-Zustellungen 90 Tage (7 bis 365), Wiederherstellungsanfragen 24 Stunden (24 bis 72). | E-Mail-Worker, Recovery-Worker und Bereinigungsbefehl verwenden die neue Frist bei der nächsten Bereinigung. Token-Gültigkeit und Sitzungen bleiben unverändert. |
| Sicherungsintervall | Prüfung alle 300 Sekunden (60 bis 3600). | Der bestehende Sicherungsdienst liest das Intervall vor der nächsten Wartephase. Den eigentlichen Zeitplan verwaltet **Updates und Sicherungen**. |
| Erweitert | Fünf Speicher- und Kioskgrenzen, siehe Umstieg unten. | Bei der nächsten Einreichung. |

Die vorhandenen expliziten CLI-Optionen für einen einzelnen Prozess oder
Bereinigungslauf behalten Vorrang. Bei veränderten Prüfintervallen kann die
vorherige Wartephase noch laufen. Keine dieser Änderungen erfordert einen
App-Neustart. Unter **E-Mail und SMTP** verwalten Admins den
[Versand über SMTP oder Cloudflare](email-delivery.md). Die externen
Empfängerbeschränkungen gelten für beide Dienste.

**Sichere Aktivierung.** Die App akzeptiert eine Aktivierung nur über die
konfigurierte HTTPS-Adresse mit sicheren Cookies. Für Passkeys muss die
externe RP-ID dem exakten DNS-Host entsprechen. Bestehende Sonderfälle wie
eine übergeordnete RP-ID im expliziten Modus weiterbetreiben. Bei bereits
registrierten Passkeys ohne gespeicherte Bindung muss die bestehende RP-ID
extern feststehen. Eine geänderte Identität sperrt die gespeicherte Aktivierung.
Der Anzeigename beeinflusst die Identität nicht. Vor dem Abschalten einen
funktionierenden alternativen Anmeldeweg prüfen.

Für Web Push zunächst die [externen Schlüssel und Push-Dienste](../deploy/README.md#pwa-und-web-push)
für App, Push- und Recovery-Worker identisch bereitstellen. Die Anwendung
speichert den öffentlichen VAPID-Kontakt und einen Fingerabdruck von
öffentlichem Schlüssel, erlaubten Diensten und öffentlicher Adresse.
Nach einem Wechsel dieser externen Werte die Prozesse neu erstellen,
die Bindung prüfen und Web Push gezielt erneut speichern. Fehlendes oder
unpassendes Schlüsselmaterial sperrt die gespeicherte Aktivierung. Alte
Geräteabos können bei Rotation eine Neuanmeldung benötigen.
Die Datenbanksicherung enthält die Versionen, den öffentlichen Kontakt und
die numerische Konto-ID. Das private Schlüsselpaar getrennt gesichert
aufbewahren und zur Wiederherstellung passend einspielen.

**Kürzere Fristen.** Das erste Absenden liefert eine Vorschau mit den aktuell
betroffenen Anzahlen. Die signierte Vorschau gilt fünf Minuten für das Konto,
die Revision und die angezeigten Fristen. Erst nach erneuter Bestätigung mit
Passwort und Zustimmung können Aufräumjobs die kürzeren Fristen anwenden.
Der tatsächliche Datenbestand kann sich bis dahin ändern. Speichern löscht
selbst keine Datensätze. Bei einer ungültigen wiederhergestellten Revision
stoppt die automatische Bereinigung. Im Betreiberbereich gültige Werte als
neue Version bestätigen, danach den betroffenen Worker wieder starten.

**Dienstrechte.** Die regulären Worker brauchen für `billing_operatorpolicy`
und `billing_runtimelimits` nur Leserechte. Das allgemeine PostgreSQL-Beispiel
gewährt standardmäßig DML auf alle Tabellen. Bei getrennter Worker-Rolle nach
der Migration und nach jeder erneuten pauschalen Rechtevergabe einschränken
und die effektiven Rechte prüfen.

```sql
REVOKE INSERT, UPDATE, DELETE ON billing_operatorpolicy, billing_runtimelimits FROM camptower_worker;
GRANT SELECT ON billing_operatorpolicy, billing_runtimelimits TO camptower_worker;
```

Bei gemeinsamem DB-Benutzer gibt es diese Rollentrennung nicht. Die Historie
ist für die Anwendung nur erweiterbar. Ein Datenbankadministrator kann sie
ändern. Bei einer Wiederherstellung vor die erste Übernahme gelten wieder
die externen Startwerte. Vor Wiederaufnahme der Worker die Versionen prüfen.

### Auswahl des Push-Dienstes

Ab Migration 0110 lässt sich Web Push auf **einen** der unter
`WEB_PUSH_ALLOWED_ORIGINS` ausdrücklich freigegebenen Dienste beschränken.
Ohne Auswahl gilt die bisherige externe Liste. Eine leere Liste sperrt den
Versand. Der Betreiber kann keine weiteren Ziele ergänzen. Registrierung,
Versand und Wiederherstellung prüfen dasselbe Ziel. Beim Versand können
Abos für ausgeschlossene Dienste deaktiviert werden. Betroffene Geräte
müssen sich dann nach einer Freigabe erneut anmelden. Vor der Einschränkung
einen anderen Wiederherstellungsweg prüfen.

## Updates und Sicherungen → Erweitert

Die [Einstellungen des Updaters](../src/billing/updater_settings.py) liegen unter
`/deployment/update/advanced/`. Aktive Superuser können dort über HTTPS nach
erneuter Passworteingabe eine Änderung bestätigen. Dafür müssen App und Updater
diese Version unterstützen. Ist der Dienst nicht erreichbar, ist die Antwort
ungültig oder läuft eine Aktualisierung bzw. Wiederherstellung, sind Änderungen
gesperrt. Nach einer Zeitüberschreitung den aktuellen Stand neu laden.

Der [Updater](../deployment_agent.py) akzeptiert über sein bestehendes
internes Bearer-Token nur die [definierten Werte](../src/config/updater_policy.py).
Das Token berechtigt zur Dienstkommunikation. Die App prüft die Person und
übermittelt ihre numerische Konto-ID. Das interne Netz abschotten und den
Agenten niemals öffentlich freigeben. Wer das Agent-Token besitzt, kann diese
Schnittstelle direkt aufrufen. Die App erhält weder Portainer- noch Registry-Zugänge.

| Gruppe | Standard und zulässige Werte |
| --- | --- |
| Freigabe und Prüfung | `prod` und 180 Sekunden (10–1800). Der externe Kanal setzt die Obergrenze. In `prod` bleibt nur `prod`. In `staging` ist auch `prod` möglich. Nur ein externes `dev` erlaubt alle drei. |
| Diagnose und Leistung | INFO, WARNING oder ERROR. Standard INFO. 8 parallele Anfragen (2–16), 10 Sekunden Lesezeit (2–30), 1 MiB je Anfrage (64 KiB–2 MiB), 16 MiB je Registry-Antwort (1–32 MiB). Größen in Byte eingeben. |
| Portainer und Start | 10 Sekunden pro Portainer-Anfrage (1–120). Beim Start insgesamt 30 Sekunden (1–600), erste Pause 1 Sekunde (0,1–30), längste Pause 5 Sekunden (0,1–60). |
| Wiederaufnahme | Dieselben drei Wartezeiten und Grenzen für unterbrochene Aktualisierungen, getrennt vom Start. Die erste Pause darf die längste Pause und diese die Gesamtdauer nicht überschreiten. |

**Übernahme und Rückkehr.** Unveränderte Felder erben die Startwerte
des Prozesses. Nur geänderte Werte werden als Abweichungen gespeichert.
Bei alten Startwerten außerhalb der unterstützten Grenzen kann die
Oberfläche gesperrt sein. Bestehende Betriebswerte zuerst prüfen und
gegebenenfalls extern anpassen. Nach dem Speichern den Updater kontrolliert
neu starten und die wirksamen Werte prüfen. Das Speichern allein startet keinen Dienst
und installiert kein Image. Weder Kanal noch Laufzeitgrenzen wechseln bei
laufenden Vorgängen. Den Versionskatalog nach einem Kanalwechsel neu prüfen.
Die letzte Änderung lässt sich zurücknehmen. „Startwerte übernehmen“
entfernt alle Abweichungen. Beide Aktionen erfordern Bestätigung und Neustart.

**Kontrollierter Neustart des Updaters.** Sobald mindestens einer der
14 gespeicherten Werte vom laufenden Updater abweicht, erscheint
„Updater neu starten“. Während des Neustarts sind Update-Prüfungen und
Sicherungen kurzzeitig nicht verfügbar. Dieselbe Version des Updaters
lädt die gespeicherten Werte. App, Datenbank und Worker laufen weiter.
Der bestehende Portainer-Ablauf verteilt bei einem Versionswechsel ein
Image über den Stack. Ein abgesicherter, isolierter Neustart des
App-Dienstes ist darüber nicht verfügbar.

Nur aktive Superuser können die Aktion über HTTPS mit aktuellem lokalen
Passwort und ausdrücklicher Bestätigung auslösen. Die Seite bindet die
Bestätigung für fünf Minuten an Konto und Revision. Django prüft den
CSRF-geschützten POST und die Berechtigung erneut. Der Agent prüft die
Revision, laufende Updates, Rollbacks, offene Wiederherstellungen und
Sicherungen. Er protokolliert den Auftrag und hält die Sperren bis zum
Prozesswechsel. Die Rücknahme der letzten Änderung bleibt möglich.

HTTP 202 bestätigt die Annahme des Auftrags. Nach der Unterbrechung
„Status erneut prüfen“ wählen und die aktiven Werte kontrollieren.
Bei Verbindungsabbruch zuerst den Status laden. Bleibt der Dienst
unerreichbar, den Start im Deployment und den gespeicherten Zustand
prüfen. Ältere Updater ohne diese Funktion manuell neu starten.

**Sicherung und Wiederherstellung.** Die Datei
`updater-state/operator-settings.json` liegt im vorhandenen Updater-Volume.
Sie enthält die aktuellen und vorherigen Abweichungen sowie die letzten
100 Revisionen mit Zeitpunkt, Aktion, geänderten Feldnamen und Konto-ID.
Eine Datenbanksicherung enthält diese Datei nicht. Vor Änderungen den
Updater anhalten, den Zustand separat sichern und beim Wiederherstellen
Dateirechte 0600 sowie den Updater-Eigentümer beibehalten. Eine fehlende
Datei bedeutet Startwerte. Bei beschädigter Datei oder unzulässigem Kanal
startet der Dienst nicht. Die letzte intakte, zur externen Freigabe passende
Kopie wiederherstellen oder die defekte Datei bei gestopptem Updater
gesichert auslagern und kontrolliert mit den geprüften Startwerten starten.
Die Offline-Wiederherstellung verschlüsselter Backups bleibt davon unabhängig.
Die Dienstzugänge und den Sicherungsschlüssel weiterhin getrennt sichern und rotieren.

## Inventar und erweiterte Einstellungen

Das Inventar der **Einzelinstallation auf [Main `24ebcba`](https://github.com/Camptower/camptower/commit/24ebcba74fb72ae09b79511344e86f2c8b2b9b45)**
umfasst beide ENV-Vorlagen, beide Compose-Dateien, die Django-Konfiguration,
die Python-Dienste und deren Startdateien. Die beiden lokalen Django-Schalter
in D sind mitgezählt. Zusätzliche Parameter der Testläufer, der CI und der
Demodatenbefehle sind ausgenommen. Die Zahlen beschreiben den damaligen Stand
der Einzelinstallation. Das spätere Erscheinungsbild und die DATEV-Revisionen
sind eigene Datenbankeinträge. Für den [SaaS-Prototyp](architecture/tenant-stack.md)
gelten diese Zahlen nicht.
A umfasst externe Startparameter, Geheimnisse und Vertrauensgrenzen,
B die ableitbaren Werte, C fachlich relevante Einstellungen und
Integrationen, D Standardwerte und optionale Betriebsparameter.
Von **90 Variablen** lassen sich seit [#812](https://github.com/Camptower/camptower/pull/812)
13 in der App und 14 im Updater verwalten (C).
Die übrigen 63 verteilen sich auf 42 externe Werte (A), fünf Ableitungen (B)
und 16 Voreinstellungen (D). Die externe Kanalfreigabe und die Liste
der Push-Dienste lassen sich im jeweiligen Formular nur einschränken. Bei Änderungen an A, B oder D die betroffenen
Dienste gemeinsam neu erstellen. Bei Host-, Proxy- und Identitätsregeln müsste
die App sonst der Datenbank vertrauen, bevor sie die anfragende Person
authentifiziert. Ein Passwortdialog kann weder die Isolation des Netzes
noch die Bereinigung der Forwarding- und Identitätsheader verifizieren.
Auch HSTS kann den Browser langfristig an eine nicht erreichbare Domain
binden. Diese Schalter bleiben extern. Der Betreiberbereich zeigt für
HTTPS und SSO nur den konfigurierten Zustand, keine Erreichbarkeitsprüfung.

| Klasse | Variablen | Verwendung |
| --- | --- | --- |
| A | `ACCOUNT_RECOVERY_PUBLIC_ORIGIN`, `KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES`, `DJANGO_TRUST_PROXY_SSL_HEADER`, `GUNICORN_CMD_ARGS` | Öffentliche Adresse, Proxy-Vertrauen und Serverargumente. Im abgeleiteten Modus ist pauschales Django-Header-Vertrauen gesperrt. |
| A | `DATABASE_URL`, `POSTGRES_PASSWORD`, `APP_DATABASE_URL`, `WORKER_DATABASE_URL`, `BACKUP_DATABASE_URL`, `DJANGO_DB_SSL_REQUIRE` | Optionale [Rollentrennung](../deploy/postgres-roles.example.sql) für App, reguläre Worker und Backup. Ohne Überschreibung gilt die Basis-URL. Der optionale Consent-Worker führt weiterhin den Migrations-Entrypoint aus und nutzt die Basis-URL. Für externe Verbindungen zertifikatsgeprüftes TLS in den URLs konfigurieren. |
| A | `DJANGO_SECRET_KEY`, `DJANGO_SECRET_KEY_FALLBACKS`, `UPDATE_AGENT_TOKEN`, `FIRST_ADMIN_SETUP_TOKEN` | Getrennte Geheimnisse. Frühere Django-Schlüssel während der Rotation für bestehende Belege vorhalten. Der Einrichtungscode geht ausschließlich an den App-Dienst. |
| A | `PORTAINER_URL`, `PORTAINER_ENDPOINT_ID`, `PORTAINER_STACK_ID`, `PORTAINER_API_KEY`, `PORTAINER_VERIFY_SSL`, `GHCR_TOKEN`, `UPDATE_REGISTRY_ALLOWED_HOSTS`, `BACKUP_ENCRYPTION_KEY` | Nur Updater. Zertifikatsprüfung eingeschaltet lassen, Registry-Hosts exakt begrenzen. Für verschlüsselte Sicherungen separaten Schlüssel ab 32 Zeichen verwenden, unabhängig von der Datenbank sichern und alte Schlüssel bis zum Ablauf der Sicherungen aufbewahren. |
| A | `WEB_PUSH_VAPID_PUBLIC_KEY`, `WEB_PUSH_VAPID_PRIVATE_KEY`, `WEB_PUSH_KEY_DIR`, `WEB_PUSH_ALLOWED_ORIGINS`, `AUTHELIA_SSO_EMAIL_HEADER` | Externe Schlüssel und Vertrauensgrenzen. [Persistente VAPID-Dateien](../src/config/webpush_keys.py) bleiben unterstützt. Identitätsheader nur hinter einem abschottenden Proxy verwenden. |
| A | `APP_IMAGE`, `UPDATER_IMAGE`, `APP_BIND_ADDRESS`, `APP_PORT`, `PERSISTENCE_DIR`, `PERSISTENCE_ROOT`, `BACKUP_DIR`, `POSTGRES_MAJOR`, `UPDATE_STATE_FILE`, `COMPOSE_PROJECT_NAME` | Images, Netze und Volumes. Vor Upgrades bisherige Pfade und Projektnamen erhalten. Teilweise intern im Container festgelegt. |
| B | `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DJANGO_HTTPS`, `PASSKEY_RP_ID`, `PASSKEY_ORIGIN` | Ableitung wie oben. Nur nach expliziter Passkey-Aktivierung genau den DNS-Host und HTTPS-Ursprung übernehmen. Widersprüche verhindern den Start im abgeleiteten Modus. |
| C | `CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES`, `EXPENSE_RECEIPT_CAMP_QUOTA_BYTES`, `EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES`, `EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT`, `KIOSK_EXPENSE_PENDING_REQUEST_LIMIT` | Dynamische Grenzen. Alte Umgebungswerte bleiben in Byte bzw. Stück. |
| A | `DATEV_EXPORT_CONFIG` | Optionale externe Quelle je Lager, nur im Webprozess. Standardmäßig leer. Ein gespeichertes aktives Lagerprofil bleibt auch bei leerer Variable wirksam. Siehe [DATEV einrichten](finance-export.md#datev-einrichten). |
| A | `CAMPTOWER_EMAIL_STAGING`, `CAMPTOWER_EMAIL_ALLOWLIST` | Externe [Versandsperre für Staging](email-delivery.md#staging). Beide Compose-Vorlagen reichen diese Variablen nicht automatisch weiter. Im Staging für alle sendenden Prozesse konfigurieren. Eine gesetzte Liste beschränkt die Empfänger auch ohne Staging-Schalter. Eine leere Liste oder aktives Staging ohne Liste sperrt alle Empfänger. |
| A | `AUTHELIA_SSO_ACCOUNT_URL` | Optionaler HTTPS-Link zum externen Konto, standardmäßig leer. Nur die App erhält ihn. Er aktiviert kein SSO und ändert keine Berechtigungen. |
| A | `AUTHELIA_SSO_ENABLED` | App, standardmäßig aus. Nur nach Einrichtung der vertrauenswürdigen Proxy-Kette aktivieren. |
| C | `PASSKEY_ENABLED`, `PASSKEY_RP_NAME` | Web-App, Anmeldung und Registrierung. Identität bleibt extern. |
| C | `WEB_PUSH_ENABLED`, `WEB_PUSH_VAPID_SUBJECT`, `WEB_PUSH_WORKER_INTERVAL_SECONDS` | App und Push-Worker, Aktivierung zusätzlich im Recovery-Worker. Die Schlüssel und erlaubten Ziele bleiben extern. |
| C | `EMAIL_DELIVERY_RETENTION_DAYS`, `ACCOUNT_RECOVERY_REQUEST_TTL_HOURS` | E-Mail- und Recovery-Worker sowie explizite Bereinigung. |
| C | `DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS` | App und Sicherungsdienst. Das Intervall steuert die Prüfung, der Zeitplan bleibt separat. |
| D | `DJANGO_DEBUG`, `DJANGO_HSTS_SECONDS`, `DJANGO_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_HSTS_PRELOAD`, `CAMPTOWER_LOCAL_TEST_INSTANCE`, `CAMPTOWER_LOCAL_TEST_LIVE_UI` | Compose startet ohne Debug. HSTS erst nach Prüfung der Domain und ihrer Subdomains aktivieren. Lokale Testschalter gehören nicht in Produktion. |
| D | `POSTGRES_DB`, `POSTGRES_USER`, `TZ`, `APP_BUILD_DATE`, `APP_CHANGE`, `APP_REVISION`, `APP_VERSION` | PostgreSQL nutzt standardmäßig fliegerlager. Die Zeitzone betrifft den Updater, die Build-Metadaten die App. |
| D | `UPDATE_AGENT_URL`, `TARGET_SERVICE`, `APP_HEALTH_URL` | Interne Adresse, Ziel und Prüfadresse sind Teil der Diensttopologie. |
| C | `LOG_LEVEL`, `UPDATE_ENVIRONMENT`, `UPDATE_HEALTH_TIMEOUT`, `MAX_AGENT_BODY_BYTES`, `AGENT_READ_TIMEOUT_SECONDS`, `MAX_AGENT_CONCURRENT_REQUESTS` | Isolierter Updater nach Neustart. Kanal nur innerhalb der externen Freigabe. |
| C | `PORTAINER_STARTUP_TIMEOUT_SECONDS`, `PORTAINER_STARTUP_INITIAL_BACKOFF_SECONDS`, `PORTAINER_STARTUP_MAX_BACKOFF_SECONDS`, `PORTAINER_REQUEST_TIMEOUT_SECONDS`, `MAX_REGISTRY_RESPONSE_BYTES` | Interne Grenzen für Start, Anfragen und Antworten des Updaters. |
| C | `RECOVERY_CONVERGENCE_TIMEOUT_SECONDS`, `RECOVERY_CONVERGENCE_INITIAL_BACKOFF_SECONDS`, `RECOVERY_CONVERGENCE_MAX_BACKOFF_SECONDS` | Wartezeiten des Updaters bei der Wiederaufnahme nach einem Abbruch. |

Außerhalb dieses Inventars setzen die Images `APP_CHANGELOG` und
`MIGRATION_MANIFEST` beim Build. `DJANGO_SETTINGS_MODULE`, `PATH`,
`PIP_DISABLE_PIP_VERSION_CHECK`, `PIP_NO_CACHE_DIR`, `PYTHONDONTWRITEBYTECODE`
und `PYTHONUNBUFFERED` steuern die Laufzeit oder den Build.
`PGPASSWORD` wird aus dem vorhandenen Datenbankzugang für den
Sicherungsprozess abgeleitet. Diese Werte benötigen keine Eingabe.

### DATEV je Lager

Die in [#736](https://github.com/Camptower/camptower/issues/736) betrachtete
Versionierung ist mit [Migration 0120](../src/billing/migrations/0120_datev_profile_revision.py)
verfügbar. Die Migration übernimmt keine Profile. Bis zur Aktivierung gilt der
Eintrag für genau die Lager-ID in `DATEV_EXPORT_CONFIG`. Erst alle Webprozesse
aktualisieren, dann unter **Finanzdaten exportieren → DATEV-Profil verwalten**
die [Kontierung prüfen und aktivieren](finance-export.md#lagerprofil-prüfen-und-aktivieren).
Nur aktive Superuser dürfen Profile und Verlauf einsehen oder ändern. Die
Vorschau ist fünf Minuten gültig. Das Speichern erfordert das aktuelle lokale
Passwort und eine unveränderte Ausgangslage.

Für neue Downloads gilt die [aktuelle Revision](../src/billing/datev_profiles.py)
auch bei vergangenen Zeiträumen. Bei beschädigtem lokalem Profil bleibt DATEV
gesperrt. Excel bleibt verfügbar. Der DATEV-Download für Admins verleiht keine
Profilrechte. Die [Rückkehr zur Umgebung](finance-export.md#zur-externen-konfiguration-zurückkehren)
setzt ein gültiges externes Profil voraus und bewahrt den Verlauf. Ältere
App-Versionen lesen ausschließlich die Umgebung. Ein Rückbau auf 0119 ist nur
bei leerer Verlaufstabelle möglich.

Im geplanten SaaS-Betrieb gehören Profil, Verlauf und externe Quelle zum
jeweiligen Verein. Identische lokale Lager-IDs verschiedener Vereine dürfen
keinen gemeinsamen Konfigurationszugriff eröffnen.

## Ersteinrichtung und Umstieg

Der Erstzugang fragt ausschließlich die Kontodaten und den Einrichtungscode ab.
Die Grenzen stammen automatisch aus der Umgebung oder den sicheren Standardwerten. Das erste Konto und
die Werte werden in derselben Transaktion angelegt. Spätere Änderungen brauchen
ein aktives Superuser-Konto und dessen aktuelles lokales Passwort. Eine
SSO-Sitzung allein genügt dafür nicht.

Bei Bestandsinstallationen gilt die Umgebung bis zur ersten Speicherung oder
einmaligen Übernahme. Die zuletzt gespeicherte Version hat danach Vorrang.
Ein erneuter Import darf keine gespeicherte Version überschreiben. Jede Version
enthält die Zahlenwerte, den Zeitpunkt, die Quelle und bei Webänderungen die
Konto-ID. Eine veraltete Bearbeitung muss neu geladen werden. Niedrigere Grenzen
löschen keine Dateien oder Anträge. Sie gelten ab der nächsten Prüfung.

### Bestehende Installation

1. Die bisherigen Werte im App-Container belassen und wie üblich die Datenbank
   migrieren. Die Schemamigration legt nur die Tabelle an. So liest ein
   Migrationsprozess mit abweichender Umgebung keine falschen Werte ein.
2. Unter **Einstellungen → Betreiberbereich → Erweitert → Speicher und Kiosk** die effektiven Werte prüfen.
   Ein Superuser kann sie direkt mit seinem lokalen Passwort bestätigen.
   Alternativ führt der Betreiber im App-Container mit der bisherigen Umgebung
   `python src/manage.py import_runtime_limits` aus. Ohne Konto oder bei
   vorhandener Version ändert der Befehl nichts.
3. Unter **Letzte Änderungen** die Übernahme prüfen. Die Seite zeigt die fünf
   jüngsten Versionen. Erst danach die fünf Variablen aus der eigenen
   Konfiguration entfernen. Compose behält die Übergabe älterer Werte für
   kompatible Upgrades bei. Beim nächsten Prozessstart müssen eventuell noch
   gesetzte Variablen weiterhin als positive Ganzzahlen lesbar sein.
4. Eine frühere Einstellung durch erneutes Speichern ihrer Werte wiederherstellen.
   Vor einem Rollback auf eine ältere Anwendung die gewünschten Werte auch in
   deren Umgebung setzen. Ältere Versionen lesen die neue Tabelle nicht.

Alle Grenzen gelten pro Lager. Bei Belegen und offenen Anträgen bezieht sich
„je Person“ auf eine Person innerhalb dieses Lagers. Es gelten jeweils alle
zutreffenden Grenzen. Die Eingabe erfolgt in MiB oder Stück. Punkt und Komma sind als Dezimalzeichen
zulässig. Größen müssen mindestens ein Byte ergeben und bytegenau darstellbar sein.
Auch Altwerte wie 99 123 Byte werden ohne Rundung angezeigt und gespeichert.
Die Standardwerte sind 512 MiB für Anhänge, 512 MiB für Belege je Lager,
64 MiB und 100 Belege je Person sowie 25 offene Anträge je Person.
Ein MiB entspricht 1 048 576 Byte. Die Größenprüfung der einzelnen Datei
und die erlaubten Dateitypen bleiben unverändert.

### Verbleibende Grenzen

Die Oberfläche setzt kein lokales Passwort für SSO-Konten und unterstützt
keine Ersatzbestätigung über einen vertrauenswürdigen Header. Bei fehlendem
lokalem Passwort ist die Änderung gesperrt. Die Historie ist über die
Anwendung nur erweiterbar. Sie bietet keinen Manipulationsschutz gegen
Datenbankadministratoren. Backups der Tabelle enthalten nur die numerischen
Grenzen und die zugehörigen Auditdaten. Der Import liest keine anderen
Umgebungswerte. Eine neue Secret-Verwaltung oder Schlüsselrotation ist kein
Bestandteil dieser Änderung.
