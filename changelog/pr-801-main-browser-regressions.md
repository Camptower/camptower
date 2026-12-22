# Kiosk-Zurück-Navigation und Firefox-Subpixel-Toleranz

## Änderungen

- Angemeldete Kiosk-Seiten im privaten und zentralen Modus enthalten einen CSP-Nonce-geschützten BFCache-Schutz, der bei persistierter `pagehide`-/`pageshow`-Navigation den Inhalt verbirgt und die Seite neu lädt; der automatische Abmelde-Timer bricht bei persistiertem `pagehide` laufende Timer ab und startet nach `visibilitychange` nur bei sichtbarem Dokument neu. Unangemeldete Kiosk-Seiten geben diesen Schutz nicht aus.
- Das Kiosk-Loginformular setzt das Ziel explizit auf `kiosk_urls.login` und synchronisiert einen abweichenden Browserpfad über `window.history.replaceState` nur beim direkten Aufruf der Login-Seite (nicht bei Fehlerantworten der Selbstregistrierung). Dadurch bleibt die Zurück-Navigation nach Abmeldung oder Zeitüberschreitung in WebKit auf der kanonischen Login-URL.
- Im Desktop-Layouttest für Kiosk-Hinweise und Einzelgetränke ersetzt eine Subpixel-Toleranz (`< 0.1px`) den strikten Gleichheitsvergleich der Breiten, um die Firefox-/Gecko-Rundung um ca. `1/60` CSS-Pixel abzufangen.
- `PWA_CACHE_VERSION` muss nicht erhöht werden, da keine in `service_worker()` aufgeführte statische Datei geändert wurde.

## Geänderte Dateien

- `src/templates/billing/kiosk_base.html`
- `src/templates/billing/kiosk_login.html`
- `tests/test_kiosk.py`
- `tests/e2e/kiosk_mobile_balance_session.spec.js`
- `tests/e2e/fliegerlager.spec.js`
- `changelog/fix-main-browser-regressions.md`

## Prüfung und offene Punkte

Lokal wurden `ruff check`, `ruff format --check`, `node --check` sowie ein Python-Playwright-Nachweis über Chromium, Firefox und WebKit gegen den Service Worker und die CSP-Nonce-Skripte ausgeführt. Die lokale Ausführung von `pytest-django` und `@playwright/test` war durch blockierten ausgehenden DNS-Zugriff auf PyPI und npmjs nicht möglich; die vollständige Django- und Playwright-Abnahme erfolgt in der PR-CI auf GitHub Actions.
