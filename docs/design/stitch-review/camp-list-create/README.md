# Stitch- & App-Review: `/camps/`, `/camps/new/` und `/camps/<id>/edit/`

- **Branch / Basis-Revision:** `feat/camp-list-create-redesign` (Basis `697a8fd`)
- **Prüfdatum:** 24.12.2026
- **Stitch-Projekt:** `projects/10047472687122415544` (`DESIGN_V2`, 315 Screens)
- **Design System:** `assets/canvas_node_node_7408607041820979299` (*Camptower — Design System*, Nordic Aviation Minimalism)
- **Locale / Browser:** `de-DE` (Playwright Chromium `1.66.0`, synthetische SQLite-DB, keine echten Daten)

## Stitch-V2-Schreibblocker

Schreibende Stitch-MCP-Aufrufe schlugen dreimal identisch mit `Precondition check failed.` (HTTP 200, `isError: true`) fehl:

1. `generate_screen_from_text` (Versuch 1, mit `designSystem`) → `Precondition check failed.`
2. `generate_screen_from_text` (Versuch 2, ohne `designSystem`, `modelId: "GEMINI_3_8_FLASH"`) → `Precondition check failed.`
3. `generate_variants` (Versuch 3, `node_18099243520767366769`, `variantCount: 1`, `REFINE`, `LAYOUT`) → `Precondition check failed.`

Es wurden **keine** bestehenden Stitch-Screens verändert und **keine** Ersatz-/Platzhalter-Screens erfunden. Lesezugriffe (`tools/list`, `get_project`, `list_design_systems`, `list_screens`, `get_screen`, `download_file`) funktionierten fehlerfrei.

## Wiederverwendete Stitch-Referenzscreens (schreibgeschützt exportiert)

| Stitch Screen-ID (`node_id`) | Titel | Route | Zustand | Viewport | Theme | Lokale Dateien |
| --- | --- | --- | --- | --- | --- | --- |
| `node_18099243520767366769` | Admin — Alle Lager (Übersicht) | `/camps/` | Befüllt | `1280×900` | Light | `stitch-ref-camps-desktop-light.{html,png}` |
| `node_11195698697503179692` | Admin — Alle Lager (Dark Mode) | `/camps/` | Befüllt | `1280×900` | Dark | `stitch-ref-camps-desktop-dark.{html,png}` |
| `node_11850300215730521480` | P2 · Lagerliste (Mobil) | `/camps/` | Befüllt | `390×844` | Light | `stitch-ref-camps-mobile-light.{html,png}` |
| `node_16983083423461306093` | P2 · Lagerliste (Mobil Dark) | `/camps/` | Befüllt | `390×844` | Dark | `stitch-ref-camps-mobile-dark.{html,png}` |
| `node_2665274088549019266` | P2 · Lagerliste leer (Mobil) | `/camps/` | Leer | `390×844` | Light | `stitch-ref-camps-empty-mobile-light.{html,png}` |
| `node_6517782070082115548` | Admin — Lager anlegen & bearbeiten | `/camps/new/` | Formular | `1280×900` | Light | `stitch-ref-camp-create-desktop-light.{html,png}` |
| `node_11586854899142249284` | Admin — Lager anlegen & bearbeiten (Dark Mode) | `/camps/new/` | Formular | `1280×900` | Dark | `stitch-ref-camp-create-desktop-dark.{html,png}` |
| `node_4327539066545838110` | Admin — Lagerdaten & Einstellungen (Mobil) | `/camps/<id>/edit/` | Formular | `390×844` | Light | `stitch-ref-camp-settings-mobile-light.{html,png}` |

Details zu den Tokens und Abweichungen gegenüber älteren Mock-Extras stehen in `stitch-manifest.json`.

## Aufgenommene App-Screenshots (synthetische lokale Instanz, Basis `697a8fd`)

