# Anmeldung und Konto

**Geprüft:** 22.12.2026 gegen einen Arbeitsstand auf Basis von [CampTower](https://github.com/Camptower/camptower/tree/4b83484469dab30d0d33eef21ccfdb0191d27e4d). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Verwaltung:** Das [Passwort-Backend](../../src/billing/auth.py#L45-L62) nutzt Benutzernamen oder eine eindeutige E-Mail eines aktiven Kontos. Optionales Authelia-SSO ist getrennt und vergibt keine Rollen. [SSO und Passwort-Fallback](../../tests/test_authelia_sso.py#L21-L68).
- **Eigenes Profil und Passkeys:** Das [Profil](../../src/billing/own_profile_views.py#L64-L103) erlaubt Vorname, Nachname und Telefon, nicht Login-Adresse oder Rollen. [Profiltest](../../tests/test_own_profile.py#L11-L51). [Passkeys](../../docs/passkeys.md) sind optional und für das eigene Konto. [Regression für eigene Passkeys](../../tests/test_passkeys.py#L186-L212).
- **Kiosk:** Gemeinsamer Lager-PIN für den [Gerätezugang](../../src/billing/kiosk_access.py#L99-L116), anschließend [persönliche Anmeldung](../../src/billing/views.py#L3087-L3118). Beide Stufen getrennt prüfen. [Regression](../../tests/test_kiosk_access.py#L156-L202). Wartung und offene Pflichten stehen unter [Einwilligungen und Kiosk](consent-kiosk.md).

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
