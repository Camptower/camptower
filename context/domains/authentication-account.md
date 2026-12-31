# Anmeldung und Konto

**Geprüft:** 22.12.2026 gegen einen Arbeitsstand auf Basis von [CampTower](https://github.com/Camptower/camptower/tree/4b83484469dab30d0d33eef21ccfdb0191d27e4d). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Verwaltung:** Das [Passwort-Backend](../../src/billing/auth.py#L45-L62) nutzt Benutzernamen oder eine eindeutige E-Mail eines aktiven Kontos. Optionales Authelia-SSO ist getrennt und vergibt keine Rollen. [SSO und Passwort-Fallback](../../tests/test_authelia_sso.py#L21-L68).
- **Eigenes Profil und Passkeys:** Das [Profil](../../src/billing/own_profile_views.py#L64-L103) erlaubt Vorname, Nachname und Telefon, nicht Login-Adresse oder Rollen. [Profiltest](../../tests/test_own_profile.py#L11-L51). [Passkeys](../../docs/passkeys.md) sind optional und für das eigene Konto. [Regression für eigene Passkeys](../../tests/test_passkeys.py#L186-L212).
- **Kiosk:** Gemeinsamer Lager-PIN für den [Gerätezugang](../../src/billing/kiosk_access.py#L99-L116), anschließend [persönliche Anmeldung](../../src/billing/views.py#L3404-L3437). Beide Stufen getrennt prüfen. Nach erfolgreicher persönlicher Anmeldung wechseln Sitzungsschlüssel und CSRF-Token. Eine [automatische Abmeldung aus einem alten Tab](../../tests/test_kiosk.py#L231) darf die neue Sitzung nicht beenden. [Veraltete Formulare](../../tests/test_error_pages.py) liefern 403 mit festem Rückweg, ohne neues Abmeldeformular und ohne Timer. Auf einer [regulären Sperrseite am Zentralgerät](../../tests/e2e/kiosk_mobile_balance_session.spec.js#L62) bleiben die 120 Sekunden erhalten. Auch vor der Ausführung einer Bestätigungsansicht bleiben Tokenpfade durch `strict-origin` geschützt. [Regression](../../tests/test_kiosk_access.py#L156-L202). Wartung und offene Pflichten stehen unter [Einwilligungen und Kiosk](consent-kiosk.md).

Der [zentrale Kiosk](../../src/templates/billing/kiosk_base.html) verschiebt dieselbe Uhr und ihren Ansagebereich in den aktiven Dialog. Warnungen erfolgen bei 30 und 10 Sekunden Restzeit. Nutzereingaben einschließlich Mausrad und Touch im Dialog setzen die Frist zurück. Ein programmatischer Fokuswechsel, ein neues Layout oder die laufende Anzeige verlängern sie nicht.

Die Stammdaten im privaten und zentralen Teilnehmer-Kiosk verwenden dasselbe [Profiltemplate](../../src/templates/billing/kiosk_profile.html). Die Ansicht unterscheidet eigenes Profil, Kind im eigenen Familienprofil, eigenen Datensatz einer Begleitperson und Lesemodus. Die [Profiltests](../../tests/test_kiosk_profile_core.py) prüfen die bestehenden Rollengrenzen sowie Feldgruppen und Rückwege in beiden Modi.

- **Ersteinrichtung** erfolgt lokal über `createsuperuser`. Die optionale Browser-Einrichtung verlangt einen vom Betreiber gesetzten Einrichtungscode und eine leere Benutzertabelle. [Betrieb](../../deploy/README.md#ersteinrichtung) und [Tests](../../tests/test_setup_flow.py).

Die [persönliche Anmeldung](../../src/billing/kiosk_security.py) reserviert vor der PIN-Prüfung atomar Kontingente für die pseudonymisierte Netzwerkadresse und unabhängig davon für die signierte Lagerfreigabe. Für beide gelten jeweils drei Versuche pro Ziel und zwanzig insgesamt in fünf Minuten. Erfolge geben nur ihre eigene Reservierung frei. Nur konfigurierte Proxies dürfen eine einzelne Adresse über X-Forwarded-For setzen. Gemeinsame IP-Adressen teilen das Netzwerklimit. Eine zufällige Kennung pro neuer Freigabe bleibt bei Netzwechsel erhalten. Sie identifiziert kein physisches Gerät. Ältere Cookies ohne Kennung behalten Netzwerk- und Kontolimit.

Nach fünf Fehlversuchen am Konto blockiert die [atomare PIN-Prüfung](../../src/billing/models.py#L1356-L1381) Anmeldung und PIN-Wechsel für fünf Minuten, auch bei neuer Freigabe. Versuche während der Sperre verlängern sie nicht. Nach Ablauf beginnt die Zählung erneut. Eine längere progressive Sperre würde auch die Wartezeit für berechtigte Nutzer verlängern. Die [Wiederherstellung](../../src/billing/account_recovery.py) erfordert zur Bestätigung einen gültigen Einmaltoken, auch ohne Lagerfreigabe. Die Verwaltung kann die Teilnehmersperre aufheben. [Regressionen](../../tests/test_kiosk_pin_limits.py).

Das Verwaltungslogin sperrt nach fünf fehlgeschlagenen Passwortversuchen nur die pseudonymisierte Quelle für fünf Minuten. Identitätsbezogene Fehlversuche bleiben als Signal für Kontowiederherstellung und Verwaltungsanzeige gespeichert, verhindern aber nicht die Passwortprüfung aus einer anderen Quelle. [Login-Regressionen](../../tests/test_auth.py).

Die öffentliche [Passkey-Challenge-Ausgabe](../../src/billing/passkey_views.py) reserviert vor dem Schreiben der
anonymen Session ein persistentes [globales und quellgebundenes Kontingent](../../src/billing/passkey_security.py).
In fünf Minuten sind zehn Ausgaben je pseudonymisierter Quelle und 1.000 anwendungsweit zulässig. Anonyme
Challenge-Sessions laufen nach spätestens fünf Minuten ab. Nach erfolgreicher Anmeldung per Passkey oder
[Passwort](../../src/billing/views.py) gilt wieder die vorherige Sitzungsdauer. Das gilt auch nach einem
abgebrochenen Passkey-Dialog. Ein falsches Passwort hebt die Begrenzung nicht auf.
Die [Regressionen](../../tests/test_passkeys.py) belegen die Kontingente, die Speichergrenze und beide
Session-Laufzeiten als Quellassertionen.

- **Selbstbediente Änderung der Anmelde-E-Mail-Adresse (Issue #784):** Der [Workflow](../../src/billing/login_email_change.py)
  erlaubt ausschließlich aktiven, lokal verwalteten Konten mit nutzbarem SMTP und frischer Re-Authentifizierung
  (aktuelles Passwort oder einmaliger Passkey-Nachweis via [passkeys.py](../../src/billing/passkeys.py), 5 Min. gültig)
  die Änderung ihrer Login-Adresse über `/account/email/`. Die Stammdaten-Sektion im [Profil](../../src/templates/billing/own_profile.html)
  bleibt unverändert ohne E-Mail-Eingabefeld; eine eigene Sektion verlinkt auf die Änderung, zeigt ausstehende
  Bestätigungen oder Zustellfehler und bietet Abbrechen (`/account/email/cancel/`).
  Das Profilmenü öffnet den [Dialog](../../src/static/billing/contextual-dialog.js). Er übernimmt denselben
  serverseitig gerenderten E-Mail-Bereich separat vom Stammdatenformular. Bei ungespeicherten Eingaben
  fragt er vor dem Wechsel oder dem Abbruch einer Anfrage nach. Die Änderung selbst bleibt eine eigene Seite.
  Der [Browsertest](../../tests/e2e/login_email_change.spec.js) prüft den Einstieg über das Menü und die direkte Profilseite.
- **Extern verwaltete Konten (Fail-Closed):** Bei aktiviertem `AUTHELIA_SSO_ENABLED`, aktiver
  `AutheliaEmailBackend`-Session oder gesetztem `UserProfile.external_identity_managed` (dauerhaft durch
  [AutheliaSSOMiddleware](../../src/config/middleware.py) gesetzt, auch nach späterer SSO-Deaktivierung) werden alle
  lokalen Endpunkte mit 403 blockiert. Das Profil zeigt stattdessen den IdP-Hinweis und optional die validierte
  `AUTHELIA_SSO_ACCOUNT_URL` ([sso.py](../../src/config/sso.py)).
- **Outbox, Token-Aktivierung und Bestätigung:** Anfragen speichern bis zur Zustellung nur den Platzhalter
  `LOGIN_EMAIL_CHANGE_TOKEN`; der deterministische HMAC-Token wird erst in `_send_delivery` abgeleitet und nur als
  SHA-256-Digest gespeichert ([email_delivery.py](../../src/billing/email_delivery.py)). Private System-E-Mails der Art
  `email_change` sind in [email_views.py](../../src/billing/email_views.py) vollständig verborgen und werden durch
  [retention.py](../../src/billing/retention.py) bereinigt. Die Bestätigung (`/account/email/confirm/<token>/`)
  setzt stets `Cache-Control: no-store` und `Referrer-Policy: strict-origin`, mutiert niemals per GET, prüft
  CSRF, `account_state_fingerprint` sowie case-insensitive E-Mail-/Benutzernamen-Konflikte unter globaler Sperre
  (`LoginEmailChangeLock`), invalidiert offene `USER_PASSWORD`-Recovery-Tokens, benachrichtigt die alte Adresse und
  rotiert bei eingeloggtem Zielkonto den Session-Key.
  [Regressionen](../../tests/test_login_email_change.py) und [E2E](../../tests/e2e/login_email_change.spec.js).
  Das Ereignis `login_email_change_requested` enthält nur den Ereignisnamen und die Konto-ID. Der verwendete
  Faktor bleibt am Änderungsantrag gespeichert. Die [Migrationstests](../../tests/test_migrations.py) prüfen,
  dass die beiden 0107-Zweige über 0108 zusammenlaufen und bestehende Datensätze erhalten bleiben.
  Hinweis: `gunicorn_logging.redact_recovery_secrets` schwärzt `/account/email/confirm/<token>` in Access- und Fehlerlogs.