Synthetische Lager für den befüllten Zustand:
- `Sommerlager Bergheim` (Aktiv, `01.07.2026 – 12.07.2026`)
- `Osterlager Nordfeld` (Archiv, `06.04.2026 – 14.04.2026`)
- `Herbstlager Süd` (Archiv, `Ab 10.10.2026`)
- `Pfingstlager Wald` (Archiv, `Nicht angegeben`)

Screenshots unter `docs/design/stitch-review/camp-list-create/`:
- `app-camps-empty-desktop-light.png` / `app-camps-empty-desktop-dark.png` / `app-camps-empty-mobile-light.png`
- `app-camps-populated-desktop-light.png` / `app-camps-populated-desktop-dark.png` / `app-camps-populated-mobile-light.png`
- `app-camps-filtered-empty-desktop-light.png`
- `app-camp-create-desktop-light.png` / `app-camp-create-desktop-dark.png` / `app-camp-create-mobile-light.png`
- `app-camp-create-error-desktop-light.png` / `app-camp-create-error-desktop-dark.png`
- `app-camp-create-consent-dialog-desktop-light.png`
- `app-camp-edit-desktop-light.png` / `app-camp-edit-mobile-light.png`
- `app-users-desktop-light.png` / `app-users-mobile-light.png`

## Messwerte (DOM & Layout — nach Remediation)

| Prüfung | Messwert | Ergebnis |
| --- | --- | --- |
| `/camps/` leer (Desktop 1280×900) | Panel `968px`, Leerzustandskarte `968px` (Ratio `1.0`), `table box-shadow: none`, `.table-tools`: `0`, `Lager anlegen`-Links: `1` | OK |
| `/camps/` leer (Mobil 390×844) | Panel `358px`, Leerzustandskarte `358px` (Ratio `1.0`), `table box-shadow: none` | OK |
| `/camps/` befüllt (Desktop 1280×900) | Suchfeld `448×44px`, Sortier-Dropdown `183×44px`, `table box-shadow: none`, 4 Karten `display: grid`, Daten: `Ab 10.10.2026`, `06.04.2026 – 14.04.2026`, `Nicht angegeben`, `01.07.2026 – 12.07.2026` | OK |
| `/camps/` befüllt (Mobil 390×844) | Suchfeld `358×44px`, Sortier-Dropdown `358×44px`, 4 Karten `display: grid`, alle 4 Zeitraum-Zellen einzeilig (`rects: 1`, `tdWidth: 243px`) | OK |
| `/camps/` Filter leer (`"zzzz"`) | Sichtbar, Breite `968px`, Text `"Keine passenden Lager gefunden."` | OK |
| `/camps/new/` Switches (Desktop) | `#id_is_active` & `#id_show_kiosk_invoices`: `role="switch"`, Labelhöhe `44px`, Track `36×20px`, Rechtsabstand `0px`, Labeltext nur `"Aktiv"` bzw. `"Rechnungen im Kiosk anzeigen"` | OK |
| `/camps/new/` Feature-Checkboxen | 4 Gruppen (`5 + 5 + 2 + 1 = 13` Optionen), alle rechtsbündig (`maxRightDelta: 0`) auf Desktop Light/Dark & Mobil | OK |
| `/camps/new/` Richtzeit | `value="12:00"`, `lang="de-DE"`, `step="60"` | OK |
| `/camps/new/` Speichern-Button | `1` Submit-Button in `.camp-create` | OK |
| `/camps/new/` Mobil Aktionsleiste | `Abbrechen` & `Speichern` je `374×44px` | OK |
| `/camps/new/` Fehlerfall (`"kein Jahr"`) | `role="alert"`, Light: `bg rgb(255,218,214)` / `color rgb(186,26,26)` / `border rgb(186,26,26)`, Dark: `bg rgb(69,35,38)` / `color rgb(255,180,171)` | OK |
| `/camps/new/` Consent-Dialog | Space öffnet `#new-camp-impact[open]`, Escape schließt und gibt Fokus an `#id_feature_consent` zurück | OK |
| `/camps/new/` `aria-describedby` | `#id_show_kiosk_invoices_helptext`, `shift_ratio_per_night`, `iban`, `paypal_link` aufgelöst; verbleibend nur vorbestehendes `id_feature_consent` (`<noscript>`-Hilfetext) | OK (1 vorbestehender `<noscript>`-Hinweis) |
| `/camps/1/edit/` | `.camp-settings__side` vorhanden, `data-camp-switch-toggle`: `2`, Richtzeit `12:00` / `de-DE` / `step="60"` | OK |
| `/users/` Check (Desktop 1280×900) | `.admin-shell` `968px`, `table box-shadow: rgba(32, 37, 45, 0.08) 0px 12px 32px 0px`, `display: table` | Keine Regression |
| Overflow (alle Checks) | `scrollWidth <= innerWidth` in 1280×900 & 390×844, Light & Dark | OK |
| Browser-Fehler / Konsole / Netzwerk | `0` Konsolenfehler, `0` `pageerror`, `0` `requestfailed` | OK |

