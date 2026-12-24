# Test-Landkarte

Bestand auf `main` vor der Konsolidierung: **119 pytest-Module, 19 Playwright-Spezifikationen, 1 direkter Node-Test** unter `tests/`. Gezählt sind getrackte Dateien, nicht parametrisierte Szenarien. Ein Name erscheint pro Testebene genau einmal.

## Testebenen und Auswahl

| Wann | Mindestumfang | Grenze |
| --- | --- | --- |
| Während der Änderung | Gezielt betroffene Fachlogik, Rollen und Fehlerfälle. Bei sichtbaren Abläufen der entsprechende Browser-Test. | Kein Volltest pro Zwischencommit. |
| Pull Request | Qualitätschecks, Python-Tests und Browserprüfung nach CI-Konfiguration. Voller Chromium-Lauf als Browserbasis; Firefox und WebKit führen die als `@cross-browser` markierten Regressionen aus. | Nicht durch leichtere Tests ersetzen: separate PostgreSQL-Parallelität, Berechtigungsgrenzen, Release-/Sicherheitschecks. |
| Integration auf `main` | Vollständige Browsermatrix ohne Auswahlfilter und Python; separate PostgreSQL-, Migrations-, Performance- und Sicherheitsprüfungen gemäß CI. | Ein grüner Teillauf ist kein Nachweis für die volle Matrix. |

[CI-Konfiguration](../.github/workflows/ci.yml) und [Playwright-Konfiguration](../playwright.config.js) geben die tatsächliche Ausführung vor. Die Python-CI verteilt die regulären Tests auf zwei Worker pro Datei; die schemaverändernden Fälle in `test_migrations.py` laufen separat und seriell. Die Browserauswahl für PRs ändert die Ausführungsfrequenz über die Engines, nicht den fachlichen Testbestand. Tags schützen insbesondere Anmeldung/CSRF, private und zentrale Kioskpfade, PWA, Tastatur/Fokus, kleinformatige Layouts sowie PDF/Download und weitere browserabhängige Interaktionen.

## Messbasis

