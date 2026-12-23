# Betreiberbereich und Deployment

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
für tägliche Abrechnungs-Backups wartet auf diesen Server und nutzt dessen
Schnittstelle. Ein optionaler Betrieb erfordert eine Entscheidung darüber,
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

## Inventar und erweiterte Einstellungen

Grundlage sind beide Vorlagen auf `fc2383a`, beide Compose-Dateien,
die Django-Konfiguration, die Python-Dienste und deren Startdateien.
A umfasst externe Startparameter, Geheimnisse und Vertrauensgrenzen,
B die ableitbaren Werte, C fachlich relevante Einstellungen und
Integrationen, D Standardwerte und optionale Betriebsparameter.
Außer den fünf versionierten Grenzen werden diese Umgebungswerte beim
Start gelesen. Änderungen an betroffenen Diensten gemeinsam ausrollen.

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
| C | `AUTHELIA_SSO_ENABLED`, `PASSKEY_ENABLED`, `PASSKEY_RP_NAME`, `WEB_PUSH_ENABLED`, `WEB_PUSH_VAPID_SUBJECT` | Integrationen bleiben standardmäßig aus. Die Betreiberübersicht zeigt nur Schalterzustände. Für Push App und Worker samt erlaubten Diensten, Schlüsseln und Kontakt gemeinsam konfigurieren. |
| C | `EMAIL_DELIVERY_RETENTION_DAYS`, `ACCOUNT_RECOVERY_REQUEST_TTL_HOURS` | Aufbewahrung und Löschfristen bleiben wegen ihrer Folgen Betriebsentscheidungen. SMTP hat bereits eine eigene Verwaltung. |
| D | `DJANGO_DEBUG`, `DJANGO_HSTS_SECONDS`, `DJANGO_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_HSTS_PRELOAD`, `CAMPTOWER_LOCAL_TEST_INSTANCE`, `CAMPTOWER_LOCAL_TEST_LIVE_UI` | Compose startet ohne Debug. HSTS erst nach Prüfung der Domain und ihrer Subdomains aktivieren. Lokale Testschalter gehören nicht in Produktion. |
| D | `POSTGRES_DB`, `POSTGRES_USER`, `TZ`, `LOG_LEVEL`, `APP_BUILD_DATE`, `APP_CHANGE`, `APP_REVISION`, `APP_VERSION` | Datenbankname und Rolle standardmäßig fliegerlager, Laufzeit- und Build-Metadaten. |
| D | `UPDATE_AGENT_URL`, `TARGET_SERVICE`, `UPDATE_ENVIRONMENT`, `APP_HEALTH_URL`, `UPDATE_HEALTH_TIMEOUT`, `MAX_AGENT_BODY_BYTES`, `AGENT_READ_TIMEOUT_SECONDS`, `MAX_AGENT_CONCURRENT_REQUESTS` | Interner Dienst, Ziel und Kanal sowie Größen-, Zeit- und Parallelitätsgrenzen des Agenten. |
| D | `PORTAINER_STARTUP_TIMEOUT_SECONDS`, `PORTAINER_STARTUP_INITIAL_BACKOFF_SECONDS`, `PORTAINER_STARTUP_MAX_BACKOFF_SECONDS`, `PORTAINER_REQUEST_TIMEOUT_SECONDS`, `MAX_REGISTRY_RESPONSE_BYTES` | Interne Grenzen für Start, Anfragen und Antworten des Updaters. |
| D | `RECOVERY_CONVERGENCE_TIMEOUT_SECONDS`, `RECOVERY_CONVERGENCE_INITIAL_BACKOFF_SECONDS`, `RECOVERY_CONVERGENCE_MAX_BACKOFF_SECONDS` | Wartezeiten des Updaters bei der Wiederaufnahme nach einem Abbruch. |
| D | `DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS`, `WEB_PUSH_WORKER_INTERVAL_SECONDS` | Abfrageintervalle. Die bestehende Updates-Seite verwaltet den Sicherungszeitplan. |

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
