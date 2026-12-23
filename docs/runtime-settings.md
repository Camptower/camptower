# Welche Einstellungen gehören in die Ersteinrichtung?

Stand der Bestandsaufnahme für #736 ist `fc2383a`. Grundlage sind
[Settings](../src/config/settings.py), [Web-Push-Schlüssel](../src/config/webpush_keys.py),
[Compose](../docker-compose.yml), das [Deployment](../deploy/docker-compose.example.yml)
und die beiden Beispiele für die Umgebung. Die Tabelle unterscheidet technische
Startvoraussetzungen von Entscheidungen bei der ersten Nutzung.

| Klasse | Einstellungen | Ort und Zeitpunkt |
| --- | --- | --- |
| Technischer Start | `DATABASE_URL`, `POSTGRES_*`, `APP_DATABASE_URL`, `WORKER_DATABASE_URL`, `BACKUP_DATABASE_URL`, `DJANGO_DB_SSL_REQUIRE`, `DJANGO_SECRET_KEY` und Fallbacks | Datenbankzugang und Schlüssel bleiben außerhalb der Datenbank. Die Produktion braucht auch gültige Hosts und einen sicheren öffentlichen Ursprung für die Kontowiederherstellung. |
| Erstzugang | `FIRST_ADMIN_SETUP_TOKEN` | Nur für die Freischaltung von `/setup/` nötig. Der Betreiber stellt den Code vorab separat bereit. Ohne Code ist der Browserzugang gesperrt. Nach Abschluss Code entfernen. Der erste Benutzer, dessen Passwort und E-Mail entstehen im bestehenden Formular. |
| Vertrauensgrenzen | `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `ACCOUNT_RECOVERY_PUBLIC_ORIGIN`, `DJANGO_HTTPS`, `DJANGO_HSTS_*`, `DJANGO_TRUST_PROXY_SSL_HEADER`, `KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES`, `AUTHELIA_SSO_*`, `PASSKEY_*`, `WEB_PUSH_ALLOWED_ORIGINS` | Extern. Die Anwendung wertet diese Angaben schon beim Prozessstart oder vor der Anmeldung aus. Änderungen erfordern abgestimmte Konfiguration und Neustart. |
| Betrieb und Neustart | Images, Build-Metadaten, Verzeichnisse, Netzwerk, Zeitzone, Compose, Portainer, Update-Agent, Healthchecks, Größen- und Zeitlimits des Agenten, Sicherungs- und Worker-Intervalle, lokale Testmodi | Deployment oder jeweiliger Dienst. Keine editierbaren Pfade, Programme, Header oder Ziele im Menü. |
| Dynamische Zahlenwerte | `CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES`, `EXPENSE_RECEIPT_CAMP_QUOTA_BYTES`, `EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES`, `EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT`, `KIOSK_EXPENSE_PENDING_REQUEST_LIMIT` | Erste Ausbaustufe. Die Prüfung läuft bei der jeweiligen Einreichung. Die Werte enthalten keine Geheimnisse, begrenzen aber den Ressourcenverbrauch und brauchen deshalb geschützte Schreibzugriffe. |
| Sensible Laufzeitoptionen | `EMAIL_DELIVERY_RETENTION_DAYS`, `ACCOUNT_RECOVERY_REQUEST_TTL_HOURS`, `WEB_PUSH_ENABLED`, `WEB_PUSH_VAPID_SUBJECT`, SMTP-Ziel und Absender | Aufbewahrung und Bereinigung können Daten löschen. Push betrifft mehrere Prozesse und externe Empfänger. Diese Optionen bleiben vorerst an ihren bisherigen Orten. SMTP hat bereits eine eigene Verwaltungsseite. |
| Geheimnisse | Datenbankpasswörter, Django-, Backup- und VAPID-Schlüssel, Setup-Code, `UPDATE_AGENT_TOKEN`, `GHCR_TOKEN`, `PORTAINER_API_KEY`, SMTP-Passwort | Keine Übernahme in die neuen Felder. VAPID unterstützt bereits externe Schlüsseldateien unter `WEB_PUSH_KEY_DIR`. SMTP verwendet den bestehenden verschlüsselten Speicher. Für weitere Geheimnisse sind getrennte externe Schlüssel, authentifizierte Verschlüsselung, Rotation und Wiederherstellung sowie gesperrter Zugriff bei fehlendem Schlüssel Voraussetzung. |

## Vorgesehener Übergang für die fünf Grenzwerte

Bei der Ersteinrichtung sind die fünf Werte optional. Leere Felder übernehmen die
bisherige Konfiguration einschließlich der Standardwerte. Das erste Konto und
die Werte werden in derselben Transaktion angelegt. Spätere Änderungen brauchen
ein aktives Superuser-Konto und dessen aktuelles lokales Passwort. Eine
SSO-Sitzung allein genügt dafür nicht.

Bei Bestandsinstallationen gilt die Umgebung bis zur ersten Speicherung oder
einmaligen Übernahme. Die zuletzt gespeicherte Version hat danach Vorrang.
Ein erneuter Import darf keine gespeicherte Version überschreiben. Jede Version
enthält die Zahlenwerte, den Zeitpunkt, die Quelle und bei Webänderungen die
Konto-ID. Eine veraltete Bearbeitung muss neu geladen werden. Niedrigere Grenzen
löschen keine Dateien oder Anträge. Sie gelten ab der nächsten Prüfung.
