# Kontrast und reduzierte Bewegung (#524, #348)

## Verhalten

„Hoher Kontrast“ folgt zunächst der Systemeinstellung. Der bestehende Schalter speichert „An“ und „Aus“ unabhängig vom Farbschema. Auf schmalen Bildschirmen bleiben bei Anmeldung, Kontowiederherstellung und gesperrtem Impressum beide Schalter vollständig sichtbar. Bei erzwungenen Farben nutzen die Schalter die Systempalette. In der Lageranlage wechseln Knopf und Schalterfläche dabei ohne Zwischenfarben.

Bei reduzierter Bewegung wechseln Schalter und Registrierungsfortschritt direkt. Ein Haken markiert erledigte Schritte, die Unterstreichung den aktuellen Schritt. Die Kioskhilfe behält ihre Textanleitungen und blendet animierte Beispiele aus.

## Geänderte Dateien

- `src/static/billing/theme.js`, `app-v8.css`, `admin-redesign.css` und `camp-settings.css` regeln Darstellung, Fokus und Bewegung. [Die Designnotiz](../docs/design/foundations/high-contrast.md) beschreibt die geprüften Farben.
- `src/billing/pwa_views.py` erhöht die Cache-Version von 96 auf 97. Damit verwendet die Verwaltung Version 101, der private Kiosk Version 99 einschließlich der Variante `private-v2` und der zentrale Kiosk Version 98.

## Prüfungen und offene Punkte

- `tests/test_motion_audit.py`, `tests/test_pwa.py` und `tests/test_offline_shifts.py` prüfen CSS und Cache-Stände.
- `tests/e2e/contrast_mode.spec.js`, `accessibility_navigation_focus.spec.js`, `camp_list_and_create.spec.js` und `consent_checkbox_visual.spec.js` prüfen Farben, Tastatur und Zustände. Der Einwilligungstest stellt das zuvor aktive Lager wieder her.
- `tests/e2e/offline_shifts.spec.js` prüft den Wechsel zum privaten Cache 99 mit dem Branding aus #848 und den einmaligen Abgleich einer offenen Anfrage. Vor der Freigabe den Cache-Stand erneut mit #851 abgleichen. Erzwungene Farben wurden im Browser emuliert.