## Visueller Befund App vs. Stitch-Referenz (nach Remediation)

- `/camps/` (Leerzustand, Befüllt, Filter-Leerzustand, Light & Dark, Desktop & Mobil) stimmt sauber mit den CampTower-Stitch-Referenzen und `DESIGN.md` überein. Alle 4 mobilen Zeitraum-Zeilen stehen jetzt einzeilig (`rects: 1`).
- `/camps/new/` (Desktop Light/Dark, Mobil Light, Fehlerzustand Light/Dark): Alle 13 Feature-Checkboxen und beide Switches sitzen sauber rechtsbündig (`maxRightDelta: 0`), das Fehlerbanner erscheint korrekt in Rot (Light & Dark), der `#new-camp-impact`-Dialog gibt den Fokus nach Escape sauber an `#id_feature_consent` zurück.
- `/camps/1/edit/` und `/users/` zeigen keine visuellen oder Layout-Regressionen.

## Verbleibende Hinweise

1. **Test-Fix offen (`tests/e2e/camp_list_and_create.spec.js`):**
   - Zeile 59: `Camp.objects.all().delete()` löst auf geteilter Worker-DB `ProtectedError` aus (`CampConsentDefinitionVersion.camp` / `ConsentSubmission`).
   - Zeile 202: `.fill("kein Jahr")` schlägt auf `<input type="number">` fehl, bevor `type="text"` / `novalidate` gesetzt wurde.
2. **Geringfügiger vorbestehender A11y-Hinweis:** `#id_feature_consent` referenziert `id_feature_consent_helptext`, der Hilfetext steht in `camp_create.html` (wie zuvor in `form.html`) nur innerhalb `<noscript>`.

## Nachbesserung: Einheitliche Schalter für alle 13 Nutzerfunktionen

- **Review-Umfang:** Branch `feat/camp-list-create-redesign` (Diff gegen Commit `05c00f7`, unabhängiger Phase-4-Review durch `switch-reviewer`, strikt read-only auf `src/`, `tests/`, `changelog/`, `context/`).
- **Stitch-Status (transparent):** `conversation_send_message` ist im aktuellen Stitch-MCP-Toolkatalog nicht vorhanden; schreibende Stitch-Aufrufe (`generate_screen_from_text` ×2, `generate_variants` ×1) schlugen zuvor dreimal mit `Precondition check failed.` fehl. Es wurden keine Ersatz-Screens erfunden und keine bestehenden Stitch-Screens verändert.

