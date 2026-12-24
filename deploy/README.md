# Portainer-Deployment

Für den Deployment-Host werden Portainer Business Edition, Docker Engine und Zugriff auf GHCR benötigt. Das Repository
muss nicht geklont werden; die beiden Beispieldateien können in einen Portainer-Stack übernommen werden.

```bash
cp docker-compose.example.yml docker-compose.yml
cp .env.example .env
mkdir -p /srv/fliegerlager
```

Die [neun Pflichtwerte und alle erweiterten Einstellungen](../docs/runtime-settings.md)
sind getrennt beschrieben. Für den HTTPS-Proxy zusätzlich dessen direkte IP
festlegen und für den GHCR-Katalog einen dedizierten Lesetoken bereitstellen.
Die Portainer-Vorlage führt außerdem Image, Speicherort und Backup-Schlüssel auf.

Konfiguration für den Update-Agent einschließlich Compose-Standardwerten

- `UPDATE_AGENT_TOKEN`: internes Bearer-Token zwischen Django und Updater.
- `UPDATE_AGENT_URL`: interne Django-Adresse des Updaters; im Compose-Beispiel `http://updater:8080`.
- `APP_IMAGE`: Ziel-Image als Portainer-Stack-Variable für den `app`-Service; diese Variable darf nicht an den
  `updater`-Service übergeben werden.
- `DATABASE_URL`: PostgreSQL-Verbindung für `pg_dump`-Backups.
- `PORTAINER_URL`: Portainer-Basis-URL, zum Beispiel `https://portainer.example.org` oder `https://host:9443`.
- `PORTAINER_API_KEY`: API-Key eines dedizierten technischen Portainer-Benutzers.
- `PORTAINER_ENDPOINT_ID`: Portainer Environment/Endpoint-ID des Ziel-Stacks.
- `PORTAINER_STACK_ID`: Portainer Stack-ID des Ziel-Stacks.
- `UPDATE_ENVIRONMENT`: Umgebung des Ziel-Stacks (`dev`, `staging` oder `prod`); für produktive Portainer-Stacks auf
  `prod` setzen. Prod sieht ausschließlich Prod-Releases, Staging zusätzlich Staging-Releases und Dev alle drei Kanäle.

## Release-Kanäle

Pull Requests aus diesem Repository veröffentlichen nach erfolgreichen Tests `dev-<PR>-<SHA>` und den beweglichen
Kanal `dev`. Fork-Pull-Requests werden niemals nach GHCR veröffentlicht. Ein erfolgreicher `main`-Build veröffentlicht
beide Images als `staging-<SHA>` und `latest`. Die geschützte manuelle Prod-Pipeline nimmt nur eine bereits gebaute
Staging-Revision, prüft die identischen OCI-Revisionslabels von App und Updater und promotet deren unveränderliche
Digests nach `prod-<SHA>` und `prod`; sie führt keinen Neubau aus und verändert den Staging-Zeiger `latest` nicht.
Die Freigabe ist an den unveränderlichen Commit der Auslösung auf `main` gebunden. Falls `latest` während
der Genehmigung weiterläuft, bricht die Promotion ab; die neue Revision benötigt eine neue Freigabe.

Revisionsgebundene Tags dürfen nur neu angelegt oder mit identischem Digest erneut verwendet werden.
Die Prod-Promotion sichert beide bisherigen Digests und verifiziert nach dem Schreiben beide Kanalzeiger.
Bei einem Teilfehler versucht sie, das bisherige Paar wiederherzustellen. Bei der ersten Freigabe ohne
Prod-Tags vervollständigt die Fehlerbehandlung stattdessen das geprüfte Zielpaar. Ein bereits unvollständiges
Prod-Paar wird vor weiteren Änderungen abgewiesen. Zwei Registry-Tags lassen sich nicht atomar schreiben:
Während der Promotion kann kurzzeitig ein gemischter Stand sichtbar sein. Bei anhaltenden Registry-Fehlern
oder einem harten Runner-Abbruch ist eine manuelle Wiederherstellung anhand der protokollierten Digests nötig.
Auch Dev- und Staging-Promotionen sichern das vorherige Paar, versuchen bei Teilfehlern dessen Wiederherstellung und
prüfen die endgültigen Digests. Dieselben Grenzen bei Registry-Ausfällen und harten Abbrüchen gelten dort.
Vor dem Schreiben der Dev-Kanalzeiger wird erneut geprüft, dass der PR offen ist und sein Kopf unverändert ist.

Beim App-Build wird das OCI-Migrationsmanifest gegen die tatsächlich im Image installierten Migrationen
geprüft. Abhängigkeiten installierter Apps werden aus Djangos geladenem Migrationsgraphen übernommen,
einschließlich berechneter Abhängigkeiten wie `swappable_dependency`. Bei isolierter Dateianalyse führen
nicht auswertbare Abhängigkeiten zum Abbruch der Manifest-Erzeugung statt zu einem unvollständigen Graphen.
Weichen etwa gecachte Abhängigkeiten von den Runner-Abhängigkeiten ab, scheitert der Build;
in diesem Fall muss der veraltete Builder-Cache erneuert werden. Lokale Builds ohne Manifest (`{}`)
bleiben als unbekannte Kompatibilität eingestuft und benötigen eine Risikobestätigung.

In Portainer müssen `APP_IMAGE` und `UPDATER_IMAGE` auf die gewünschten Kanal-Tags oder — für reproduzierbare
Rollouts — auf vollständige `repo@sha256:...`-Digests zeigen. `UPDATE_ENVIRONMENT=prod` allein erteilt keine
Registry- oder Portainer-Rechte. Der Updater erhält diese Zugangsdaten ausschließlich über den `updater`-Service;
Runtime-App-Container bekommen kein GHCR-Schreibrecht.

