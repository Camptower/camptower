# Passwortlogin gegen verteilte Sperrversuche absichern

## Zusammenfassung

- Die harte Fünf-Minuten-Sperre des Verwaltungslogins gilt nur noch je pseudonymisierter Quelle.
- Identitätsbezogene Fehlversuche bleiben für Verwaltungs- und Wiederherstellungsabläufe verfügbar, blockieren aber keine gültige Anmeldung aus einer sauberen Quelle.

## Geänderte Dateien

- `src/billing/kiosk_security.py`
- `tests/test_auth.py`
- `context/domains/authentication-account.md`
- `changelog/fix-login-identifier-lockout.md`

## Tests

- Die Login-Regressionen decken gültige Benutzernamen-, E-Mail-, Groß-/Kleinschreibungs- und Whitespace-Varianten nach verteilten Fehlversuchen ab.
- Bestehende Regressionen sichern die harte Begrenzung derselben Quelle und vertrauenswürdige Proxy-Adressen ab.

## Offene Punkte

- Keine.