### Diff- & Code-Befund (`git diff 05c00f7`)
- Alle **15 Schalter** auf `/camps/new/` (`is_active`, `show_kiosk_invoices` + 13 `feature_*`) nutzen exakt dieselbe Switch-Komponente (`.camp-toggle-row`, `.camp-toggle-label`, `input.camp-toggle-input[type="checkbox"][role="switch"]`).
- Keine Reste von `camp-feature-input` unter `src/` (nur noch in Negativ-Assertions in `tests/test_camp_list_and_create_design.py` sowie historisch im Changelog).
- Feldnamen, Standardwerte (`feature_consent` aus, übrige 12 `feature_*` an), `feature_present_*` Hidden-Inputs, `@admin_required`, `dialog#new-camp-impact` + CSP-Nonce-Script sowie `/camps/<id>/edit/` und `/camps/<id>/features/` (`2` bzw. `13` `data-camp-switch-toggle`) sind unverändert.
- `<noscript>`-Fallback für `feature_consent` enthält `id="id_feature_consent_helptext"` und `CAMP_CONSENT_HELP`.
- `PWA_CACHE_VERSION` bleibt bei `91` (`camp-settings.css` ist nicht im Service Worker gelistet).
- CSS-Spezifität `.admin-content .camp-create .camp-toggle-row > .camp-toggle-label` sichert die 44-px-Flex-Zeile gegen `admin-redesign.css`. Kontrast-Regel `.camp-create__feature-group .camp-toggle-row input.camp-toggle-input[type="checkbox"]:not(:checked) { background-color: var(--panel); }` ist sauber in `@media not (forced-colors: active)` gekapselt; `forced-colors: active` behält `Canvas`/`ButtonText`/`Highlight` und `3px solid Highlight`-Fokus.

### Messwerte (Playwright Chromium `1.66.0`, `locale: "de-DE"`, synthetische SQLite-DB)

| Prüfung / Viewport | Messwert | Ergebnis |
| --- | --- | --- |
| Desktop Light (`1280×900`) | 15 Schalter (`role="switch"`), alle `36×20 px`, Label `44 px` (`font-weight: 600`), 14 an / 1 aus (`id_feature_consent`), `maxRightDelta: 0` in allen 4 Gruppen, Overflow `false` (`1280/1280`) | OK |
| Desktop Dark (`1280×900`) | 15 Schalter (`role="switch"`), alle `36×20 px`, Label `44 px`, 14 an / 1 aus (`id_feature_consent`), `maxRightDelta: 0` in allen 4 Gruppen, Overflow `false` (`1280/1280`) | OK |
| Mobil Light (`390×844`) | 15 Schalter (`role="switch"`), alle `36×20 px`, Label `44 px`, `maxRightDelta: 0` in allen 4 Gruppen, Overflow `false` (`390/390`), alle Labels einzeilig | OK |
| Mobil Dark (`390×844`) | 15 Schalter (`role="switch"`), alle `36×20 px`, Label `44 px`, `maxRightDelta: 0` in allen 4 Gruppen, Overflow `false` (`390/390`), alle Labels einzeilig | OK |
| OFF-Track `#id_feature_consent` Light | Track `rgb(255, 255, 255)` vs. Gruppe `rgb(242, 243, 250)` (`1.11:1`), Rand `rgb(114, 119, 130)` vs. Gruppe (`4.06:1`), Thumb `rgb(65, 71, 81)` vs. Track (`9.35:1`) | OK |
| OFF-Track `#id_feature_consent` Dark | Track `rgb(25, 28, 33)` vs. Gruppe `rgb(29, 32, 37)` (`1.05:1`), Rand `rgb(139, 145, 156)` vs. Gruppe (`5.16:1`), Thumb `rgb(193, 198, 211)` vs. Track (`9.99:1`) | OK |
| ON-Track `#id_feature_meals` Light / Dark | Light: Track `rgb(0, 68, 128)` (`8.87:1`), Thumb `rgb(255, 255, 255)` (`9.82:1`); Dark: Track `rgb(165, 200, 255)` (`9.57:1`), Thumb `rgb(0, 49, 94)` (`7.69:1`) | OK |
| High-Contrast Light / Dark (`data-contrast="high"`) | Light OFF: Track `rgb(255, 255, 255)` vs. Gruppe `rgb(242, 242, 242)` (`1.12:1`), Rand/Thumb zu `#000000` (während 140-ms-Fade gemessen: `15.54:1` / `19.06:1`); Dark OFF: Track `rgb(8, 8, 8)` vs. Gruppe `rgb(26, 26, 26)` (`1.15:1`), Rand/Thumb `rgb(255, 255, 255)` (`17.40:1` / `20.03:1`) | OK |
| `forced-colors: active` | CSS-Ziele `Canvas`/`ButtonText` (OFF) bzw. `Highlight`/`HighlightText` (ON) greifen aktiv (gemessen während 140-ms-Transition: `mealsOn` Track `rgb(49, 8, 112)` / Thumb `rgb(255, 255, 255)`) | OK |
| Tastaturfokus `#id_feature_consent` (Light) | `:focus-visible: true`, `outline: 3px solid rgb(0, 68, 128)`, `outline-offset: 2px` | OK |
| Fehlerfall (`year="kein Jahr"`) | `.camp-settings__errors[role="alert"]` (`bg rgb(255, 218, 214)`, `color rgb(186, 26, 26)`), `#id_feature_meals` `false`, `#id_feature_consent` `false`, `id_feature_consent_helptext` im HTML vorhanden, Overflow `false` | OK |
| `/camps/<id>/edit/` & `/camps/<id>/features/` | Desktop/Mobil Overflow `false`, `.camp-settings__side` vorhanden, `2` bzw. `13` `data-camp-switch-toggle`, Richtzeit `12:00` (`lang="de-DE"`) | OK |
| Konsole / Netzwerk | `0` Konsolenfehler, `0` `pageerror`, `0` `requestfailed` | OK |