## Service-spezifische Umgebungsvariablen

Die Compose-Dateien injizieren `.env` nicht mehr pauschal in alle Container. Jeder Dienst erhält nur die für seinen
Prozess benötigten Variablen:

- `app`: Django-/Datenbankkonfiguration, Update-Agent-Token und -URL, Web-Push-Konfiguration sowie
  Anwendungsoptionen. Portainer- und Registry-Zugangsdaten werden nicht an die App übergeben.
- `daily-settlement-backup`: Django-Secret, Django-Host-Allowlist, Datenbank-URL, Backup-Pfad und Backup-Intervall.
- `push-worker`: Django-Secret, Django-Host-Allowlist, Datenbank-URL, Web-Push-Schlüssel/-Subject, die erlaubten
  Push-Origins und das Worker-Intervall.
- `email-worker`: Django-Secret, Django-Host-Allowlist und Datenbank-URL. SMTP-Zugangsdaten liegen verschlüsselt in
  PostgreSQL; Web-Push-Schlüssel werden diesem Dienst nicht bereitgestellt.
- `account-recovery-worker`: löst öffentliche Recovery-Anfragen nach der HTTP-Antwort in E-Mail- und Push-Outbox-Einträge auf.
- `consent-publication-notice-worker`: optionaler, isolierter Worker für neutrale, metadatenbasierte Hinweise zu neuen erforderlichen Erklärungsfassungen. Er liest SMTP-Zugangsdaten nur aus der verschlüsselten Datenbankkonfiguration; keine Web-Push- oder öffentlichen Origin-Secrets werden injiziert.
- `updater`: Update-Agent-Token, Datenbank-/Backup-Konfiguration, Portainer-Zugangsdaten, Registry-Allowlist und bei
  einem GHCR-App-Image `GHCR_TOKEN` mit ausschließlich `read:packages`.

`PORTAINER_URL`, `PORTAINER_API_KEY`, `PORTAINER_ENDPOINT_ID`, `PORTAINER_STACK_ID` und `GHCR_TOKEN` dürfen nur im
`updater`-Service vorkommen. Änderungen an der Allowlist müssen durch die Compose-Konfigurationstests abgesichert
werden.

Ohne explizite `DJANGO_ALLOWED_HOSTS` leiten App und Worker den Host aus der
kanonischen HTTPS-Adresse ab. Der App-Dienst aktiviert dann automatisch
HTTPS-Weiterleitung und sichere Cookies. Bei expliziter Hostliste gelten die
bisherigen Schalter und Listen.

`ACCOUNT_RECOVERY_PUBLIC_ORIGIN` ist der exakte öffentliche HTTPS-Origin für bearbeitbare Recovery-Links. Er wird vom
App- und Account-Recovery-Worker zwingend aus `.env` gelesen und darf nicht aus Request- oder Proxy-Host-Headern
abgeleitet werden.

Der Consent-Publikationshinweis-Worker ist standardmäßig deaktiviert. Aktivierung erfolgt ausdrücklich mit
`docker compose --profile consent-notices up -d consent-publication-notice-worker` (in Portainer den Compose-Profilnamen
`consent-notices` setzen). Er läuft in fünfminütigen Abständen; jeder Pass bleibt auf fünf Jobs und 25 Empfänger
begrenzt. Temporäre Datenbank-/Speicherfehler erzeugen nur eine redigierte Fehlermeldung und werden im nächsten
Intervall erneut versucht. SMTP-Einzelfehler und unsichere Zustellfälle bleiben gemäß Outbox-Vertrag fehlgeschlagen
und werden nicht automatisch erneut versandt. Der Container verwendet `restart: unless-stopped`; ein eigener
Healthcheck ist deaktiviert, wie bei den bestehenden Worker-Containern, daher zeigt der Containerstatus nur den
Prozesszustand und keinen fachlichen Zustellerfolg an. Logs enthalten ausschließlich Zähler oder generische Fehler,
keine Empfänger, Camp-/Personennamen oder Dokumentinhalte. Das ist eine Betreiberaktivierung; sie wurde hier nicht
ausgeführt.

Optionale Variablen mit Defaults:

