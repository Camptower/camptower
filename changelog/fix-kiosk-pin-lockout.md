# Kiosk-PIN-Lockout

## Zusammenfassung

- Persönliche PIN-Fehlversuche werden pro Quelle und Ziel sowie quellenweit begrenzt.
- Korrekte persönliche PINs unabhängiger Quellen werden auch während einer Zielsperre geprüft.
- Eine erfolgreiche Prüfung löscht Sperre und Fehlversuchszähler atomar.
- Falsche PINs bleiben während der Sperrfrist blockiert und zeigen weiterhin den bestehenden Sperrhinweis.
- Regressionen decken Teilnehmer, Begleitpersonen, Mehrziel-Angriffe und die Änderung der eigenen PIN ab.

## Geänderte Dateien

- `src/billing/forms.py`
- `src/billing/kiosk_security.py`
- `src/billing/models.py`
- `src/billing/views.py`
- `src/config/settings.py`
- `tests/test_kiosk.py`
- `context/domains/authentication-account.md`
- `changelog/fix-kiosk-pin-lockout.md`

## Tests

- Statisch geprüft: Quellen-Drosselung, Formularpfade, atomare PIN-Prüfung und Regressionstest-Assertionen.
- Automatisierte Tests wurden im vorgegebenen statischen Verifikationsmodus nicht ausgeführt.

## Offene Punkte

- Keine.
