# Test-Landkarte

[Paket 4 des UI-Audits](../docs/design/stitch-review/unterlagen-vertretung/README.md) betrifft Zuordnung, Einreichung und Prüfung. Die [Testbilanz](../docs/design/stitch-review/unterlagen-vertretung/pruefung.md) vergleicht die betroffenen Module und Browserfälle mit Main `27375f6`. Die 27 Szenarien schließen Gegenproben zu Rollen, Dokumenten, konkurrierenden Entscheidungen und dem Offline-Rückweg ein.

Für [Paket 3 des UI-Audits](../docs/design/stitch-review/konto-sitzung/README.md) umfasst die Auswahl gegenüber Main `c3e517e` neun zusätzliche pytest-Fälle und acht zusätzliche Browserfälle je Engine. Der PDF-Vorschautest läuft ebenfalls mit `@cross-browser`. Die [Prüfungen und Grenzen](../docs/design/stitch-review/konto-sitzung/pruefung.md) beziehen sich auf Konto und Sitzung.

Im Stand von [Paket 2 des UI-Audits](../docs/design/ui-audit.md#paket-2-validierung-und-fehlerwege) enthält `tests/` **177 pytest-Module, 41 Playwright-Spezifikationen und 1 direkten Node-Test**. Einschließlich der [Nachprüfung mit zwei Tabs](../docs/design/stitch-review/validierung/pruefung.md#k6--sitzungswechsel-in-zwei-tabs) sind es 4.086 Python-Fälle und 254 Fälle je Browser, davon jeweils 126 mit `@cross-browser`. Auf Main nach #843 waren es 4.010 und 240, davon 112 mit `@cross-browser`. Bei #669 waren es 3.886 Python-Fälle und 210 Fälle je Browser, davon jeweils 89 mit `@cross-browser`. Die früheren Ausführungsnachweise stehen im Bereinigungsbericht.

## Testebenen und Auswahl

| Wann | Mindestumfang | Grenze |
| --- | --- | --- |
| Während der Änderung | Gezielt betroffene Fachlogik, Rollen und Fehlerfälle. Bei sichtbaren Abläufen der entsprechende Browser-Test. | Kein Volltest pro Zwischencommit. |
| Pull Request | Qualitätschecks, Python-Tests und Browserprüfung nach CI-Konfiguration. Voller Chromium-Lauf als Browserbasis; Firefox und WebKit führen die als `@cross-browser` markierten Regressionen aus. | Nicht durch leichtere Tests ersetzen: separate PostgreSQL-Parallelität, Berechtigungsgrenzen, Release-/Sicherheitschecks. |
| Integration auf `main` | Vollständige Browsermatrix ohne Auswahlfilter und Python; separate PostgreSQL-, Migrations-, Performance- und Sicherheitsprüfungen gemäß CI. | Ein grüner Teillauf ist kein Nachweis für die volle Matrix. |

[CI-Konfiguration](../.github/workflows/ci.yml) und [Playwright-Konfiguration](../playwright.config.js) bestimmen die Auswahl. Die Tabelle gilt für Codeänderungen. Reine Dokumentationsänderungen durchlaufen die Pfadprüfung, die Testmatrix entfällt. Zwei xdist-Worker teilen reguläre Python-Tests dateiweise auf (`--dist=loadfile`). `test_migrations.py` läuft getrennt und seriell. Der PostgreSQL-16-Job prüft parallele Zugriffe, die Staging-Hilfen und ausgewählte Einwilligungsabläufe. Für Auszahlungen, Betreiberregeln, Belegquoten, Laufzeitlimits und DATEV-Profile prüft `test_actions_workflows.py` die explizite Auswahl der fünf zusätzlichen PostgreSQL-Fälle. Unter SQLite übersprungene Sperrtests benötigen diesen Nachweis oder einen gezielten Lauf mit PostgreSQL.

## Messbasis und bisherige Konsolidierung

Die [Bestandsaufnahme](../docs/architecture/launch-gap-analysis.md#qualitätsbaseline) und der [Bereinigungsbericht](../docs/architecture/repo-cleanup-report.md) trennen gesammelte von ausgeführten Fällen. Für Vergleiche Auswahl, Engine und Workerzahl konstant halten. Die Jobdauer enthält auch den Aufbau der Umgebung.

Vor der früheren Konsolidierung waren 119 Python-Module, 19 Spezifikationen und ein Node-Test erfasst. [Lauf 49814425703](https://github.com/Camptower/camptower/actions/runs/49814425703) und [Lauf 49816216672](https://github.com/Camptower/camptower/actions/runs/49816216672) meldeten damals 136 bzw. rund 139 bestandene Browserfälle je Engine. Die größere Stichprobe umfasste außerdem rund 2.880 Python-Fälle mit 19 übersprungenen Fällen und rund 15 Minuten Laufzeit.

Nach dieser Konsolidierung wurden 2.891 Python-Fälle (2.867 parallel und 24 seriell, ohne Überschneidung) sowie 134 Browserfälle je Engine gesammelt, zuvor lokal 141 je Engine. Die PR-Auswahl umfasste davon 61 je Firefox und WebKit. Der lokale PWA-Vergleich ergab 23 bzw. 21 bestandene Fälle in jeweils rund 6,8 Sekunden. Vier redundante HTTP-Anfragen entfielen.

### Frühere Zusammenlegungen

| Entfernte Wiederholung | Verbleibender Nachweis |
| --- | --- |
| Drei wiederholte Manifest-GETs für die Installationsicons | `test_pwa_manifests_are_surface_specific` prüft für Admin, privaten und zentralen Kiosk jeweils exakte 192-/512-Pixel-Pfade, Typ, Umfang und Startpunkt des Manifests. |
| Zweiter anonymer zentraler Login-GET | `test_login_shell_pwa_contract` prüft Installationshinweis und den nicht gestarteten Timer an derselben Antwort. Der ungültige POST und beide angemeldeten Sitzungsarten bleiben separat. |
| Sieben unabhängige Erzeugungen derselben befüllten Teilnehmer-Arbeitsmappe | Eine Erzeugung und Prüfung in `test_attendance_workbook_round_trip_preserves_matrix_summary_and_security`; separate Assertions für Matrix, Zusammenfassung und sichere Zellinhalte, separate HTTP-Berechtigung, MIME-Typ, Jahresdateiname und leere/andere Datensätze bleiben erhalten. Lokal 17 → 11 Fälle, jeweils rund 5,2 s. |
| Zweite vollständige Einrichtung eines befüllten Essens-Dashboards | Ein befüllter Browserablauf prüft Kiosk-PIN, Frühstück und Abendessen, Speicherung nach Schließen des Kiosks sowie Name, Detailansicht, Überlauf, Fokus und Request-/Konsolenfehler. Übrige fachliche Randfälle bleiben getrennt. |
| Sieben Admin-Viewport-Tests mit eigenem Setup | Ein Chromium-Ablauf mit einer Lagereinrichtung, denselben sieben Viewports und 14 Überlaufprüfungen. Stichprobe dieses Tests: 18,6 → 10,0 s lokal; kein Rückschluss auf die gesamte CI. |

## Gemeinsame Vorbereitung seit #669

Die folgenden fünf lokalen Setup-Duplikate nutzen nun je einen gemeinsamen Testhelfer. Die Tests bleiben separat und ihre Assertions bleiben erhalten.

| Vorbereitung | Weiterhin eigenständige Tests und Assertions |
| --- | --- |
| `_hide_first_payout_lookup` in `test_credit_payout.py` | `test_post_lock_replay_rejects_changed_payout_metadata` prüft die Ablehnung geänderter Wiederholungsmetadaten. `test_post_lock_identical_payout_replay_returns_existing_row` prüft die Rückgabe des vorhandenen Datensatzes bei identischer Wiederholung. |
| `_archive_invitee_before_pair_lock` in `test_kiosk_partner_access.py` | `test_pending_partner_invitation_cannot_be_accepted_after_invitee_is_archived_before_pair_lock` prüft die Annahme-Sperre. `test_partner_invitation_cannot_be_created_after_invitee_is_archived_before_pair_lock` prüft die Erstellungssperre. |
| `_close_booking_before_camp_lock` in `test_meal_booking_overrides.py` | `test_booking_rechecks_manual_close_after_acquiring_camp_lock` prüft die Buchung nach manueller Schließung. `test_retraction_rechecks_manual_close_after_acquiring_camp_lock` prüft die Rücknahme samt unverändertem Buchungs- und Gebührenzustand. |
| `_pause_after_first_state_read` in `test_security_concurrency.py` | `test_manual_close_committed_after_initial_read_blocks_concurrent_meal_booking` und `test_order_sent_after_initial_read_blocks_concurrent_meal_booking` behalten ihre getrennten Buchungsassertions. |
| `_pause_state_read` in `test_security_concurrency.py` | `test_manual_close_committed_after_initial_read_blocks_concurrent_meal_retraction` und `test_order_sent_after_initial_read_blocks_concurrent_meal_retraction` behalten ihre getrennten Rücknahmeassertions. |

Bei Buchungen wartet nur die erste Abfrage, bei Rücknahmen jede Abfrage. Die vier PostgreSQL-Tests behalten ihre eigenen Verbindungen, Synchronisationspunkte und Zeitlimits.

- Kostenstellen und Tarifverwaltung nutzen `logged_in_admin` aus `conftest.py`. Jeder Test erhält einen eigenen Client und ein eigenes Konto in der Gruppe `Admin`. Der Vertragstest in `test_cost_center_management.py` prüft Sitzung, unbenutzbares Passwort und fehlende Staff- und Superuser-Rechte. Tests für die Passwortanmeldung behalten ihre eigene Einrichtung.
- `submitFirstAdminForm` in `e2e/fixtures.js` übermittelt das gemeinsame Formular. `openDjangoAdmin` dient der Django-Administration. Die App-Anmeldung, die unterschiedlichen Nutzernamen, Kiosk-PINs und der Zugang ohne JavaScript bleiben getrennt geprüft. `admin_mobile.spec.js` wartet bei aktivem JavaScript auf die Zielseite und Schriftarten. Ohne JavaScript prüft der Test nach dem Laden URL und Navigation. Nach der Anlage genügt für den Scrollbereich die geprüfte Weiterleitung zur Teilnehmerliste. Der Neuladevorgang nach einem Wechsel des Bildschirmformats bleibt erhalten.
- `test_settlements.py` vergleicht vollständige Einzel- und Sammelergebnisse sowie Sollwerte bei Storno, Wiederherstellung und Tarifwechsel. Die leere Eingabe braucht keinen Datenbankzugriff. `test_daily_attendance.py` parametrisiert Altersgrenzen und Feldvalidierung über beide Profilmodelle.
- `test_migrations.py::test_legacy_charge_cancellation_columns_are_migrated_and_removed` prüft den Zeitpunkt jetzt exakt sowie zusätzlich den Betrag. Benutzer, Audit-Aktion, entfernte Spalten und eine anschließende Neubuchung bleiben geprüft. Bei den [Altspalten aus #48](../docs/architecture/repo-cleanup-report.md#sonderfall-alte-stornospalten-auf-postgresql) gilt auf PostgreSQL die dokumentierte sofortige Fremdschlüsselprüfung. Aktuelles und unvollständiges Schema bleiben eigenständige Fälle.
- Die beiden Fälle `test_account_recovery_migration_reverse_removes_*` aus demselben Modul prüfen beim [Rückweg von 0075 und 0074](../docs/architecture/repo-cleanup-report.md#rückwärtsmigrationen-der-kontowiederherstellung) die Entfernung nicht darstellbarer Begleitgeräte bzw. Wiederherstellungsmails und den Erhalt der übrigen Zuordnungen und Zustellungen. Nur diese beiden Rückwege und der Altstornofall teilen die PostgreSQL-Vorbereitung.
- `test_coverage_configuration.py` stellt sicher, dass alleinstehende Platzhalter (`pass`, `...`) ausgeschlossen bleiben. `password`, mit `user_passes_test` dekorierte Funktionen und Funktionskörper mit `tuple[str, ...]` als Rückgabetyp bleiben messbar. `test_pqc_crypto_hygiene.py` prüft Reihenfolge und Wechsel der Ersatzschlüssel unabhängig von der Lesbarkeit historischer Daten.

### Testvorbereitung und Ausführung

| Bereich | Optimierung und weiterhin geprüfter Vertrag |
| --- | --- |
| Rollen und Audit | `ActorFactory` und `SuperUserActorFactory` erzeugen je ein eigenes aktives Konto mit unbenutzbarem Kennwort für Protokolle oder `force_login`. `test_factories.py` prüft einen INSERT, Staff- und Superuser-Flags, verschiedene Sitzungs-Hashes, die tatsächliche Identität und korrekte sowie falsche Anmeldedaten bei Konten mit Kennwort. Explizite Kennwörter durchlaufen Djangos konfigurierten Hasher. |
| Einsatz der Rollen-Fixtures | Verwaltung, Dienste, Dashboard, Buchungs- und Zahlungsaudit, Einwilligungsprüfung, Auszahlungen, Kostenstellen, Verpflegung, Familien, Abrechnung und Exporte. Die Zuordnung im [Bereinigungsbericht](../docs/architecture/repo-cleanup-report.md) nennt die 17 Module. Alle Rollenwechsel und Aufrufe von `force_login` bleiben erhalten. |
| Vorbereiteter Lagerzugang | `test_factories.py` prüft einen INSERT, korrekte und falsche PIN, Widerruf, Erhalt einer geänderten PIN sowie unterschiedliche Hashes und Generationen bei zwei Lagern. Nur der erste neue Zugang des vorab autorisierten Clients verwendet den je Prozess erzeugten Hash. `test_kiosk_access.py` prüft Anmeldung, Ablauf, Missbrauch und Sperrung weiterhin mit echten neuen Zugangsdaten. |
| Migrationsgrenzen | Die Fälle für Preisförderung, Kiosk-Audit, Jugendgruppe und Dienstzuordnung in `test_migrations.py` stellen das aktuelle Schema vor dem Aufräumen wieder her. Der folgende Test für Storno-Altspalten im aktuellen Schema prüft seine Voraussetzung über den Migrationsplan. |
| Browseranmeldung und Darstellung | `fliegerlager.spec.js` nutzt nach der Weiterleitung die geladene Anmeldeseite. Jeder Test durchläuft die echte Ersteinrichtung oder Anmeldung. Die Systemfarbvorgabe gilt jetzt auch für Firefox. Kiosk-Layout und `kjfp_export.spec.js` prüfen nach dem tatsächlichen Laden der Seiten und Schriftarten weiter die Geometrie, Interaktionen und Fehlerlisten. |
| SQLite im Browser | `test_e2e_fixture_contract.py` prüft getrennte Kopien für Worker und Ersteinrichtung, getrennte Medien- und Backup-Verzeichnisse, unveränderte Vorlage, unbekannte bzw. bestehende Ziele, Symlinks, defekte und fehlende Quellen. Die E2E-Fälle verwenden weiter getrennte Browserkontexte und echte HTTP-Anfragen. |
| Lokaler Ablauf | `test_local_test_script.py` prüft die getrennten Prozesse, die CPU-abhängige parallele Browserausführung, die serielle Reihenfolge bei eigener Konfiguration sowie Einzel-, Doppel- und Dreifachfehler. Jeder der sechs Schritte zählt im Ergebnis. |

## Schutzregeln

- Rollen- und Objektgrenzen positiv und negativ testen. Ein Teilnehmer-Kiosk, eine Sorgeberechtigten-Einladung und die Verwaltung sind verschiedene Zugangswege.
- `kiosk_client` setzt vor jeder Anfrage absichtlich einen gültigen Lager-Cookie. Für fehlende/ungültige Cookies, Gäste und Widerrufstests den tatsächlich nötigen Client verwenden; nicht versehentlich den zu prüfenden Schutz vorab erfüllen.
- Private und zentrale Sitzungsdauer, Moduswechsel, Cookie-/CSRF-Schutz, Cache-Trennung und Offline-Ausgabe nicht als optische Duplikate behandeln.
- Django/SQLite ersetzt keine echte PostgreSQL-Parallelität oder Datenbank-Constraints. Vorwärts-/Rückmigration und Altbestandsregeln unabhängig prüfen.
- Browsernavigation, Fokus, PDF-Dialog/Download, Touch und Layoutabstände nicht allein aus Server-HTML ableiten.

## Testfälle auflisten

```bash
git ls-files 'tests/test_*.py' 'tests/e2e/*.spec.js' 'tests/*.test.js'
git status --short --untracked-files=all -- tests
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
- [`test_canonical_origin.py`](test_canonical_origin.py)
- [`test_data_retention_gdpr.py`](test_data_retention_gdpr.py)
- [`test_local_demo_logins.py`](test_local_demo_logins.py)
- [`test_login_email_change.py`](test_login_email_change.py)
- [`test_login_mail_ux.py`](test_login_mail_ux.py)
- [`test_own_profile.py`](test_own_profile.py)
- [`test_participant_archiving.py`](test_participant_archiving.py)
- [`test_passkeys.py`](test_passkeys.py)
- [`test_permissions.py`](test_permissions.py)
- [`test_pin_unlock.py`](test_pin_unlock.py)
- [`test_pqc_crypto_hygiene.py`](test_pqc_crypto_hygiene.py)
- [`test_roles.py`](test_roles.py)
- [`test_security_headers.py`](test_security_headers.py)
- [`test_security_release_governance.py`](test_security_release_governance.py)
- [`test_setup_flow.py`](test_setup_flow.py)
- [`test_user_management.py`](test_user_management.py)
- [`test_view_permissions.py`](test_view_permissions.py)

### Einwilligungen, Lagerrecht und Wartung

- [`test_camp_consent_definitions.py`](test_camp_consent_definitions.py)
- [`test_camp_feature_controls.py`](test_camp_feature_controls.py)
- [`test_camp_setting_switches.py`](test_camp_setting_switches.py)
- [`test_camp_settings_design.py`](test_camp_settings_design.py)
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
- [`test_consent_workspace.py`](test_consent_workspace.py)
- [`test_design_kiosk_repair.py`](test_design_kiosk_repair.py)
- [`test_kiosk_consent.py`](test_kiosk_consent.py)
- [`test_kiosk_maintenance.py`](test_kiosk_maintenance.py)
- [`test_legal_pages.py`](test_legal_pages.py)

### Kiosk, PWA und Gerätefunktionen

- [`test_error_pages.py`](test_error_pages.py)
- [`test_kiosk.py`](test_kiosk.py)
- [`test_kiosk_access.py`](test_kiosk_access.py)
- [`test_kiosk_breakfast_retraction.py`](test_kiosk_breakfast_retraction.py)
- [`test_kiosk_camp_phases.py`](test_kiosk_camp_phases.py)
- [`test_kiosk_companion_session_hardening.py`](test_kiosk_companion_session_hardening.py)
- [`test_kiosk_partner_access.py`](test_kiosk_partner_access.py) ordnet die Stornorückfrage dem Zahlungskonto und Familienziel zu und prüft Altdaten, Vollmachtsentzug und manipulierte Zusatzfelder.
- [`test_kiosk_pin_limits.py`](test_kiosk_pin_limits.py)
- [`test_kiosk_profile_attendance.py`](test_kiosk_profile_attendance.py)
- [`test_kiosk_profile_core.py`](test_kiosk_profile_core.py)
- [`test_kiosk_profile_subsidy.py`](test_kiosk_profile_subsidy.py)
- [`test_kiosk_shifts.py`](test_kiosk_shifts.py)
- [`test_mobile_touch_form_metadata.py`](test_mobile_touch_form_metadata.py)
- [`test_offline_shifts.py`](test_offline_shifts.py) prüft Geräte- und Sitzungsbindung, Rechte, Fristen, Journal, Konflikte und parallele Vergabe mit PostgreSQL.
- [`test_offline_bookings.py`](test_offline_bookings.py) prüft persönliche Angebote, zwischenzeitliche Preisänderungen, Richtzeit, Essenssperren, Widerruf, Wiederanmeldung, Belege und konkurrierende Vorgänge einschließlich regulärer Kostenpositionen auf SQLite und PostgreSQL.
- [`test_pwa.py`](test_pwa.py)

### Buchungen, Verpflegung, Teilnahme und Dienste

- [`test_admin_shift_assignments.py`](test_admin_shift_assignments.py)
- [`test_attendance_core.py`](test_attendance_core.py)
- [`test_attendance_export.py`](test_attendance_export.py)
- [`test_batch_booking_actions.py`](test_batch_booking_actions.py)
- [`test_booking_audit.py`](test_booking_audit.py)
- [`test_camp_dashboard.py`](test_camp_dashboard.py)
- [`test_camp_desktop_workflows.py`](test_camp_desktop_workflows.py)
- [`test_camp_list_and_create_design.py`](test_camp_list_and_create_design.py)
- [`test_camp_review_counts.py`](test_camp_review_counts.py)
- [`test_daily_attendance.py`](test_daily_attendance.py)
- [`test_meal_booking_overrides.py`](test_meal_booking_overrides.py)
- [`test_meal_overview.py`](test_meal_overview.py)
- [`test_meal_preorders.py`](test_meal_preorders.py)
- [`test_participant_attendance_display.py`](test_participant_attendance_display.py)
- [`test_participant_returns.py`](test_participant_returns.py)
- [`test_participant_sections.py`](test_participant_sections.py)
- [`test_shift_templates.py`](test_shift_templates.py)
- [`test_shifts.py`](test_shifts.py)

### Finanzen, Abrechnung, Import, Export und Dateien

- [`test_admin_audit_db_integrity.py`](test_admin_audit_db_integrity.py)
- [`test_audit_findings_233.py`](test_audit_findings_233.py)
- [`test_cost_center_management.py`](test_cost_center_management.py)
- [`test_cost_centers.py`](test_cost_centers.py)
- [`test_credit_payout.py`](test_credit_payout.py)
- [`test_custom_cost_centers.py`](test_custom_cost_centers.py)
- [`test_custom_tariffs.py`](test_custom_tariffs.py)
- [`test_daily_settlement_backups.py`](test_daily_settlement_backups.py)
- [`test_datev_export.py`](test_datev_export.py)
- [`test_datev_profile_model.py`](test_datev_profile_model.py)
- [`test_datev_profiles.py`](test_datev_profiles.py)
- [`test_datev_validation.py`](test_datev_validation.py)
- [`test_exporters.py`](test_exporters.py) prüft auch Dezimalkomma, Vorzeichen und Platz für große Beträge im Einzel- und Lauf-PDF.
- [`test_family_billing.py`](test_family_billing.py) prüft auch die gemeinsame Rückfrage bei mehreren Änderungen, den Rückweg und den Kontoschutz.
- [`test_finance_export.py`](test_finance_export.py)
- [`test_finance_export_views.py`](test_finance_export_views.py)
- [`test_foerdersatz_update_sync.py`](test_foerdersatz_update_sync.py)
- [`test_forms.py`](test_forms.py)
- [`test_importers.py`](test_importers.py)
- [`test_kjfp_export.py`](test_kjfp_export.py)
- [`test_participant_entries.py`](test_participant_entries.py)
- [`test_payment_audit.py`](test_payment_audit.py)
- [`test_position_report.py`](test_position_report.py)
- [`test_position_report_performance.py`](test_position_report_performance.py)
- [`test_price_rules.py`](test_price_rules.py)
- [`test_price_rules_navigation.py`](test_price_rules_navigation.py)
- [`test_receipt_quota.py`](test_receipt_quota.py)
- [`test_settlement_runs.py`](test_settlement_runs.py)
- [`test_settlements.py`](test_settlements.py)
- [`test_spreadsheet_security.py`](test_spreadsheet_security.py)
- [`test_tariff_management.py`](test_tariff_management.py)
- [`test_upload_storage_hardening.py`](test_upload_storage_hardening.py)
- [`test_upload_validation.py`](test_upload_validation.py)

### Verwaltung und Darstellung

- [`test_admin_accessibility.py`](test_admin_accessibility.py)
- [`test_admin_cost_center_ui.py`](test_admin_cost_center_ui.py)
- [`test_admin_mobile.py`](test_admin_mobile.py)
- [`test_admin_redesign.py`](test_admin_redesign.py)
- [`test_camp_detail_finance_table_contract.py`](test_camp_detail_finance_table_contract.py)
- [`test_camp_expenses_navigation.py`](test_camp_expenses_navigation.py)
- [`test_contextual_forms.py`](test_contextual_forms.py)
- [`test_contextual_profile.py`](test_contextual_profile.py)
- [`test_dashboard_ui.py`](test_dashboard_ui.py)
- [`test_deployment_update_darkmode_contrast.py`](test_deployment_update_darkmode_contrast.py)
- [`test_design_admin_repair.py`](test_design_admin_repair.py)
- [`test_directory_sidebar.py`](test_directory_sidebar.py)
- [`test_display_dates.py`](test_display_dates.py)
- [`test_global_settings_navigation.py`](test_global_settings_navigation.py)
- [`test_issue_417_ui.py`](test_issue_417_ui.py)
- [`test_motion_audit.py`](test_motion_audit.py)
- [`test_ui_improvements.py`](test_ui_improvements.py)

### Mail, Benachrichtigung und Push

- [`test_cloudflare_email.py`](test_cloudflare_email.py)
- [`test_email_delivery.py`](test_email_delivery.py)
- [`test_email_provider_configuration.py`](test_email_provider_configuration.py)
- [`test_email_provider_migrations.py`](test_email_provider_migrations.py)
- [`test_feature_push_suppression.py`](test_feature_push_suppression.py)
- [`test_mail_provider_integration.py`](test_mail_provider_integration.py)
- [`test_notifications.py`](test_notifications.py)
- [`test_operator_push_worker.py`](test_operator_push_worker.py)
- [`test_push_commands.py`](test_push_commands.py)
- [`test_push_recovery_lifecycle.py`](test_push_recovery_lifecycle.py)
- [`test_webpush_keys.py`](test_webpush_keys.py)

### Betrieb, Datenbank, Deployment, Release und CI

- [`test_actions_workflows.py`](test_actions_workflows.py)
- [`test_background_test_runner.py`](test_background_test_runner.py)
- [`test_changelog_manifest.py`](test_changelog_manifest.py)
- [`test_compose_configuration.py`](test_compose_configuration.py)
- [`test_coverage_configuration.py`](test_coverage_configuration.py)
- [`test_dast_lifecycle.py`](test_dast_lifecycle.py)
- [`test_daybreak_pr_title.py`](test_daybreak_pr_title.py) (Daybreak-Metadaten, Titelkorrektur und Pflichtprüfung)
- [`test_db_transport_backup_hardening.py`](test_db_transport_backup_hardening.py)
- [`test_deployment_agent.py`](test_deployment_agent.py)
- [`test_deployment_updates.py`](test_deployment_updates.py)
- [`test_dev_promotion_migration.py`](test_dev_promotion_migration.py)
- [`test_e2e_fixture_contract.py`](test_e2e_fixture_contract.py)
- [`test_factories.py`](test_factories.py) (Rollen, Kennwörter, getrennte Sitzungen und Anzahl der Datenbankabfragen)
- [`test_extend_staging_demo.py`](test_extend_staging_demo.py) (PostgreSQL 16, Staging-Erweiterung mit Kiosk-Storno, Winterabrechnung und Vorabzugang)
- [`test_gunicorn_logging.py`](test_gunicorn_logging.py)
- [`test_gunicorn_parser_guard.py`](test_gunicorn_parser_guard.py)
- [`test_limit_settings.py`](test_limit_settings.py)
- [`test_local_demo_tariffs.py`](test_local_demo_tariffs.py)
- [`test_local_test_script.py`](test_local_test_script.py)
- [`test_migrations.py`](test_migrations.py)
- [`test_operator_policy.py`](test_operator_policy.py)
- [`test_persistence_migration.py`](test_persistence_migration.py)
- [`test_release_build.py`](test_release_build.py)
- [`test_release_integrity.py`](test_release_integrity.py)
- [`test_runtime_limits.py`](test_runtime_limits.py)
- [`test_sbom.py`](test_sbom.py)
- [`test_security_concurrency.py`](test_security_concurrency.py)
- [`test_seed_finance_demo.py`](test_seed_finance_demo.py)
- [`test_seed_local_test_db.py`](test_seed_local_test_db.py)
- [`test_seed_staging_demo.py`](test_seed_staging_demo.py) (SQLite sowie PostgreSQL 16 mit Staging-Testdatenbank)
- [`test_tariff_seed_launcher.py`](test_tariff_seed_launcher.py)
- [`test_updater_persistence.py`](test_updater_persistence.py)
- [`test_updater_policy.py`](test_updater_policy.py)
- [`test_updater_settings.py`](test_updater_settings.py)
- [`test_workflow_action_pins.py`](test_workflow_action_pins.py)
- [`test_zap_configuration.py`](test_zap_configuration.py)

## Playwright-Spezifikationen

### Verwaltung, Fokus und responsive Layouts

- [`e2e/accessibility_navigation_focus.spec.js`](e2e/accessibility_navigation_focus.spec.js)
- [`e2e/admin_accessibility.spec.js`](e2e/admin_accessibility.spec.js)
- [`e2e/admin_mobile.spec.js`](e2e/admin_mobile.spec.js)
- [`e2e/admin_redesign.spec.js`](e2e/admin_redesign.spec.js)
- [`e2e/admin_table_tools.spec.js`](e2e/admin_table_tools.spec.js)
- [`e2e/contrast_mode.spec.js`](e2e/contrast_mode.spec.js)
- [`e2e/mobile_overlay_scroll.spec.js`](e2e/mobile_overlay_scroll.spec.js)
- [`e2e/mobile_touch_form_metadata.spec.js`](e2e/mobile_touch_form_metadata.spec.js)
- [`e2e/navigation_controls.spec.js`](e2e/navigation_controls.spec.js) prüft beide Menüränder, Rückkehr mit Escape, den Wechsel von Touch zur Tastatur, Kontrast beim Drücken, Schalterzustände im ersten Bild, Navigation am Tablet, mobile Außenkanten und die deutsche Rechteauswahl. [Bildpaare und Messungen](../docs/design/stitch-review/navigation-bedienelemente/README.md) ergänzen die Browserfälle.
- [`e2e/validation_paths.spec.js`](e2e/validation_paths.spec.js) prüft ungültige Dienstvorlagen, Ablehnung, Freigabe und Buchung, die gültige Teilmenge eines Imports, veraltete Formulare sowie Rückwege im privaten und zentralen Kiosk. Die Tests vergleichen Feldfokus, gesendete Anfragen und Datenbankzustand.

### Einwilligungen, Rechtsseiten, Konto und Wartung

- [`e2e/account_recovery_csrf.spec.js`](e2e/account_recovery_csrf.spec.js)
- [`e2e/camp_feature_controls.spec.js`](e2e/camp_feature_controls.spec.js)
- [`e2e/consent_checkbox_visual.spec.js`](e2e/consent_checkbox_visual.spec.js)
- [`e2e/consent_feedback.spec.js`](e2e/consent_feedback.spec.js) deckt die Korrektur der zweiten Karte für Hauptperson und Angehörige in beiden Kiosken sowie die Papieraufnahme ohne Skript ab.
- [`e2e/consent_live_fields.spec.js`](e2e/consent_live_fields.spec.js)
- [`e2e/consent_locked_navigation.spec.js`](e2e/consent_locked_navigation.spec.js)
- [`e2e/consent_review_resume.spec.js`](e2e/consent_review_resume.spec.js)
- [`e2e/consent_signature.spec.js`](e2e/consent_signature.spec.js) prüft Zeichnen, Löschen, bewusste Zustimmung, die Alternative ohne Zeichnung und die gespeicherte Vorschau.
- [`e2e/email_provider.spec.js`](e2e/email_provider.spec.js)
- [`e2e/guardian_code.spec.js`](e2e/guardian_code.spec.js)
- [`e2e/guardian_contacts.spec.js`](e2e/guardian_contacts.spec.js) prüft die Namenswahl mit Tastatur und Touch, die Liste ohne Skript, Prüfgrundlage, getrennte Widerrufe sowie veraltete Entscheidungen.
- [`e2e/guardian_correction.spec.js`](e2e/guardian_correction.spec.js)
- [`e2e/kiosk_login_layout.spec.js`](e2e/kiosk_login_layout.spec.js) prüft den privaten und zentralen Zugang, die erste Berührung während des Ladens, die erneute Nutzung mit Service Worker, den Beschriftungskontrast, den sichtbaren Tarif beim Drehen und den PIN-Fehler bis zur korrigierten Anfrage mit ausstehender Freigabe.
- [`e2e/kiosk_maintenance.spec.js`](e2e/kiosk_maintenance.spec.js)
- [`e2e/kiosk_mobile_balance_session.spec.js`](e2e/kiosk_mobile_balance_session.spec.js) prüft den Kontowechsel, die Zurück-Navigation und die Abmeldung nach Inaktivität. Zwei Tabs teilen eine Uhr, damit auch ein zweiter Abmeldeversuch nach einer abgewiesenen Anfrage auffällt. Hinzu kommen Warnstufen im offenen Dialog, die Erreichbarkeit im Querformat, Essensstatus, Storno mit Kontrolle beider Konten sowie die Zuordnung bei langen Namen und Beträgen. Bei „Mehr“ und beim Abendessen prüft der Test zusätzlich den Rückweg zum sichtbaren Auslöser, auch nach dem Seitenwechsel aus „Dienste“, die Schrittüberschrift, den Tagesstatus und den erreichbaren Schließweg. Im Spendendialog werden Breite und Größe aller drei Tasten sowie beide Abbruchwege ohne POST oder Kontenänderung geprüft.
- [`e2e/kiosk_pin_pad.spec.js`](e2e/kiosk_pin_pad.spec.js)
- [`e2e/legal_pages.spec.js`](e2e/legal_pages.spec.js)
- [`e2e/login_email_change.spec.js`](e2e/login_email_change.spec.js)
- [`e2e/own_profile.spec.js`](e2e/own_profile.spec.js)

### Lagertätigkeiten, Finanzen und Profil

- [`e2e/admin_dialog_layout.spec.js`](e2e/admin_dialog_layout.spec.js) prüft bei Dienstvorlage und Kostenstelle den festen Dialogkopf, die Tastaturbedienung im Querformat und die Fokusrückgabe. Hinzu kommen Preisregeln, Benutzerformular und Auswahlfelder bei Diensten, Essen, Aushängen und Versand.
- [`e2e/admin_meal_overview.spec.js`](e2e/admin_meal_overview.spec.js)
- [`e2e/admin_shift_assignments.spec.js`](e2e/admin_shift_assignments.spec.js)
- [`e2e/camp_list_and_create.spec.js`](e2e/camp_list_and_create.spec.js)
- [`e2e/camp_setting_switches.spec.js`](e2e/camp_setting_switches.spec.js)
- [`e2e/cost_centers.spec.js`](e2e/cost_centers.spec.js)
- [`e2e/dashboard.spec.js`](e2e/dashboard.spec.js)
- [`e2e/datev_profile.spec.js`](e2e/datev_profile.spec.js)
- [`e2e/finance_export.spec.js`](e2e/finance_export.spec.js)
- [`e2e/fliegerlager.spec.js`](e2e/fliegerlager.spec.js) enthält unter anderem die Familienentscheidung mit und ohne JavaScript sowie den PDF-Rahmen mit Download und Fokusrückgabe. Beim Spenden prüft der Test einen ungültigen Betrag sowie das einmalige Konfetti bei erlaubter Bewegung.
- [`e2e/kiosk_profile_stammdaten.spec.js`](e2e/kiosk_profile_stammdaten.spec.js)
- [`e2e/kiosk_profile_subsidy.spec.js`](e2e/kiosk_profile_subsidy.spec.js)
- [`e2e/kjfp_export.spec.js`](e2e/kjfp_export.spec.js)
- [`e2e/limit_settings.spec.js`](e2e/limit_settings.spec.js)
- [`e2e/manual_email.spec.js`](e2e/manual_email.spec.js) prüft Auswahl, Vorschau und Bestätigung mit und ohne Skript, Rollen, E-Mail, Push, Aushang und Rechnungen. Der Worker hat eine eigene Datenbank und einen synthetischen Push-Ursprung. Die Tests vergleichen die abgeschickte Aktion, HTTP-Antworten und gespeicherten Aufträge.
- [`e2e/participant_entries.spec.js`](e2e/participant_entries.spec.js)
- [`e2e/tariff_groups.spec.js`](e2e/tariff_groups.spec.js)

### PWA

- [`e2e/offline_shifts.spec.js`](e2e/offline_shifts.spec.js) prüft automatische Angebote für Getränke, Essen und Dienste, Browserneustart, verschlüsselte Anfragen, Verbindungsfehler, verlorene Antworten und erneute Anmeldung in drei Browsern. Ein eigener Chromium-Fall installiert das echte Manifest in einem temporären Profil. [`offline_authority.py`](offline_authority.py) stellt die Zulassung ausschließlich im isolierten Test bereit.
- [`e2e/pwa.spec.js`](e2e/pwa.spec.js) prüft die getrennten Geltungsbereiche, die Offline-Rückkehr, die Installationshilfe einschließlich Einladungsweg im Querformat sowie die Benachrichtigungsdialoge und ihren Fokus, auch bei der erneuten Aktivierung eines Geräts mit älterem Seitenaufbau.

## Node-Test

- [`requestFailureFilter.test.js`](requestFailureFilter.test.js): erwartete und unerwartete fehlgeschlagene Browser-Requests.

## Gemeinsame Testinfrastruktur

- [`conftest.py`](conftest.py), [`factories.py`](factories.py), [`kiosk_helpers.py`](kiosk_helpers.py): isolierte Testdaten und autorisierte Kiosk-Sitzungen. [`gunicorn_probe_app.py`](gunicorn_probe_app.py) stellt die Prüf-App für Gunicorn bereit; `__init__.py` markiert das Testpaket.
- [`e2e/globalSetup.js`](e2e/globalSetup.js) und [`e2e/sqlite_snapshot.py`](e2e/sqlite_snapshot.py) legen die [Vorlage und isolierte Datenbankkopien](e2e/README.md#server-und-daten) an. [`e2e/server_settings.py`](e2e/server_settings.py) trennt Uploads und Backups.
- [`e2e/fixtures.js`](e2e/fixtures.js) und [`e2e/kioskAccess.js`](e2e/kioskAccess.js): Playwright-Worker, getrennte Datenbanken und Lagerzugang. [`e2e/syntheticPdf.js`](e2e/syntheticPdf.js) und [`e2e/requestFailureFilter.js`](e2e/requestFailureFilter.js): synthetische PDF-Dateien und Browser-Netzfehlerfilter.
