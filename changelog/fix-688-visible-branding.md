# #688 Teil 2 · Produktnamen in Nachrichten und Downloads

## Änderungen

- `account_recovery.py` und `email_delivery.py` übernehmen den Instanznamen aus #848 für neue Passwortmails der Verwaltung und den Testbetreff. Ohne eigenen Namen erscheint CampTower. Bestehende Nachrichten, Absender und Zugangsdaten bleiben erhalten.
- `camp_downloads.html`, `views.py` und `exporters.py` bieten die Arbeitsmappe als `camptower-<Jahr>.xlsx` an. Ihr Dokumenttitel nennt Instanz und Veranstaltung. Der direkte Abruf ohne `?filename=camptower` bleibt kompatibel. Freitext gelangt nie in den Dateinamen.
- `pwa_views.py`, die drei SVG-Icons und der Ersatztitel für Push in `service_worker.js` verwenden CampTower. Die Manifest-IDs, Scopes und Cache-Regeln bleiben gleich. Betriebssysteme können installierte Namen und Symbole zwischenspeichern.
- `legal_templates.py` benennt das Produkt in den beiden optionalen Beispielen. Gespeicherte Texte bleiben erhalten. Die Kontextkarten für Kommunikation, Abrechnung und Rechtsseiten dokumentieren die Grenzen.

## Abgleich und offene Punkte

- Auf Main `e5f4611` bereits erledigt sind PDF-Briefkopf und Fußzeile ohne feste Vereinsanschrift, das öffentliche Instanzlogo, die Kiosk- und Offline-Logos sowie die aktiven PNG-Icons. Abrechnungsdaten und historische Belege bleiben unverändert.
- Fliegerlager bleibt als Veranstaltungsart oder eingegebener Name erhalten. Die Seiten- und Administrationstitel sowie die Navigationsbeschriftung in den Basisvorlagen bleiben für das UI-Audit A11 offen. Passkey-Vorgaben und bestehende technische Kennungen bleiben aus Kompatibilitätsgründen bestehen.

## Prüfungen

- `tests/test_visible_branding.py` prüft echte XLSX- und PDF-Ausgaben, historische Werte, die Beispieltexte, SVG-Titel und den Push-Fallback. Ergänzende Regressionen in `test_account_recovery.py`, `test_mail_provider_integration.py`, `test_branding.py`, `test_legal_pages.py`, `test_admin_redesign.py` und `test_view_permissions.py` prüfen insbesondere Rollen und die bestehende Konfiguration.
- Chromium prüft die Einstellungen in `branding.spec.js`, die Vorlagen in `legal_pages.spec.js` und den Downloadweg in `fliegerlager.spec.js`. Vollständige CI steht bis zur PR-Freigabe aus.
