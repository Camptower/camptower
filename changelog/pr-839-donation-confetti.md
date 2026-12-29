Nach einer erfolgreich gebuchten Spende zeigt der Kiosk einmal kurz Konfetti. Bei reduzierter Bewegung bleibt die Bestätigung mit dem Betrag ohne Animation sichtbar.

- Geändert wurden die Erfolgsmeldung in `billing/views.py`, das Kiosk-Template `kiosk_home.html` und der Browsertest in `fliegerlager.spec.js`. Ansichten liegen in `docs/design/kiosk/donation/`.
- Playwright prüft Bestätigung, Bewegungseinstellung, ungültige Beträge, Zurücknavigation und Neuladen. Die Buchung und ihre Berechtigungsprüfung bleiben unverändert.
- Keine offenen fachlichen Punkte.