- [GitHub-Lauf 49814425703](https://github.com/Camptower/camptower/actions/runs/49814425703): historische Referenz mit 136 bestandenen Browserfällen je Engine.
- [GitHub-Lauf 49816216672](https://github.com/Camptower/camptower/actions/runs/49816216672): größere historische Stichprobe zu #746, rund 139 Browserfälle je Engine; Python rund 2.880 Fälle plus 19 übersprungene. Rund 15 Minuten Laufzeit in der Ausführungsstichprobe. Diese Werte sind keine Messung der konsolidierten Suite.
- Nach Integration per Sammlung geprüft: **2.891 Python-Fälle** (2.867 parallel, 24 seriell, ohne Überschneidung) und **134 Browserfälle je Engine**. Die engere PR-Auswahl umfasst **61** Fälle je Firefox und WebKit, unverändert in der vollständigen Matrix enthalten. Vor der Konsolidierung wurden lokal 141 vollständige Browserfälle je Engine gesammelt. Sammlung bedeutet keine Testausführung.
- PWA-Modul auf identischem Ausgangsstand lokal: **23 → 21** bestandene Fälle; beide Läufe rund **6,8 s**. Vier redundante HTTP-Anfragen entfallen; daraus wurde kein messbarer Laufzeitgewinn abgeleitet.

Ergebnisse vergleichen erst bei gleicher Engine, gleichem Runner und gleicher Auswahl. Jobdauer (inkl. Setup) und reine Testdauer getrennt angeben.

## Konsolidierte Fälle

| Entfernte Wiederholung | Verbleibender Nachweis |
| --- | --- |
| Drei wiederholte Manifest-GETs für die Installationsicons | `test_pwa_manifests_are_surface_specific` prüft für Admin, privaten und zentralen Kiosk jeweils exakte 192-/512-Pixel-Pfade, Typ, Umfang und Startpunkt des Manifests. |
| Zweiter anonymer zentraler Login-GET | `test_login_shell_pwa_contract` prüft Installationshinweis und den nicht gestarteten Timer an derselben Antwort. Der ungültige POST und beide angemeldeten Sitzungsarten bleiben separat. |
| Sieben unabhängige Erzeugungen derselben befüllten Teilnehmer-Arbeitsmappe | Eine Erzeugung und Prüfung in `test_attendance_workbook_round_trip_preserves_matrix_summary_and_security`; separate Assertions für Matrix, Zusammenfassung und sichere Zellinhalte, separate HTTP-Berechtigung, MIME-Typ, Jahresdateiname und leere/andere Datensätze bleiben erhalten. Lokal 17 → 11 Fälle, jeweils rund 5,2 s. |
| Zweite vollständige Einrichtung eines befüllten Essens-Dashboards | Ein befüllter Browserablauf prüft Kiosk-PIN, Frühstück und Abendessen, Speicherung nach Schließen des Kiosks sowie Name, Detailansicht, Überlauf, Fokus und Request-/Konsolenfehler. Übrige fachliche Randfälle bleiben getrennt. |
| Sieben Admin-Viewport-Tests mit eigenem Setup | Ein Chromium-Ablauf mit einer Lagereinrichtung, denselben sieben Viewports und 14 Überlaufprüfungen. Stichprobe dieses Tests: 18,6 → 10,0 s lokal; kein Rückschluss auf die gesamte CI. |

## Schutzregeln

- Rollen- und Objektgrenzen positiv und negativ testen. Ein Teilnehmer-Kiosk, eine Sorgeberechtigten-Einladung und die Verwaltung sind verschiedene Zugangswege.
- `kiosk_client` setzt vor jeder Anfrage absichtlich einen gültigen Lager-Cookie. Für fehlende/ungültige Cookies, Gäste und Widerrufstests den tatsächlich nötigen Client verwenden; nicht versehentlich den zu prüfenden Schutz vorab erfüllen.
- Private und zentrale Sitzungsdauer, Moduswechsel, Cookie-/CSRF-Schutz, Cache-Trennung und Offline-Ausgabe nicht als optische Duplikate behandeln.
- Django/SQLite ersetzt keine echte PostgreSQL-Parallelität oder Datenbank-Constraints. Vorwärts-/Rückmigration und Altbestandsregeln unabhängig prüfen.
- Browsernavigation, Fokus, PDF-Dialog/Download, Touch und Layoutabstände nicht allein aus Server-HTML ableiten.

## Testfälle auflisten

```bash
git ls-files 'tests/test_*.py' 'tests/e2e/*.spec.js' 'tests/*.test.js'
.venv/bin/python -m pytest --collect-only -q
npx playwright test --list --project=chromium
npx playwright test --list --project=firefox
npx playwright test --list --project=webkit
npx playwright test --list --project=firefox --grep @cross-browser
npx playwright test --list --project=webkit --grep @cross-browser
node --test tests/requestFailureFilter.test.js
```

## Pytest-Module

### Anmeldung, Rollen, Datenschutz und Anwendungssicherheit

- [`test_accessibility_navigation_focus.py`](test_accessibility_navigation_focus.py)
- [`test_account_recovery.py`](test_account_recovery.py)
- [`test_account_recovery_workers.py`](test_account_recovery_workers.py)
- [`test_admin_security.py`](test_admin_security.py)
- [`test_auth.py`](test_auth.py)
- [`test_authelia_sso.py`](test_authelia_sso.py)
- [`test_data_retention_gdpr.py`](test_data_retention_gdpr.py)
- [`test_participant_archiving.py`](test_participant_archiving.py)
- [`test_passkeys.py`](test_passkeys.py)
- [`test_permissions.py`](test_permissions.py)
- [`test_pin_unlock.py`](test_pin_unlock.py)
- [`test_pqc_crypto_hygiene.py`](test_pqc_crypto_hygiene.py)
- [`test_roles.py`](test_roles.py)
- [`test_security_headers.py`](test_security_headers.py)
- [`test_setup_flow.py`](test_setup_flow.py)
- [`test_user_management.py`](test_user_management.py)
- [`test_view_permissions.py`](test_view_permissions.py)

### Einwilligungen, Lagerrecht und Wartung

- [`test_camp_consent_definitions.py`](test_camp_consent_definitions.py)
- [`test_camp_feature_controls.py`](test_camp_feature_controls.py)
- [`test_consent_access_gates.py`](test_consent_access_gates.py)
- [`test_consent_answers.py`](test_consent_answers.py)
- [`test_consent_configuration.py`](test_consent_configuration.py)
- [`test_consent_configuration_security.py`](test_consent_configuration_security.py)
- [`test_consent_guardian_access.py`](test_consent_guardian_access.py)
- [`test_consent_guardian_delivery.py`](test_consent_guardian_delivery.py)
- [`test_consent_guardian_portal.py`](test_consent_guardian_portal.py)
- [`test_consent_guardian_submissions.py`](test_consent_guardian_submissions.py)
- [`test_consent_guardians.py`](test_consent_guardians.py)
- [`test_consent_overview.py`](test_consent_overview.py)
- [`test_consent_payloads.py`](test_consent_payloads.py)
- [`test_consent_preview.py`](test_consent_preview.py)
- [`test_consent_publication_notices.py`](test_consent_publication_notices.py)
- [`test_consent_reminders.py`](test_consent_reminders.py)
- [`test_consent_request_limits.py`](test_consent_request_limits.py)
- [`test_consent_requirements.py`](test_consent_requirements.py)
- [`test_consent_retention.py`](test_consent_retention.py)
- [`test_consent_review.py`](test_consent_review.py)
- [`test_consent_rules_pdf.py`](test_consent_rules_pdf.py)
- [`test_consent_uploads.py`](test_consent_uploads.py)
- [`test_kiosk_consent.py`](test_kiosk_consent.py)
- [`test_kiosk_maintenance.py`](test_kiosk_maintenance.py)
- [`test_legal_pages.py`](test_legal_pages.py)

### Kiosk, PWA und Gerätefunktionen

- [`test_error_pages.py`](test_error_pages.py)
- [`test_kiosk.py`](test_kiosk.py)
- [`test_kiosk_access.py`](test_kiosk_access.py)
- [`test_kiosk_camp_phases.py`](test_kiosk_camp_phases.py)
- [`test_kiosk_companion_session_hardening.py`](test_kiosk_companion_session_hardening.py)
- [`test_kiosk_partner_access.py`](test_kiosk_partner_access.py)
- [`test_kiosk_profile_attendance.py`](test_kiosk_profile_attendance.py)
- [`test_kiosk_profile_core.py`](test_kiosk_profile_core.py)
- [`test_kiosk_profile_subsidy.py`](test_kiosk_profile_subsidy.py)
- [`test_kiosk_shifts.py`](test_kiosk_shifts.py)
- [`test_mobile_touch_form_metadata.py`](test_mobile_touch_form_metadata.py)
- [`test_pwa.py`](test_pwa.py)

### Buchungen, Verpflegung, Teilnahme und Dienste

- [`test_admin_shift_assignments.py`](test_admin_shift_assignments.py)
- [`test_attendance_core.py`](test_attendance_core.py)
- [`test_attendance_export.py`](test_attendance_export.py)
- [`test_batch_booking_actions.py`](test_batch_booking_actions.py)
- [`test_booking_audit.py`](test_booking_audit.py)
- [`test_daily_attendance.py`](test_daily_attendance.py)
- [`test_meal_booking_overrides.py`](test_meal_booking_overrides.py)
- [`test_meal_overview.py`](test_meal_overview.py)
- [`test_meal_preorders.py`](test_meal_preorders.py)
- [`test_shift_templates.py`](test_shift_templates.py)
- [`test_shifts.py`](test_shifts.py)

### Finanzen, Abrechnung, Import, Export und Dateien

- [`test_admin_audit_db_integrity.py`](test_admin_audit_db_integrity.py)
- [`test_audit_findings_233.py`](test_audit_findings_233.py)
- [`test_cost_centers.py`](test_cost_centers.py)
- [`test_credit_payout.py`](test_credit_payout.py)
- [`test_daily_settlement_backups.py`](test_daily_settlement_backups.py)
- [`test_exporters.py`](test_exporters.py)
- [`test_family_billing.py`](test_family_billing.py)
- [`test_foerdersatz_update_sync.py`](test_foerdersatz_update_sync.py)
- [`test_forms.py`](test_forms.py)
- [`test_importers.py`](test_importers.py)
- [`test_kjfp_export.py`](test_kjfp_export.py)
- [`test_payment_audit.py`](test_payment_audit.py)
- [`test_position_report.py`](test_position_report.py)
- [`test_position_report_performance.py`](test_position_report_performance.py)
- [`test_price_rules.py`](test_price_rules.py)
- [`test_settlement_runs.py`](test_settlement_runs.py)
- [`test_settlements.py`](test_settlements.py)
- [`test_spreadsheet_security.py`](test_spreadsheet_security.py)
- [`test_upload_storage_hardening.py`](test_upload_storage_hardening.py)
- [`test_upload_validation.py`](test_upload_validation.py)

### Verwaltung und Darstellung

- [`test_admin_accessibility.py`](test_admin_accessibility.py)
- [`test_admin_mobile.py`](test_admin_mobile.py)
- [`test_admin_redesign.py`](test_admin_redesign.py)
- [`test_deployment_update_darkmode_contrast.py`](test_deployment_update_darkmode_contrast.py)
- [`test_global_settings_navigation.py`](test_global_settings_navigation.py)
- [`test_issue_417_ui.py`](test_issue_417_ui.py)
- [`test_ui_improvements.py`](test_ui_improvements.py)

### Mail, Benachrichtigung und Push

- [`test_email_delivery.py`](test_email_delivery.py)
- [`test_feature_push_suppression.py`](test_feature_push_suppression.py)
- [`test_notifications.py`](test_notifications.py)
- [`test_push_commands.py`](test_push_commands.py)
- [`test_push_recovery_lifecycle.py`](test_push_recovery_lifecycle.py)
- [`test_webpush_keys.py`](test_webpush_keys.py)

### Betrieb, Datenbank, Deployment, Release und CI

- [`test_actions_workflows.py`](test_actions_workflows.py)
- [`test_background_test_runner.py`](test_background_test_runner.py)
- [`test_changelog_manifest.py`](test_changelog_manifest.py)
- [`test_compose_configuration.py`](test_compose_configuration.py)
- [`test_dast_lifecycle.py`](test_dast_lifecycle.py)
- [`test_db_transport_backup_hardening.py`](test_db_transport_backup_hardening.py)
- [`test_deployment_agent.py`](test_deployment_agent.py)
- [`test_deployment_updates.py`](test_deployment_updates.py)
- [`test_dev_promotion_migration.py`](test_dev_promotion_migration.py)
- [`test_e2e_fixture_contract.py`](test_e2e_fixture_contract.py)
- [`test_extend_staging_demo.py`](test_extend_staging_demo.py) (PostgreSQL 16, Staging-Erweiterung mit Kiosk-Storno, Winterabrechnung und Vorabzugang)
- [`test_gunicorn_logging.py`](test_gunicorn_logging.py)
- [`test_gunicorn_parser_guard.py`](test_gunicorn_parser_guard.py)
- [`test_local_test_script.py`](test_local_test_script.py)
- [`test_migrations.py`](test_migrations.py)
- [`test_persistence_migration.py`](test_persistence_migration.py)
- [`test_release_build.py`](test_release_build.py)
- [`test_release_integrity.py`](test_release_integrity.py)
- [`test_security_concurrency.py`](test_security_concurrency.py)
- [`test_seed_local_test_db.py`](test_seed_local_test_db.py)
- [`test_seed_staging_demo.py`](test_seed_staging_demo.py) (SQLite sowie PostgreSQL 16 mit Staging-Testdatenbank)
- [`test_workflow_action_pins.py`](test_workflow_action_pins.py)
- [`test_zap_configuration.py`](test_zap_configuration.py)

## Playwright-Spezifikationen

### Verwaltung, Fokus und responsive Layouts

- [`e2e/accessibility_navigation_focus.spec.js`](e2e/accessibility_navigation_focus.spec.js)
- [`e2e/admin_accessibility.spec.js`](e2e/admin_accessibility.spec.js)
- [`e2e/admin_mobile.spec.js`](e2e/admin_mobile.spec.js)
- [`e2e/admin_redesign.spec.js`](e2e/admin_redesign.spec.js)
- [`e2e/admin_table_tools.spec.js`](e2e/admin_table_tools.spec.js)
- [`e2e/mobile_overlay_scroll.spec.js`](e2e/mobile_overlay_scroll.spec.js)
- [`e2e/mobile_touch_form_metadata.spec.js`](e2e/mobile_touch_form_metadata.spec.js)

### Einwilligungen, Rechtsseiten, Konto und Wartung

- [`e2e/account_recovery_csrf.spec.js`](e2e/account_recovery_csrf.spec.js)
- [`e2e/camp_feature_controls.spec.js`](e2e/camp_feature_controls.spec.js)
- [`e2e/consent_checkbox_visual.spec.js`](e2e/consent_checkbox_visual.spec.js)
- [`e2e/consent_locked_navigation.spec.js`](e2e/consent_locked_navigation.spec.js)
- [`e2e/kiosk_maintenance.spec.js`](e2e/kiosk_maintenance.spec.js)
- [`e2e/legal_pages.spec.js`](e2e/legal_pages.spec.js)

### Lagertätigkeiten, Finanzen und Profil

- [`e2e/admin_meal_overview.spec.js`](e2e/admin_meal_overview.spec.js)
- [`e2e/admin_shift_assignments.spec.js`](e2e/admin_shift_assignments.spec.js)
- [`e2e/fliegerlager.spec.js`](e2e/fliegerlager.spec.js)
- [`e2e/kiosk_profile_subsidy.spec.js`](e2e/kiosk_profile_subsidy.spec.js)
- [`e2e/kjfp_export.spec.js`](e2e/kjfp_export.spec.js)

### PWA

- [`e2e/pwa.spec.js`](e2e/pwa.spec.js)

## Node-Test

- [`requestFailureFilter.test.js`](requestFailureFilter.test.js): erwartete und unerwartete fehlgeschlagene Browser-Requests.

## Gemeinsame Testinfrastruktur

- [`conftest.py`](conftest.py), [`factories.py`](factories.py), [`kiosk_helpers.py`](kiosk_helpers.py): isolierte Testdaten und autorisierte Kiosk-Sitzungen. [`gunicorn_probe_app.py`](gunicorn_probe_app.py) stellt die Prüf-App für Gunicorn bereit; `__init__.py` markiert das Testpaket.
- [`e2e/fixtures.js`](e2e/fixtures.js) und [`e2e/kioskAccess.js`](e2e/kioskAccess.js): Playwright-Worker, getrennte Datenbanken und Lagerzugang. [`e2e/syntheticPdf.js`](e2e/syntheticPdf.js) und [`e2e/requestFailureFilter.js`](e2e/requestFailureFilter.js): synthetische PDF-Dateien und Browser-Netzfehlerfilter.