### Visueller Befund & Screenshots (alle per `view_file` geprüft)
- Einheitliches Switch-Erscheinungsbild über alle 15 Schalter auf Desktop und Mobil in Light und Dark; „Lagerregeln und Unterlagen“ ist als OFF-Schalter klar erkennbar, der Fokusring (`3px solid #004480`, `2px` Offset) ist deutlich sichtbar, bei `390×844` kein Umbruch- oder Überlaufproblem.
- Hinweis zur nativen Chromium-Anzeige im Linux-Container: Datums-/Zeit-Widgets zeigen im Headless-Browser trotz `locale: "de-DE"` und `lang="de-DE"` die System-Chromedarstellung `mm/dd/yyyy` bzw. `12:00 PM` (DOM-Wert der Richtzeit ist korrekt `"12:00"`).
- Aufgenommene und nach `review/` kopierte PNGs (12 Dateien):
  - `app-camp-create-desktop-light.png`
  - `app-camp-create-desktop-dark.png`
  - `app-camp-create-mobile-light.png`
  - `app-camp-create-mobile-dark.png`
  - `app-camp-create-features-desktop-light.png`
  - `app-camp-create-features-desktop-dark.png`
  - `app-camp-create-features-mobile-light.png`
  - `app-camp-create-features-mobile-dark.png`
  - `app-camp-create-features-focus-desktop-light.png`
  - `app-camp-create-error-desktop-light.png`
  - `app-camp-edit-desktop-light.png`
  - `app-camp-edit-mobile-light.png`

### Verifikation (Phase 4)
- `.venv/bin/python -m ruff check .`: `All checks passed!`
- `.venv/bin/python -m ruff format --check .`: `658 files already formatted`
- `npx playwright test --project=chromium tests/e2e/camp_list_and_create.spec.js tests/e2e/camp_setting_switches.spec.js tests/e2e/camp_feature_controls.spec.js tests/e2e/consent_checkbox_visual.spec.js tests/e2e/admin_redesign.spec.js`: **36 passed (4.9m)**
- Bereits durch `switch-impl` (`#26`) auf exakt demselben `src/`-Stand grün geprüft: `pytest` (8 Dateien) **135 passed**, `mypy src` **0 issues (226 files)**, `manage.py check` **0 issues**.
