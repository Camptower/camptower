# PR #690: KJFP-Export, Vorab-Prüfung und Belegpaket

## Zusammenfassung

- Ergänzt optionale KJFP-Stammdaten (`postal_code`, `gender`, `kjfp_role`) an `Participant` und `ParticipantFamilyMember` sowie die Kostenstelle `Expense.CostCenter.LEADER_COMPENSATION` (*Leiter/innen-Vergütung*) per reversibler Migration `0085_kjfp_fields`.
- Erweitert Admin- und Bearbeiterformulare, Kiosk-Profilformular (`postal_code` und `gender`; `kjfp_role` bleibt gesperrt) sowie den CSV-/XLSX-Import inklusive Vorlage um die optionalen Felder `Geburtsdatum`, `PLZ`, `Geschlecht` und `KJFP-Rolle` bei striktem `can_view_profile_pii`-Gate in `participant_detail.html`.
- Implementiert die KJFP-Auswertung (`src/billing/kjfp.py`) nach KJFP NRW Pos. 1.1.3 sowie den Excel- und ZIP-Exporter (`src/billing/kjfp_export.py`) mit 5-Blatt-Arbeitsmappe (`kjfp-daten-<jahr>.xlsx`, echte OpenXML-Formeln und Formula-Injection-Schutz) und Belegarchiv (`kjfp-paket-<jahr>.zip` mit `belege/B001_...` und `README.txt`).
- Fügt die streng mit `@admin_required` geschützten Ansichten (`src/billing/kjfp_views.py`), Routen (`/camps/<id>/export/kjfp/`, `workbook.xlsx`, `paket.zip`), die Übersichtsvorlage `camp_kjfp_export.html`, den Exportlink in `camp_detail.html` sowie die Dokumentation in `docs/README.md` und `docs/user_guide.html` hinzu.

- Sichert zusätzlich `ParticipantForm` in `participant_create`/`participant_edit`, den CSV-/XLSX-Import (`participant_import`) sowie die Familienmitglieder-`kjfp_role` in `participant_detail.html` für reine Bearbeiter gegen Zugriff auf bzw. Änderungen an Admin-PII und `kjfp_role`, bereinigt XML-Steuerzeichen vor Formula-Escaping, streamt ZIP-Belegpakete speicherschonend inklusive TOCTOU-Abgleich mit der Excel-Belegliste, schließt archivierte/stornierte/wartende Teilnehmende bei Spenden/Getränken aus und bewahrt bestehende KJFP-Stammdaten beim Re-Import älterer CSV/XLSX-Dateien.

## Stitch-Design-Referenz

- Projekt **Minimalist Fliegerlager Design System** (`10047472687122415544`, Asset `assets/canvas_node_node_7408607041820979299`), abgebildet auf die bestehenden Klassen in `app-v8.css` und `admin-redesign.css`.
- Verwendete Referenzen: `node_3003394547426649178` (*Admin — Positionsbericht & Auswertung*), `node_14146406745288046720` (*Admin — Abrechnungslauf-Detail*) und `node_11263507613059360273` (*Admin Mobil — Anwesenheit*).

## Geänderte Dateien

- `src/billing/models.py`, `src/billing/migrations/0085_kjfp_fields.py`, `src/billing/admin.py`, `src/billing/forms.py`, `src/billing/profile_forms.py`, `src/billing/importers.py`, `src/billing/exporters.py`, `src/billing/views.py`, `src/templates/billing/participant_detail.html`
- `src/billing/kjfp.py`, `src/billing/kjfp_export.py`
- `src/billing/kjfp_views.py`, `src/billing/urls.py`, `src/templates/billing/camp_kjfp_export.html`, `src/templates/billing/camp_detail.html`
- `docs/README.md`, `docs/user_guide.html`, `changelog/pr-690-kjfp-export.md`
- Tests in `tests/` (Welle 3 & Security-Hardening)
