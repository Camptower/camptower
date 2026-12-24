# Lagerübersicht (`/camps/`) und Lager anlegen (`/camps/new/`) überarbeitet

- **Lagerübersicht (`/camps/`):**
  - Vollbreiter, ruhiger Leerzustand (`camp-list-panel--empty`, `camp-list-empty-row`, `data-camp-list-empty`) ohne Tabellenschatten, ohne doppelten „Lager anlegen“-Link und mit rollenabhängigem Hinweistext.
  - Such- und Sortierleiste wird im Leerzustand nicht angezeigt (`src/static/billing/table_tools.js`). Bei aktivem Filter ohne Treffer erscheint eine ruhige Filter-Leer-Karte (`[data-table-empty-filter]`).
  - Ausbalancierte Such- und Sortierleiste (Desktop-Suchfeld >= 280 px, Sortierauswahl rechts; mobil vollbreit gestapelt) sowie einheitliche 3-Spalten-Lagerkarten (Container max. 1200 px) mit Tabellenziffern. Alle Lagerlisten-Regeln in `src/static/billing/camp-list.css` sind auf `.camp-list-heading` / `.camp-list-panel` begrenzt; `user_list.html` bleibt unverändert.
  - Deutsches Datumsformat im Zeitraum (`TT.MM.JJJJ – TT.MM.JJJJ`, `Ab TT.MM.JJJJ`, `Bis TT.MM.JJJJ`, `Nicht angegeben`) inkl. `data-sort-value` statt leerem ` - `.
- **Lager anlegen (`/camps/new/`):**
  - Eigenes Template `src/templates/billing/camp_create.html` auf Basis von `camp-settings.css` mit 4 logisch gruppierten Karten: *Stammdaten*, *Zeitraum*, *Betrieb & Finanzen* und *Nutzerfunktionen* (2-spaltiges Gruppenraster über gemeinsame Konstante `CAMP_FEATURE_GROUPS`).
  - Einheitliche, barrierefreie native Switch-Komponente (`.camp-toggle-row`, `.camp-toggle-label`, `.camp-toggle-input`, `role="switch"`) für alle 15 Schalter (`Aktiv`, `Rechnungen im Kiosk anzeigen` sowie alle 13 Nutzerfunktionen in den 4 Gruppen) mit linksbündigem Label, rechts ausgerichtetem 36×20-px-Track und >= 44 px Touch-Fläche (Light, Dark, High-Contrast und `forced-colors`). Obsolete `.camp-feature-input`-Regeln wurden entfernt; unmarkierte Tracks in den Funktionsgruppen heben sich über `--panel` klar vom Gruppen-Hintergrund `--panel-soft` ab (Light, Dark und High-Contrast; `forced-colors` behält `Canvas`/`ButtonText`).
  - `id="id_feature_consent_helptext"` im `<noscript>`-Fallback für `feature_consent` ergänzt.
  - `de-DE`-Sprachhints und 24-Stunden-Zeitformat (`format="%H:%M"`, `step="60"`, Standard `12:00`) auf Datum- und Richtzeitfeldern sowie konsistente Aktionsleiste (*Abbrechen* + genau ein *Speichern*-Button) am Formularende. Feldnamen, Defaults, Validierung, Berechtigungen (`@admin_required`), der `#new-camp-impact`-Dialog sowie `/camps/<id>/edit/` und `/camps/<id>/features/` bleiben unverändert.
- **Gemeinsame Komponenten (`/camps/<id>/edit/`):**
  - `src/templates/billing/camp_edit.html`, `src/templates/includes/camp_settings_field.html` und `src/static/billing/camp-settings.css` auf die gemeinsamen Feld-, Raster- und lokalisierten Datums-/Zeit-Widgets angeglichen; bestehende Sofortschalter (`data-camp-switch-toggle`) bleiben unverändert.
- **PWA-Cache:**
  - `PWA_CACHE_VERSION` in `src/billing/pwa_views.py` bleibt bei `91` (erhöht von `90` wegen `src/static/billing/table_tools.js`; `camp-settings.css` ist nicht im Service Worker gelistet).
- **Stitch-Referenz & Blocker:**
  - Im CampTower-Stitch-Projekt `10047472687122415544` (315 Screens) schlugen schreibende Aufrufe (`generate_screen_from_text` ×2, `generate_variants` ×1) mit `Precondition check failed.` fehl. Als Design-Grundlage wurden `DESIGN.md` (`assets/canvas_node_node_7408607041820979299`) sowie folgende schreibgeschützt exportierte Referenzscreens unter `docs/design/stitch-review/camp-list-create/` verwendet: `node_18099243520767366769`, `node_11195698697503179692`, `node_11850300215730521480`, `node_16983083423461306093`, `node_2665274088549019266`, `node_6517782070082115548`, `node_11586854899142249284`, `node_4327539066545838110`.
- **Tests:**
  - `tests/test_camp_list_and_create_design.py`, `tests/e2e/camp_list_and_create.spec.js` und aktualisierte Cache-Namen in `tests/test_pwa.py`.