- `UPDATER_IMAGE`: Updater-Container-Image; Default ist `ghcr.io/camptower/camptower-updater:prod`.
- `UPDATE_HEALTH_TIMEOUT`: maximale Wartezeit auf `APP_HEALTH_URL` in Sekunden; Default `180`.
- `DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS`: Prüfintervall des Scheduler-Containers; Default `300`.
- `WEB_PUSH_WORKER_INTERVAL_SECONDS`: Prüfintervall des Push-Workers; Default `60`.
- `APP_HEALTH_URL`: Healthcheck-URL der App; Default `http://app:8000/healthz/`.
- `TARGET_SERVICE`: Compose-Service des App-Containers für Rollback-Digest-Ermittlung; Default `app`.
- `MAX_AGENT_BODY_BYTES`: maximales JSON-Request-Body-Limit des Update-Agents; Default `1048576` Bytes.
- `AGENT_READ_TIMEOUT_SECONDS`: maximale Lesedauer für einen Request-Body; Default `10` Sekunden.
- `MAX_AGENT_CONCURRENT_REQUESTS`: maximale Zahl paralleler Update-Agent-Requests; Default `8`.
- [Speicher und Kiosk](../docs/runtime-settings.md) verwaltet die fünf Grenzwerte für Anhänge, Belege und offene Anträge. Die folgenden Umgebungswerte greifen nur bis zur ersten Speicherung. Bei Bestandsinstallationen zuerst die Übernahme prüfen, dann die fünf alten Einträge entfernen.
- `CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES`: kumulatives Limit für private Consent-Dateien pro Lager, einschließlich aller unveränderlichen Revisionen; Default `536870912` Bytes (512 MiB). Das Limit betrifft Anhänge, nicht PDF-Vorlagen. Bei bestehenden Lagern bleiben alle Daten lesbar; liegt ein Bestand über dem Limit, werden weitere Anhänge abgewiesen, bis der Betreiber den Grenzwert anhebt. Vor dem Rollout den vorhandenen Datenbestand und die verfügbare Datenbankkapazität prüfen. Retention oder Löschen alter Revisionen ist eine separate Betreiberentscheidung; die Anwendung löscht keine vorhandenen Daten.
- `PERSISTENCE_DIR`: absoluter Host-Pfad für alle persistenten Daten; für Portainer wird `/srv/fliegerlager` empfohlen.
- `BACKUP_DIR`: bisheriger Host-Pfad der Backups; dient nur als Quelle bei der einmaligen Speichermigration.
- `PORTAINER_VERIFY_SSL`: Portainer-Zertifikatsprüfung; Default `true`. Für interne Portainer-Instanzen mit Self-Signed-Zertifikat `false` setzen.
- `GHCR_TOKEN`: erforderlich für den nach Veröffentlichungszeit sortierten Versionskatalog, wenn `APP_IMAGE` auf
  GHCR liegt. In Portainer als Updater-Secret mit ausschließlich `read:packages` setzen; weder App noch andere
  Dienste erhalten es. Bei einer ausschließlich benutzerdefinierten Registry bleibt die Variable leer.
- `UPDATE_REGISTRY_ALLOWED_HOSTS`: komma-separierte Liste exakter Registry-Hosts mit optionalem Port; Default
  `ghcr.io`. Erlaubt sind ausschließlich `Host[:Port]` ohne Schema, Pfad, Userinfo, Wildcards oder abschließenden
  Punkt. Benutzerdefinierte Registries müssen hier explizit eingetragen werden, zum Beispiel
  `ghcr.io,registry.example.org:5443`. Da nur GHCR chronologisch sortierbare Package-Metadaten bereitstellt, zeigt
  der Katalog für andere erlaubte Registries ausschließlich die digestgeprüften Kanalzeiger `prod`, `latest` und
  `dev`, soweit sie in der konfigurierten Umgebung sichtbar sind.
- `TZ`: Zeitzone des Updaters; Default `Europe/Berlin`.

Der Compose-Service `storage-migrate` legt die Zielstruktur an und setzt die schreibbaren App-Verzeichnisse auf
UID/GID `10001:10001`. Danach verwenden alle Container denselben Host-Ordner:

```text
/srv/fliegerlager/
  postgres/
  media/
  backups/
  updater-state/
  secrets/webpush/
  migration/
```

## PostgreSQL-Rollen

Das [Rollen-Template](postgres-roles.example.sql) richtet `camptower_app`, `camptower_worker` und
`camptower_backup` ein. Bei einer leeren Datenbank kann der App-Container seine Tabellen direkt als
`camptower_app` anlegen. Bei einer bestehenden Installation muss diese Rolle vor dem Wechsel von
`APP_DATABASE_URL` Eigentümerin der vorhandenen CampTower-Tabellen werden, einschließlich `django_migrations`.
Der App-Entrypoint führt bei jedem Start `manage.py migrate` aus.

1. Sichere die vorhandene Datenbank, stoppe die CampTower-Dienste mit Datenbankzugriff und richte die Rollen mit
   dem Template in der CampTower-Datenbank ein.
2. Ersetze `bisherige_camptower_rolle` in der folgenden Abfrage durch die bisherige Eigentümerrolle und führe
   die Abfrage in derselben Datenbank als PostgreSQL-Superuser aus. Sie erzeugt Anweisungen für Tabellen und
   eigenständige Sequenzen in `public`. PostgreSQL überträgt tabellengebundene Sequenzen zusammen mit der Tabelle.

   ```sql
   SELECT format(
       'ALTER %s %I.%I OWNER TO camptower_app;',
       CASE WHEN c.relkind = 'S' THEN 'SEQUENCE' ELSE 'TABLE' END,
       n.nspname, c.relname
   )
   FROM pg_catalog.pg_class AS c
   JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
   WHERE n.nspname = 'public'
     AND pg_catalog.pg_get_userbyid(c.relowner) = 'bisherige_camptower_rolle'
     AND c.relkind IN ('r', 'p', 'S')
     AND NOT EXISTS (
         SELECT 1 FROM pg_catalog.pg_depend AS d
         WHERE d.classid = 'pg_catalog.pg_class'::regclass
           AND d.objid = c.oid
           AND (d.deptype = 'e'
                OR (c.relkind = 'S'
                    AND d.refclassid = 'pg_catalog.pg_class'::regclass
                    AND d.refobjsubid > 0
                    AND d.deptype IN ('a', 'i')))
     )
   ORDER BY c.relkind = 'S', c.relname;
   ```

3. Prüfe die Ausgabe und führe nur die Anweisungen für CampTower-Objekte in einer Transaktion aus. Wiederhole
   die Abfrage für jede weitere bisherige CampTower-Eigentümerrolle, falls die Objekte mehreren Rollen gehören.
   Setze anschließend `APP_DATABASE_URL` auf `camptower_app` und starte die Dienste mit den jeweils zugehörigen
   Verbindungen. `camptower_worker` und `camptower_backup` brauchen keine Eigentumsrechte.

## Einmalige Migration bestehender Installationen

