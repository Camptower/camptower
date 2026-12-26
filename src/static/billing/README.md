# `src/static/billing`

Statische Assets der Billing-Oberflaeche.

- `app-v8.css`: Zentrales Stylesheet fuer Layout, Topbar, Formulare, Tabellen, Kennzahlen und responsive Regeln.
- `passkeys.js`: WebAuthn-Registrierung und benutzernamenloser Passkey-Login über CSRF-geschützte JSON-Endpunkte.
- `camptower-logo.svg` und `icons/camptower-icon-*.png` sind die Standardmarke und Installationssymbole. Die früheren Icon-Pfade und `logo.jpg` bleiben für ältere Installationen erhalten.

Die drei Service Worker erhalten ihre Dateiliste aus [pwa_views.py](../../billing/pwa_views.py). Bei Änderungen an diesen Dateien die Cache-Version und den exakten Test in [test_pwa.py](../../../tests/test_pwa.py) gemeinsam aktualisieren.

Das Layout ist fuer Desktop-Viewports von 1280 bis 2560 Pixel Breite sowie iPhone-Viewports um 390 bis 430 Pixel Breite ausgelegt.

Dokumentations-Screenshots werden getrennt von Laufzeit-Assets unter `docs/images/` gepflegt.

## Essenskalender-Styles

Die Day-Card-Regeln in `app-v8.css` sind mobile-first, statusbeschreibend und für helle sowie dunkle Themes ausgelegt.