Die erste Bereitstellung dieser Compose-Version benötigt ein Wartungsfenster. PostgreSQL-Dateien dürfen nicht kopiert
werden, während die bisherige Datenbank läuft.

1. Vorhandenen Stack in Portainer stoppen, aber weder Stack noch Volumes löschen.
2. Im Stack `PERSISTENCE_DIR=/srv/fliegerlager` setzen. `BACKUP_DIR` muss weiterhin auf den bisherigen Backup-Pfad zeigen.
3. Die Compose-Datei dieser Version in den Stack übernehmen und den Stack neu bereitstellen.
4. In den Logs von `storage-migrate` auf `Persistence migration completed` prüfen. Erst danach starten Datenbank und App.
5. App-Healthcheck, Medien und vorhandene Abrechnungen prüfen.

Die Migration liest die drei bisherigen Named Volumes und `BACKUP_DIR`, kopiert deren Inhalt in die neue Struktur und
schreibt anschließend `migration/v1.json`. Wiederholte Starts erkennen diese Markierung und kopieren nichts erneut.
Ein `postmaster.pid`, eine inkompatible PostgreSQL-Version oder bereits vorhandene unbekannte Zieldaten führen zum
Abbruch. `PERSISTENCE_DIR` und `BACKUP_DIR` müssen verschiedene Host-Pfade sein. Die alten Volumes werden nie verändert
oder gelöscht und bleiben als Rückfalloption erhalten. Ein Rückfall
auf die alte Compose-Datei enthält allerdings keine Datenänderungen, die erst nach der Migration entstanden sind.

```bash
docker compose pull
docker compose up -d
docker compose ps
curl http://127.0.0.1:8000/healthz/
```

Standardmäßig bindet die App nur an `127.0.0.1:8000`, passend für einen Reverse Proxy auf demselben Host. Für einen
direkten Zugriff im lokalen Netz kann `APP_BIND_ADDRESS=0.0.0.0` gesetzt werden. Bei HTTPS hinter einem kontrollierten
Proxy müssen Forwarding-Header bereinigt und die direkten Proxy-IPs konfiguriert sein.
Im abgeleiteten Modus bleibt `DJANGO_TRUST_PROXY_SSL_HEADER=0`.

Damit fehlgeschlagene Lager-PIN-Eingaben pro Kiosk statt gemeinsam für alle Proxy-Clients begrenzt werden, muss
`KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES` die kommaseparierten, exakten Quell-IP-Adressen der direkten Proxys enthalten.
Maßgeblich ist die im App-Container als `REMOTE_ADDR` sichtbare Adresse; sie kann bei Docker von `127.0.0.1` abweichen.
Ohne diese Einstellung ignoriert Django `X-Forwarded-For`. Jeder eingetragene Proxy muss einen eingehenden
`X-Forwarded-For`-Header entfernen und ihn mit genau einer tatsächlichen Client-IP ersetzen, beispielsweise in Nginx:

```nginx
proxy_set_header X-Forwarded-For $remote_addr;
```

Angehängte Weiterleitungsketten wie bei `$proxy_add_x_forwarded_for` werden absichtlich nicht vertraut. Der App-Port
darf für Clients nicht unter Umgehung des konfigurierten Proxys erreichbar sein.

Guardian-Einladungslinks enthalten ein Zugangstoken im URL-Pfad. Externe Reverse-Proxys dürfen diesen Pfad und
`Referer`-Werte nicht ungefiltert protokollieren; redigiere `/guardian/access/<ticket-id>/link/<token>/` oder
deaktiviere die Protokollierung des vollständigen Request-Ziels für diese Route.

### Rate Limiting & Härtung für Go-Live (Fail2ban / Reverse Proxy)

Die Anwendung schützt Logins (Standard-Login & Kiosk-PIN) anwendungsseitig vor Brute-Force-Angriffen (Sperre nach 5 Fehlversuchen für 5 Minuten). Für den produktiven Einsatz im öffentlichen Internet wird eine ergänzende Härtung auf Infrastruktur-Ebene empfohlen:

- **Reverse Proxy Rate Limiting (Nginx / Traefik):** Richte auf dem Reverse Proxy ein Zonen-Rate-Limiting für `/login/` ein (z. B. `limit_req_zone` in Nginx), um automatisierte Bot-Anfragen direkt am Proxy abzufangen, bevor sie Python-Worker belasten.
- **Fail2ban (Host-Ebene):** Auf dem Deployment-Host kann `fail2ban` installiert werden, um die Access-Logs des Reverse Proxys auf wiederholte HTTP 429/401-Fehler zu überwachen und angreifende Client-IPs direkt per Linux-Firewall (`iptables`/`nftables`) zu sperren.

## Authelia Trusted-Header-SSO

Optional kann Authelia bereits vorhandene Django-Benutzer ueber deren eindeutige E-Mail-Adresse anmelden:

```dotenv
AUTHELIA_SSO_ENABLED=1
AUTHELIA_SSO_EMAIL_HEADER=Remote-Email
AUTHELIA_SSO_ACCOUNT_URL=https://auth.example.org/settings
```

Der Header ist nicht signiert und darf nur innerhalb der kontrollierten Proxy-Verbindung verwendet werden. Vor der
Aktivierung gelten deshalb alle folgenden Anforderungen:

- Port `8000` darf fuer Clients nicht direkt erreichbar sein; `APP_BIND_ADDRESS=127.0.0.1` beibehalten oder den Zugriff
  gleichwertig per Firewall beziehungsweise privatem Proxy-Netz sperren.
- Der Reverse Proxy entfernt jeden vom Client gesendeten `Remote-Email`-Header und setzt ihn ausschliesslich aus
  Authelias Forward-Auth-Antwort neu. Weitere Identitaetsheader wie `Remote-Groups` werden nicht an Django uebernommen.
- Bei einem Proxy-Container ist nur dessen feste Quell-IP zu vertrauen. Ein komplettes gemeinsam genutztes Docker-Netz
  ist keine ausreichende Vertrauensgrenze.
- Jede Authelia-E-Mail muss case-insensitiv genau einem aktiven Django-Konto entsprechen. Unbekannte, doppelte,
  ungueltige und inaktive Konten werden mit einer generischen Antwort abgelehnt.
- `AUTHELIA_SSO_ACCOUNT_URL` ist optional und muss eine gueltige HTTPS-URL ohne Zugangsdaten, Fragment oder
  Steuerzeichen sein (Klartext-HTTP ist nur im Debug-Modus fuer `localhost`/`127.0.0.1` erlaubt).

Django legt keine Benutzer an und veraendert weder Gruppen noch `is_staff`/`is_superuser`. Die vorhandenen
Anwendungsrollen bleiben allein fuer die Autorisierung massgeblich. Fehlt der konfigurierte Header, bleibt der
Passwort-Login als Fallback verfuegbar. Konten, die einmal per Authelia authentifiziert wurden, werden dauerhaft als
extern verwaltet markiert und koennen ihre Anmelde-E-Mail-Adresse nicht lokal aendern — auch dann nicht, wenn SSO
spaeter deaktiviert wird.

## Passkey-/WebAuthn-Anmeldung

Im [Betreiberbereich](../docs/runtime-settings.md#was-sich-im-betreiberbereich-ändern-lässt)
lassen sich Passkeys und deren Anzeigename für die exakte, verifizierte
HTTPS-Adresse verwalten. Die folgende ältere Konfiguration bleibt vor
der Übernahme wirksam. Explizite RP-IDs und Origins vor einem Wechsel prüfen.

```dotenv
PASSKEY_ENABLED=1
PASSKEY_RP_ID=app.example.org
PASSKEY_RP_NAME=Fliegerlager-Abrechnung
PASSKEY_ORIGIN=https://app.example.org
```

`PASSKEY_RP_ID` enthält ausschließlich den öffentlichen Domainnamen; IP-Adressen sind nicht zulässig.
`PASSKEY_ORIGIN` muss dem im Browser sichtbaren Origin einschließlich Schema und gegebenenfalls Port exakt
entsprechen. Außerhalb von `localhost` ist HTTPS Pflicht.
Ein späterer Wechsel der RP-ID macht bereits registrierte Credentials unbrauchbar. Deshalb muss vor Domainwechseln
der Passwort- oder Authelia-Fallback geprüft werden. Weitere Sicherheits- und Recovery-Hinweise stehen in
[`../docs/passkeys.md`](../docs/passkeys.md).

## PWA und Web Push

Die PWA funktioniert ohne zusätzliche Konfiguration. Für Push wird das
bestehende VAPID-Schlüsselpaar außerhalb der Datenbank benötigt. Bereits
konfigurierte `WEB_PUSH_VAPID_PUBLIC_KEY` und `WEB_PUSH_VAPID_PRIVATE_KEY`
haben Vorrang vor den Dateien in `PERSISTENCE_DIR/secrets/webpush/`.
Bei einer neuen Installation ohne Paar kann der Betreiber nach der
Speichereinrichtung das vorhandene Werkzeug einmalig im App-Container
ausführen. Die Aktivierung gilt nur für diesen Werkzeugaufruf. Bei einer
Wiederherstellung zuerst die gesicherten Dateien einspielen.

```bash
docker compose run --rm --no-deps -e WEB_PUSH_ENABLED=1 --entrypoint python app -m config.webpush_keys
```

Anschließend die erlaubten Push-Dienste festlegen und App, Push- und
Recovery-Worker neu erstellen. Unter **Betreiberbereich → Web Push**
den öffentlichen VAPID-Kontakt und das Intervall bestätigen, dann aktivieren.
Bisherige `WEB_PUSH_ENABLED`, `WEB_PUSH_VAPID_SUBJECT` und
`WEB_PUSH_WORKER_INTERVAL_SECONDS` erst nach der Übernahme entfernen.
Bei über die Umgebung aktiviertem Push bleibt die bisherige
Schlüsselinitialisierung beim App-Start erhalten.

Der private Schlüssel darf nicht in Git, Logs oder Screenshots gelangen. Der gesamte persistente Ordner muss in die
Host-Backupstrategie aufgenommen werden. Eine Schlüsselrotation macht bestehende Browser-Subscriptions unbrauchbar;
betroffene Geräte müssen Push danach erneut aktivieren.

`WEB_PUSH_ALLOWED_ORIGINS` ist eine kommaseparierte Liste exakter Origins der tatsächlich eingesetzten Browser-
Pushdienste, zum Beispiel `https://push.example.org` ohne Pfad. Es werden ausschließlich HTTPS, der effektive Port
443, Hostnamen ohne Userinfo/IP-Literal/Platzhalter und eine exakte Origin-Übereinstimmung akzeptiert. Die Liste bleibt
standardmäßig leer (Fail-Closed); der Betreiber muss die in der eigenen Browser-/Push-Service-Konfiguration verwendeten
Origins vor der Aktivierung eintragen. Die Anwendung führt keine DNS-Auflösung als Vertrauensentscheidung durch.
Redirects werden beim Versand nicht verfolgt. Eine restriktive Egress-Regel des Container-/Proxy-Netzes bleibt als
Defense in Depth erforderlich.

Der Service `push-worker` erzeugt terminierte Erinnerungen und verarbeitet die Datenbank-Outbox. Zentrale Tablets
verwenden `/central/kiosk/` und bieten keine Push-Aktivierung an. Weitere Betriebsdetails stehen in
[`../docs/pwa-push.md`](../docs/pwa-push.md).

## Manueller E-Mail-Versand

SMTP-Host, Zugangsdaten, Transportverschlüsselung und Absender werden nicht in `.env`, sondern durch einen Admin unter
**E-Mail** im Webinterface gepflegt. Das SMTP-Passwort liegt verschlüsselt in PostgreSQL; die Schlüsselableitung nutzt
den vorhandenen `DJANGO_SECRET_KEY`. Nach dessen Rotation muss das SMTP-Passwort erneut gespeichert werden.

Der Service `email-worker` verarbeitet ausschließlich Informations- und Rechnungs-E-Mails, die ein Admin nach einer
Empfängervorschau ausdrücklich bestätigt hat. Er benötigt ausgehenden Zugriff auf den konfigurierten SMTP-Server,
veröffentlicht aber keinen Port. Betriebs- und Sicherheitshinweise stehen in
[`../docs/email-delivery.md`](../docs/email-delivery.md).

## Hochgeladene Belege und Encryption at Rest

Hochgeladene Auslagen-Belege werden unter `PERSISTENCE_DIR/media/receipts/` mit zufälligen Dateinamen, restriktiven
Dateirechten (`0600`/`0700`) und immer aktiver AES-256-GCM-Verschlüsselung abgelegt (abgeleitet via HKDF-SHA256 aus
`DJANGO_SECRET_KEY`). Ein direkter `/media/`-Endpunkt ist nicht aktiv; der Abruf erfolgt ausschließlich autorisiert über
die Beleg-Ansichten und den KJFP-Export.

- **Bestandsbelege & Schlüsselrotation:** Nach einem Upgrade oder vor dem Entfernen eines alten `DJANGO_SECRET_KEY` den
  vorherigen Schlüssel vorübergehend in `DJANGO_SECRET_KEY_FALLBACKS` eintragen und die Umschluesselung ausführen:
  ```bash
  docker compose exec app python manage.py encrypt_receipts --dry-run
  docker compose exec app python manage.py encrypt_receipts
  ```
  Danach kann der alte Schlüssel aus `DJANGO_SECRET_KEY_FALLBACKS` entfernt werden.
- **Verwaiste Belegdateien bereinigen:** Beim Löschen von Auslagen, Teilnehmenden oder Lagern sowie beim Ersetzen von
  Belegen werden veraltete Dateien nach erfolgreichem DB-Commit automatisch entfernt. Ältere Altlasten lassen sich mit
  Probelauf prüfen und gezielt bereinigen:
  ```bash
  docker compose exec app python manage.py cleanup_orphan_receipts
  docker compose exec app python manage.py cleanup_orphan_receipts --apply
  ```
- **Host- und Backup-Schutz:** Die App-Verschlüsselung der Belege schützt `PERSISTENCE_DIR/media/` isoliert (z. B. bei
  einzelnem Dateileak). Da PostgreSQL-Datenbank, Backups und `.env` jedoch gemeinsam betrieben werden, ersetzt dies keine
  Volume-/Datenträgerverschlüsselung (z. B. LUKS) und keine verschlüsselten Offsite-Backups auf dem Host.

## Fehlerdiagnose bei Passwort- und PIN-Wiederherstellung

Eine erfolgreiche Anfrage bestätigt nur, dass die App sie angenommen hat. Danach verarbeitet `account-recovery-worker`
die gespeicherte Anfrage und legt je nach aktivem Kontaktweg Einträge für `email-worker` und/oder `push-worker` an.
Der Browser zeigt aus Datenschutzgründen dieselbe Bestätigung auch dann, wenn kein passendes Konto oder kein nutzbarer
Kontaktweg vorhanden ist. Eine Rücksetzung über die Teilnehmerauswahl und eine Rücksetzung per E-Mail laufen beide
durch diese Worker-Kette.

Bei einer Meldung, dass weder E-Mail noch Push angekommen ist, zuerst Zeitpunkt und verwendeten Stack festhalten und
die drei Worker zusammen mit der App prüfen:

```bash
docker compose ps app account-recovery-worker email-worker push-worker
docker compose logs --since=2h --tail=300 app account-recovery-worker email-worker push-worker
```

Die Logs nicht öffentlich teilen. Sie können Betriebsdetails enthalten. Prüfen, dass alle Container laufen und keine
Migration, Datenbankverbindung oder Konfigurationsprüfung den Start des Recovery-Workers verhindert. App und
Recovery-Worker benötigen denselben `ACCOUNT_RECOVERY_PUBLIC_ORIGIN`; der Worker bricht bei fehlender oder ungültiger
Origin-Konfiguration ab.

Danach in PostgreSQL ausschließlich aggregierte Zustände prüfen, ohne Identifikatoren, Nachrichtenkörper, Token oder
Push-Endpunkte auszugeben:

```sql
SELECT status, count(*) FROM billing_accountrecoverydeliveryrequest GROUP BY status ORDER BY status;
SELECT status, count(*) FROM billing_emaildelivery GROUP BY status ORDER BY status;
SELECT status, count(*) FROM billing_pushmessage GROUP BY status ORDER BY status;
```

Tabellennamen können sich je nach projektspezifischem Django-Tabellenpräfix unterscheiden. `pending` oder länger
`processing` bei Recovery-Anfragen weist auf den ersten Worker-Schritt oder eine abgelaufene Verarbeitung hin.
Recovery-Anfragen verschwinden nach erfolgreicher Auflösung; anschließend sind die E-Mail- und Push-Outboxen
maßgeblich. `pending`/`failed` bei E-Mail deutet auf SMTP-Konfiguration, Erreichbarkeit oder Empfängerprüfung.
Bei Push zusätzlich `WEB_PUSH_ENABLED`, die VAPID-Konfiguration, `WEB_PUSH_ALLOWED_ORIGINS` und eine für
PIN-Wiederherstellung bestätigte aktive Browser-Subscription prüfen. PIN-Recovery verwendet keine unbestätigten
Push-Subscriptions.

Vor einem erneuten Antrag zuerst feststellen, ob bereits ein Link zugestellt oder eingeplant wurde. Ein erneuter
Antrag kann neue Recovery-Fähigkeiten ausstellen und bestehende ungültig machen; daher alte Links nicht weitergeben
oder erneut verwenden. Weder PINs noch Passwörter oder Recovery-Links in Logs, SQL-Ausgaben oder Support-Nachrichten
kopieren. Nach einer bestätigten PIN-Änderung werden die zugehörigen Push-Subscriptions widerrufen und müssen auf dem
Gerät neu aktiviert werden.

Die lokale Worker-Abdeckung prüft Dropdown- und E-Mail-Anfragen für Teilnehmer und Begleitpersonen über beide
Delivery-Worker. Sie ersetzt keine Prüfung des tatsächlichen Produktionsstacks. Wenn die Zustände oder Logs einen
laufenden Produktionsfehler zeigen, die Diagnose mit Zeitpunkt, Stack-Revision, Workerzustand und aggregierten
Outbox-Counts an den Deployment-Verantwortlichen geben; daraus allein keine Produktionsbehebung ableiten.

## Updates

### Umstellung der Container-Registry auf CampTower

Bestehende Portainer-Stacks, die noch auf `ghcr.io/lsf-wesel-rheinhausen/lsf-fliegerlager-webapp` zeigen, müssen nach dem ersten CampTower-Release die Stack-Variablen `APP_IMAGE` und `UPDATER_IMAGE` auf `ghcr.io/camptower/camptower:prod` bzw. `ghcr.io/camptower/camptower-updater:prod` (oder den gewünschten Kanal `latest` / `dev`) umstellen. Die bisherigen Laufzeit-Defaults (`COMPOSE_PROJECT_NAME`, `POSTGRES_DB`, `POSTGRES_USER`, `PERSISTENCE_DIR`) bleiben unverändert, und der Update-Agent liest ältere `io.lsf-fliegerlager.*`-OCI-Labels weiterhin als Fallback.

### First Upgrade auf den entkoppelten Updater

Vor dem ersten normalen Update mit dieser Version muss die aktive Stack-Definition kontrolliert aktualisiert werden:

1. Die aktuelle [`docker-compose.example.yml`](docker-compose.example.yml) in Portainer mit der aktiven Definition
   vergleichen und übernehmen. Insbesondere darf `APP_IMAGE` nicht in der Environment des `updater`-Service stehen.
   Dessen Konfiguration muss direkt ausgeschrieben sein: YAML-Aliase, Anchors und Merge-Keys im `updater`-Block vor
   dem Upgrade auflösen; `env_file` und `extends` werden dort ebenfalls nicht akzeptiert.
2. Den Stack neu bereitstellen und warten, bis der `updater`-Container neu gestartet ist.
3. Den Health-Status von `updater` und `app` in Portainer prüfen; beide müssen healthy sein. Zusätzlich darf der
   Updater-Healthcheck intern mit `GET /healthz` geprüft werden.
4. Erst danach den normalen Update-Check (`POST /check`) und anschließend die bestätigte Installation
   (`POST /install`) verwenden.

Ein noch nicht migrierter Altstack wird bewusst vor der Kandidatenerzeugung abgewiesen. Dadurch kann eine Änderung von
`APP_IMAGE` den laufenden Updater beim ersten Upgrade nicht mehr ersetzen oder mit einer neuen Environment starten.

### Recovery nach einem Updater-Neustart

Der Updater startet erst, wenn der `app`-Service healthy ist, und überbrückt vor dem Server-Bind nur transiente
Portainer-Verbindungsfehler mit begrenztem Backoff. Nach einem Neustart mit persistiertem Updatezustand wartet die
Recovery begrenzt auf einen eindeutigen App-Runtime-Digest und den Healthcheck. Ein einmalig fehlender oder mehrfach
sichtbarer App-Container löst deshalb keinen sofortigen Stack-Redeploy aus.

Sind Ziel- und Rollback-Image identisch, wird der Stack nicht automatisch redeployt: Ein healthy verifiziertes Ziel
wird als `complete` mit `target_verified` abgeschlossen. Ohne diesen Nachweis bleibt der Zustand
`recovery_required` und verlangt einen kontrollierten manuellen Eingriff.

Ein Django-Superuser öffnet **Updates**, prüft die ausgewählte erlaubte Version und bestätigt die Installation.
Die Standardauswahl bevorzugt den verifizierten Zeiger des eigenen Kanals (`prod`, `latest` oder `dev`).
Ein geprüfter, noch installierbarer Kandidat bleibt ausgewählt. Nach einer Prüfung ohne verfügbares
Update folgt die Auswahl wieder dem aktuellen Kanalzeiger; eine ausdrückliche Versionsauswahl hat Vorrang.
Die erlaubten Kanalzeiger werden direkt aufgelöst, unabhängig davon, ob sie im begrenzten GHCR-Verlauf
enthalten sind. Die Zeit-, Parallelitäts- und Versionslimits des Katalogs bleiben dabei erhalten.
Endet die Paginierung durch einen Timeout am Ablauf ihres Zeitbudgets, werden bereits validierte
Verlaufseinträge weiterverwendet und die Kanalzeiger im verbleibenden Budget geprüft. Authentifizierungs-
und Formatfehler bleiben Fehler.
Fehlt dieser, wird der neueste gültige Eintrag aus dem für die Umgebung erlaubten Katalog vorgeschlagen,
einschließlich geerbter Releases. Ein leerer Katalog bleibt ein Fehler.
Nicht zusammengeführte Migrationszweige gelten als bestätigungspflichtiges Risiko; erst eine gültige
Merge-Migration stellt wieder einen eindeutigen Endknoten der jeweiligen App her.
Der Updater liest die OCI-Metadaten aus GHCR und speichert den dabei validierten `repo@sha256:...`-Digest als freigegebenen
Installationskandidaten. `/install` verwendet ausschließlich diesen gespeicherten Digest und fragt das bewegliche Tag
nicht erneut ab. Vor dem Update ermittelt der Updater den unveränderlichen Digest des laufenden App-Containers,
erstellt ein Backup unter `BACKUP_DIR`, setzt `APP_IMAGE` über die Portainer-API und wartet auf `APP_HEALTH_URL`.
Anschließend wird der tatsächlich laufende RepoDigest erneut gelesen und exakt mit dem freigegebenen Digest verglichen.
Schlägt ein Schritt fehl oder stimmt der Digest nicht überein, setzt der Updater `APP_IMAGE` auf den vorher ermittelten
unveränderlichen Digest zurück und redeployt den Stack erneut. Datenbankmigrationen werden nicht automatisch
zurückgerollt; das erzeugte Backup bleibt für eine kontrollierte Wiederherstellung erhalten.

Der Update-Agent akzeptiert nur Requests mit `Content-Length`, begrenzt den JSON-Body und weist unvollständige oder zu
langsam gelesene Bodies mit generischen Fehlern zurück. Eine feste Semaphore begrenzt die Anzahl paralleler Requests.
Backups teilen sich einen Lock; während eines laufenden Backups antwortet `POST /backup` mit HTTP 409. Archivnamen
enthalten einen kryptografischen Zufallssuffix und werden exklusiv angelegt, sodass auch gleiche Zeitstempel keine
vorhandenen Archive überschreiben.

Der Updater erhält keinen Docker-Socket und keine lokal eingebundenen Compose-Dateien. Die aktive Definition liest er
ausschließlich über den begrenzten Portainer-Stackvertrag. Er hat keinen veröffentlichten Port, akzeptiert nur das
gemeinsame `UPDATE_AGENT_TOKEN` und darf nicht in ein öffentlich erreichbares Netzwerk gelegt werden.

Der Portainer API-Key gehört einem dedizierten technischen Benutzer oder Service-Account. Er benötigt nur Zugriff auf
die Ziel-Environment und Rechte zum Lesen, Aktualisieren und Redeployen genau dieses Ziel-Stacks. Registry-Pull-Rechte
sind nur nötig, falls Portainer sie für den Redeploy des Stacks verlangt. Nicht erforderlich und nicht zu vergeben sind
Admin-Rechte, User-/Team-Verwaltung sowie Zugriff auf andere Environments oder Stacks.

GHCR ist für dieses Projekt öffentlich lesbar. Die GitHub-Package-Versionen-API verlangt dennoch `read:packages`;
deshalb benötigt der Update-Agent für GHCR-App-Images `GHCR_TOKEN` für den chronologisch korrekten Katalog. Er sendet
dieses Credential ausschließlich an `api.github.com` für die fest konstruierte Package-Versionen-URL und an den exakt validierten Host
`ghcr.io` für Registry-Lesezugriffe. Ohne Token ist für ein GHCR-App-Image kein Versionskatalog abrufbar; der Updater
führt dadurch kein Update auf Basis einer unvollständigen oder falsch sortierten Liste aus. Benutzerdefinierte
Registries verwenden ausschließlich ihre digestgeprüften Kanalzeiger und benötigen dieses GitHub-Credential nicht.
Discovery-Requests verwenden nur HTTPS und ausschließlich Hosts aus `UPDATE_REGISTRY_ALLOWED_HOSTS`; private,
reservierte und anderweitig spezielle IP-Literale sowie nicht exakt erlaubte Hosts werden ohne DNS-Vertrauensprüfung
abgewiesen. Registry- und Token-Endpunkte dürfen nicht redirecten, sodass Credentials und Bearer-Tokens den geprüften
Host nicht verlassen.

## Manuelle Wartung

```bash
docker compose logs --tail=200 app updater db
docker compose exec -T db sh -c 'pg_dump --clean --if-exists --no-owner --no-privileges -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > backups/manual-backup.sql.gz
docker compose pull
docker compose up -d
```

## Ersteinrichtung

Nach dem Start den ersten Administrator am Server mit `docker compose exec app python manage.py createsuperuser` anlegen. Bei lokaler Entwicklung genügt `python src/manage.py createsuperuser`. Die Einrichtung über den Browser ist standardmäßig deaktiviert.

Für die optionale Einrichtung über HTTPS oder einen lokalen Tunnel einen eigenen Zufallswert mit `python -c "import secrets; print(secrets.token_urlsafe(32))"` erzeugen. Den Wert als `FIRST_ADMIN_SETUP_TOKEN` nur für den App-Dienst konfigurieren. Den Dienst neu erstellen und den Wert in das Feld „Einrichtungscode“ eingeben. Keine Links, Logs oder geteilten Konfigurationsdateien für den Code verwenden. Nach dem Anlegen des Kontos die Variable entfernen und den App-Dienst neu erstellen. Die Einrichtung bleibt bei vorhandenem Benutzer gesperrt. Vor einer erneuten Einrichtung nach einem Datenbankreset einen neuen Wert wählen.
