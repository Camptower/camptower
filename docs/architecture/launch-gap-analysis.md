# CampTower vor dem SaaS-Start

Bestandsaufnahme für [#712](https://github.com/Camptower/camptower/issues/712) vom 25. Dezember 2026.
Geprüft wurde [main 472c65baa2b94644b7de8d82f1bbcfcb69791d4e](https://github.com/Camptower/camptower/commit/472c65baa2b94644b7de8d82f1bbcfcb69791d4e)
auf `docs/712-launch-gap-analysis`. Git und GitHub meldeten denselben Stand. Alle Pfade beziehen sich auf die Repository-Wurzel dieses Commits.
Die [Kontextkarten](../../context/index.md) und die [Test-Landkarte](../../tests/TEST_MAP.md) dienten der Navigation. Der Graphify-Graph fehlte. Maßgeblich waren Code, Tests, Migrationen und die unten ausgewiesenen Läufe.

**Entscheidung für die nächste Arbeitsetappe.** Der Kern einer einzelnen Installation ist nutzbar. Vorhandene Camp-Abläufe, Rollen und Abrechnung bleiben die Referenz für #669. Der aktive Lagerwechsel und mehrere Konfigurationen gelten installationsweit. Damit fehlt die Grundlage, rechtlich unabhängige Vereine in derselben Installation getrennt zu bedienen. Keine Freigabe für externe Echtdaten, Migration oder Bezahlstart aus diesem Befund ableiten.

Der Erststart erfolgt ausschließlich als SaaS. Bestehende Installationen, eingeräumte Rechte und Upgradepfade bleiben geschützt. Die technische Entscheidung folgt nach dem Cleanup in #713. Weder diese Analyse noch die spätere ADR beauftragen die Implementierung.

[Architektur](#wie-die-installation-heute-arbeitet) · [Planungskorrekturen](#korrekturen-am-bisherigen-planungsstand) · [Qualitätsbaseline](#qualitätsbaseline) · [Bereinigungsplan](#bereinigungsplan-für-669) · [Arbeitspakete](#vorschlag-für-154-und-milestone-4) · [Kritischer Pfad](#kritischer-pfad-und-übergaben)

## Wie die Installation heute arbeitet

Die [Architekturbeschreibung](../architecture.html) und [Domänendokumentation](../../src/billing/README.md) bleiben die Einstiege. Die folgende Übersicht benennt die für den Launch relevanten Grenzen. Kurznamen für Python-Module liegen unter `src/billing/`, für Tests unter `tests/`.

| Ebene | Ist-Verhalten und Beleg | Konsequenz für die Umstellung |
| --- | --- | --- |
| HTTP und Betrieb | Python 3.13, Django 6.1.4 bis unter 6.2 laut `requirements.txt`. Gunicorn startet im `Dockerfile` mit zwei Workern zu zwei Threads. `src/config/urls.py` und `src/billing/urls.py` verteilen Requests auf Django-Views, Forms, Services und ORM. Templates, CSS und Vanilla-JS liegen in `src/templates/` und `src/static/`. WhiteNoise liefert statische Dateien aus. Siehe `test_canonical_origin.py` und `test_gunicorn_logging.py`. | Origin, Proxy-Vertrauen, Datenzugriff und gespeicherte Einstellungen müssen zusammenpassen. Eine URL allein belegt keine Mitgliedschaft. |
| Datenbank | `src/config/settings.py` nutzt SQLite als Fallback, `docker-compose.yml` PostgreSQL 16. `models.py` verknüpft Camp → Participant → ParticipantFamilyMember, AttendanceDay, Charge und Payment. Lagerwechsel in `Camp.save()` sperrt Datensätze, deaktiviert andere Lager und rotiert die Zugangsgeneration. `unique_active_camp` erlaubt **höchstens ein** aktives Lager, `unique_camp_name_year` gilt installationsweit. `signals.activate_remaining_camp` greift nach Löschung. Siehe `test_kiosk_access.py`, `test_migrations.py` und `test_email_provider_migrations.py`. | Alle direkten und indirekten Fremdschlüssel, Eindeutigkeiten, Löschregeln und globalen Datensätze klassifizieren. Bestehende Migrationen bis `0114_payment_audit_updated.py` einschließlich der zusammengeführten Zweige bewahren. |
| Verwaltung | `auth.py` unterstützt Name oder E-Mail, optional einen vertrauenswürdigen Authelia-Header für ein vorhandenes Konto. Dazu kommen Passkeys und Recovery. `roles.py` initialisiert Gruppen. In `permissions.py` erbt Admin die Bearbeitung, Superuser erfüllen beide Prüfungen. Die gesonderte Gruppe `Huebers` darf zusammen mit Bearbeitern die Verpflegung verwalten. `operator_views.py` regelt Betreiberoptionen. Siehe `test_roles.py`, `test_view_permissions.py`, `test_authelia_sso.py`, `test_passkeys.py`, `test_account_recovery.py` und `test_operator_policy.py`. | Die Gruppen gelten für die Installation. Es fehlen Organisationsmitgliedschaften und ein eigener, protokollierter Zugang für Kundensupport. Ein optionaler Passkey belegt keine MFA-Pflicht. |
| Registrierung | `views.setup_first_admin` richtet die Installation ein. `views.kiosk_self_register` erzeugt einen zu prüfenden Teilnehmenden, die Verwaltung entscheidet über Annahme oder Ablehnung. `consent_guardian_portal.py` behandelt Sorgeberechtigte über Einladung und Prüfung. Belegt in `test_setup_flow.py`, `test_kiosk.py` (u. a. `test_stale_registration_rejection_preserves_concurrent_approval`) und `test_consent_guardian_submissions.py`. | Interessentenanfrage ohne Produktzugang, manuelle Pilotanlage nach Freigabe und Teilnehmerregistrierung im zugeordneten Camp sind drei getrennte Prozesse. Weder eine Anfrage noch eine Teilnehmeranmeldung darf einen Verein anlegen oder einen Vertrag schließen. |
| Lageralltag | `KioskAccessMiddleware` in `kiosk_access.py` prüft den Lagerzugang. Persönliche und familiäre Sitzungen, privater und zentraler Kiosk, Wartung, Vor- und Nachlauf sowie `CampFeatureOverride` haben eigene Regeln. `MealSignup`, `MealOrder`, `AttendanceDay`, `ShiftAssignment` und `ShiftAuditLog` bilden Buchung, Anwesenheit und Dienste ab. Siehe `test_kiosk_camp_phases.py`, `test_kiosk_maintenance.py`, `test_camp_feature_controls.py`, `test_meal_booking_overrides.py`, `test_daily_attendance.py` und `test_shifts.py`. | Ein Feature-Schalter steuert die Funktion im Lager. Die Freischaltung für den bezahlten Teilnehmerbetrieb fehlt. Die zeitlich begrenzte Voranmeldung und die administrative Nachbereitung müssen unabhängig davon möglich bleiben. |
| Dateien und Import | `importers.py` verarbeitet CSV/XLSX. `upload_validation.py`, `consent_uploads.py` und `receipt_storage.py` behandeln Uploads und Belege. Standard ist FileSystemStorage unter `src/media`, mit persistentem Volume im Container. `apps.py` lädt `signals.py`, das alte Belege nach Commit auf weitere Referenzen prüft. Siehe `test_importers.py`, `test_consent_uploads.py`, `test_receipt_quota.py`, `test_upload_storage_hardening.py`. | Einzeldownload, Sammelpaket, Importvorschau und Löschauftrag brauchen dieselbe Eigentümergrenze. `retention.py` und `test_data_retention_gdpr.py` belegen Teilfunktionen, keinen vollständigen Vereins-Exit. |
| Sessions und Cache | Ohne eigene `CACHES`- oder `SESSION_ENGINE`-Vorgabe gelten Djangos lokaler Prozesscache und DB-Sessions. `pwa_views.py` versioniert die drei Oberflächen getrennt. `src/templates/billing/service_worker.js` puffert statische Ressourcen und liefert bei Navigationsfehlern die Offline-Seite. Siehe `test_pwa.py` und `e2e/pwa.spec.js`. | Der Offline-Hinweis ermöglicht keine synchronisierten Offline-Buchungen. Cache-Schlüssel, Sitzungswechsel, Widerruf und gemeinsam verwendete Geräte in #693/#713 berücksichtigen. |
| Asynchrone Arbeit | Compose führt `run_email_worker`, `run_push_worker`, `run_account_recovery_worker`, `run_consent_publication_notice_worker` und `run_daily_settlement_backup` jeweils als Schleife aus. Persistierte Zustände umfassen `EmailDelivery`, `PushMessage`, `AccountRecoveryDeliveryRequest` und `ConsentPublicationNoticeJob`. SMTP, Cloudflare Email, Web Push und externes SSO sind optional. Siehe `test_email_delivery.py`, `test_cloudflare_email.py`, `test_push_commands.py`, `test_account_recovery_workers.py`, `test_consent_publication_notices.py`, `test_daily_settlement_backups.py`. | Jobs laufen ohne HTTP-Request. Bei Ausführung und Wiederholung Auftrag, Adressat, Berechtigung und Camp-Zugehörigkeit erneut zuordnen. Ein täglicher Abrechnungslauf ersetzt keine Wiederherstellung von Datenbank und Medien. |
| Auslieferung | Compose trennt App, DB, Storage-Migration, Worker und Updater. `deployment_agent.py` integriert Portainer und Registry. `.github/workflows/docker.yml` baut und prüft Images, `release.yml` übernimmt die manuelle Promotion. [Betrieb](../../deploy/README.md), [SBOM](../sbom.md), `test_compose_configuration.py`, `test_deployment_updates.py`, `test_release_integrity.py`. | Staging-Erfolg ist nur ein Teilnachweis. Ausfallbudget, Notbetrieb, Offsite-Restore, Rollback und Kapazitätsgrenze vor dem Pilotbetrieb praktisch belegen. |

### Geldflüsse und historische Nachweise

- `services.py` ermittelt in `participant_subsidy_rate` den Gruppenfaktor oder persönliche Faktoren. Familienregeln und einzelne Preispositionen bleiben gesondert prüfbar. `money` quantisiert Decimal-Werte auf 0,01 nach dem aktiven Dezimalkontext. Einzel- und Stapelabrechnung berechnen **Saldo = Soll − Zahlungen − anerkannte Auslagen + Auszahlungen**. Negativer Saldo bedeutet Guthaben. Siehe `test_custom_tariffs.py`, `test_family_billing.py` und `test_settlements.py`.
- `create_credit_payout` sperrt den Teilnehmer und prüft den Idempotenzschlüssel. Die [ADR zu #443](../adr-443-credit-payout.md) und `test_credit_payout.py` beschreiben das separate Auszahlungsjournal. `BookingAuditLog` und `PaymentAuditLog` halten Änderungen fest. Rücknahme, parallele Wiederherstellung und Wiederholung sind eigene Fälle in `test_booking_audit.py`, `test_payment_audit.py` und `test_security_concurrency.py`.
- `create_settlement_run` erzeugt je Lager eine Version mit Summen und Kostenstellendaten. `Settlement.data` hält die Positionen je Person fest. `test_settlement_runs.py::test_historical_exports_use_snapshot_data` schützt den historischen Export. Der periodenbezogene Finanzexport rekonstruiert dagegen Vorgänge einschließlich Korrekturen (`finance_export.py`, `datev_export.py`, `test_finance_export.py`, `test_datev_export.py`). Die Förderabrechnung hat einen eigenen Vertrag in `kjfp_export.py` und `test_kjfp_export.py`.
- #718 benötigt noch einen durchgängigen Soll-Ist-Abgleich über Wiederanlauf, Periodenwechsel, Korrektur und Restore. #704 betrifft ausschließlich Gebühren des Betreibers. Teilnehmergelder bleiben beim Verein. Ein Guthaben oder Zahlungsdatensatz des Camps darf keine SaaS-Lizenz aktivieren.

### Frühe Fragen für #703 und #713

| Schutzgut und Grenze | Zu verlangender Nachweis mit synthetischen Vereinen A und B |
| --- | --- |
| Rechtsidentität und Berechtigung | Zwei unabhängige Vereine bleiben getrennt, zwei interne Abteilungen von A teilen die Lizenz. Betreiberportal, Vereinsverwaltung und Teilnehmerbereich haben getrennte Rechte. Fehlender oder widersprüchlicher Kontext verweigert Zugriff, auch nach Rollenwechsel. |
| Daten und Hintergrundarbeit | Modellbeziehungen, Suche, API, Exporte, Medien, Cache, Mail, Queue und Audit liefern oder ändern ausschließlich Daten der zugeordneten Organisation. Eine Wiederholung nach Sperre bleibt ohne unberechtigte Wirkung. |
| Migration und Betrieb | Alle Altbestände vor Zuordnung zählen, unklare Eigentümer sperren, Summen, Historien und Medien vor und nach Trockenlauf vergleichen. Wiederherstellung und Löschung von A lassen B unverändert. Kein Eingriff in laufende Camps. |

Für die ADR sind gemeinsame PostgreSQL-Tabellen mit erzwungener Isolation, getrennte Schemas und getrennte Datenbanken zu vergleichen. Bei gemeinsamen Tabellen ist die Durchsetzung auf allen Zugriffspfaden zu belegen, bei Schemas die sichere Kontextumschaltung und Migration je Schema, bei Datenbanken das Betriebsbudget für Verbindungen, Updates und Restore. Auswahl und Lastgrenzen bleiben offen.

## Korrekturen am bisherigen Planungsstand

[Milestone 4](https://github.com/Camptower/camptower/milestone/4) enthält beim Abgleich **39 offene und 0 geschlossene Einträge**. [#154](https://github.com/Camptower/camptower/issues/154) ist das Dach über 38 Paketen, davon 33 ursprünglich benannte und fünf weitere (#340, #636, #649, #758, #799). Die Kommentare zu #154 liefern Prüffragen zu Datenschutz, privilegierten Zugängen, Domains und Verfügbarkeit. Einzelne Technologieempfehlungen daraus sind keine beschlossenen Voraussetzungen.

| Historischer Bezug | Abgleich mit Main und Konsequenz |
| --- | --- |
| #125, #595, #666, #668 | **Umgesetzt** sind optionales Forward-Auth, Camp-Schalter ([#666](https://github.com/Camptower/camptower/pull/666), `35b7fb5`) und verwaltbare Rechtstexte ([#668](https://github.com/Camptower/camptower/pull/668), `b8e95e7`). `auth.py`, `feature_controls.py`, `legal_views.py` und `test_authelia_sso.py`, `test_camp_feature_controls.py`, `test_legal_pages.py` belegen den Umfang. Den Offen-Vermerk zu #666 in #154 streichen. |
| #673, #679, #688 | Der Plan-PR [#679](https://github.com/Camptower/camptower/pull/679) wurde **ohne Merge geschlossen**. #673 ist geschlossen, das Redesign kam über [#781](https://github.com/Camptower/camptower/pull/781) und u. a. #819. Siehe `docs/design/stitch-review/`, `test_admin_redesign.py`, `e2e/camp_list_and_create.spec.js`. Rebranding **teilweise umgesetzt** durch #689 und das UI, #688 bleibt offen. `pwa_views.py` enthält noch frühere Anzeigenamen, `test_pwa.py` schützt den Manifestvertrag. Keine pauschale Umbenennung von Cache- oder Kompatibilitätsschlüsseln. |
| #188, #683 | **Umgesetzt** für Einwilligungen und Lagerunterlagen durch [#683](https://github.com/Camptower/camptower/pull/683), `4ddd149`. `consent_uploads.py`, `consent_views.py`, `test_consent_rules_pdf.py`, `test_consent_review.py` und `test_consent_retention.py` begrenzen den Nachweis. Keine allgemeine Dokumentenablage daraus ableiten. |
| #675–#678 | **Umgesetzt** sind eigene Kostenstellen (#811), Tarife (#814), Finanzexport (#816) und KJFP ([#690](https://github.com/Camptower/camptower/pull/690), `06ffd6a`). Belegt durch `CustomCostCenter`, `CustomTariffGroup`, die Exportmodule oben sowie `test_cost_center_management.py`, `test_tariff_management.py`, `e2e/finance_export.spec.js`, `e2e/kjfp_export.spec.js`. Vorhandenen DATEV-Export erhalten. Zusätzliche Formate bleiben bedarfsabhängig. |
| #348, #350, #523, #524 | Weiter offen. Bewegung, Abstände und Kontrast **teilweise umgesetzt** in `src/static/billing/admin-redesign.css` und `camp-list.css`, geprüft u. a. mit `test_motion_audit.py`, `e2e/contrast_mode.spec.js`, `e2e/admin_accessibility.spec.js`. Bei #523 sind Feldfehler punktuell getestet, die vollständige Semantik aller Mahlzeiten-Mails bleibt **nicht verifiziert** (`email_delivery.py`, `test_email_delivery.py`). Nur nachgewiesene Barrieren in zugesagten Kernabläufen vorziehen. |
| #733, #736, #740 | CodeQL bei Doku-PRs am konkreten PR prüfen. Bedienbare Laufzeitoptionen sind durch #812 **teilweise umgesetzt** (`operator_policy.py`, `test_operator_policy.py`, [Laufzeitoptionen](../runtime-settings.md)). Ein grüner Firefox-Lauf erledigt keine Flake-Analyse über mehrere Läufe. Fehler und Wiederholungen in #740 separat verfolgen. |

**Offene PRs beim Stichtag.** Sechs Versionsänderungen, alle ungemergt. [#821](https://github.com/Camptower/camptower/pull/821) betrifft Playwright 1.66.1, daher Lockfile, CI-Image und `scripts/check_playwright_image.py` zusammen prüfen. [#822](https://github.com/Camptower/camptower/pull/822) (ReportLab 5.2.0) und [#824](https://github.com/Camptower/camptower/pull/824) (pypdf 7.4.2) berühren PDF-Erzeugung und Prüfung. [#825](https://github.com/Camptower/camptower/pull/825) (dj-database-url 3.2.0) berührt DB-Konfiguration. [#823](https://github.com/Camptower/camptower/pull/823) (mypy 2.5.0) und [#826](https://github.com/Camptower/camptower/pull/826) (Ruff 0.17.8) verschieben Entwicklungsuntergrenzen. Die Python-Bereiche erlauben bereits neuere Auflösungen. Vor #669 Versionen erneut festhalten und diese PRs getrennt lassen.

**Externe Abstimmung.** [Website #21](https://github.com/Camptower/camptower.com/issues/21) ist offen. Die drei Modelle Veranstaltungspauschale, tatsächliche Teilnehmertage und Jahreslizenz ohne Veranstaltungslimit gehören gemeinsam in Website, Verträge, Rechnung und Tests. Vor Veröffentlichung Definition der Tage, Vorauszahlung, Schätzung und Abgleich, Ablaufwarnungen, Erstattungen und Preisstand freigeben. Es liegt hier kein belastbarer Verkaufs-, Rechts- oder Zahlungsbereitschaftsnachweis vor.

## Qualitätsbaseline

### Bestehende CI für den geprüften Main-Commit

[Tests #1854, Versuch 1](https://github.com/Camptower/camptower/actions/runs/51859238684) war mit zehn erfolgreichen Jobs grün, einschließlich [Änderungsumfang](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330078052) und [CI gate](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160338536920). Die Jobzeit enthält die Einrichtung. Die rechte Spalte verwendet die Laufzeit aus dem Testprotokoll, soweit verfügbar.

| Job | Jobzeit | Ergebnis und reine Laufzeit |
| --- | ---: | --- |
| [Qualität](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330167977) | 27 s | Ruff, Format und mypy grün |
| [Python](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330167947) | 557 s | Django-Check grün. Zwei Worker, 3.753 bestanden, 65 übersprungen, 1.907 Warnungen in 342,44 s. Separat 32 Migrationstests in 188,45 s bestanden. |
| [PostgreSQL 16](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330168006) | 96 s | 76 bestanden, 1 übersprungen, 17 Warnungen in 43,53 s. Teilmenge aus Parallelität, synthetischem Staging und Sorgeberechtigten. `test_seed_staging_demo.py` enthält einen Fall nur für andere Backends. |
| [Chromium](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330168075) | 834 s | 210 bestanden in 13,0 min |
| [Firefox](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330168020) | 1.392 s | 209 bestanden, 1 übersprungen in 22,3 min. `fliegerlager.spec.js` nimmt die Systemfarbmodus-Emulation in Firefox explizit aus. |
| [WebKit](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330168041) | 1.095 s | 210 bestanden in 17,4 min |
| [SQLite-Benchmark](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330167987) | 113 s | 1 bestanden in 64,88 s |
| [PostgreSQL-Benchmark](https://github.com/Camptower/camptower/actions/runs/51859238684/job/160330168033) | 131 s | 1 bestanden in 81,58 s |

Die beiden weiteren Push-Workflows waren erfolgreich. [DAST](https://github.com/Camptower/camptower/actions/runs/51859238599) führte den vertrauenswürdigen Main-Job aus, der PR-Job war ereignisbedingt inaktiv. [Trivy](https://github.com/Camptower/camptower/actions/runs/51859238613) bestand. Der nachgelagerte [Docker-Lauf](https://github.com/Camptower/camptower/actions/runs/51861906951) meldet Build, Publikation und Staging erfolgreich, die Entwicklungspublikation war übersprungen. Das sind bestehende CI-Belege. Diese Analyse hat kein Deployment ausgelöst.

Die GitHub-API für `repos/Camptower/camptower/rules/branches/main` meldete PR-Pflicht, `CI gate` als erforderlichen Status, Code-Scanning, Copilot-Review-Regel sowie Schutz gegen Löschen und nicht vorspulbare Updates. Die Check-Runs der Revision für Python, JavaScript/TypeScript und Actions waren grün. Das belegt keine bestimmte menschliche Freigabe. Die [Release-Dokumentation](../release-security.md) und `SECURITY.md` liegen inzwischen vor. #722 muss den Stand gegenüber seiner Ausgangslage vom 9. Dezember nachführen.

Für den Vergleich zählt die [Workflow-Auswahl](../../.github/workflows/ci.yml). Auf Main laufen alle drei Browser vollständig. Bei regulären Code-PRs laufen Chromium vollständig und Firefox/WebKit mit `@cross-browser`. Reine Doku-PRs dürfen nach der Pfadprüfung die teuren Testjobs überspringen. Ein solcher PR-Lauf misst keine neue Suite-Laufzeit. Die PostgreSQL-Teilmenge überschneidet sich mit der regulären Sammlung. Bestandszahlen daher nicht addieren.

### Positionsbericht und Ressourcenbedarf

Die Artefakte [SQLite](https://github.com/Camptower/camptower/actions/runs/51859238684/artifacts/17876644251) und [PostgreSQL](https://github.com/Camptower/camptower/actions/runs/51859238684/artifacts/17876479418) nennen Python 3.13.18, den geprüften SHA und einen sauberen Arbeitsbaum. Beide SHA-256-Werte für `services.py` stimmen mit der ausgecheckten Datei überein. `tests/test_position_report_performance.py` vergleicht den vollständigen Bericht mit der eingebetteten Referenz `faad22a`. Die [frühere Messung](../performance/position-report.md) bleibt historisch.

| DB | Buchungen | Referenz p50 (s) | Aktuell p50 (s) | Aktuell p95 (s) | Python-Spitze (Byte) | DB-Größe (Byte) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SQLite | 10.000 | 0,279 | 0,059 | 0,063 | 878.407 | 4.157.440 |
| SQLite | 50.000 | 1,134 | 0,259 | 0,343 | 1.175.975 | 11.530.240 |
| SQLite | 100.000 | 2,282 | 0,503 | 0,535 | 1.175.589 | 20.897.792 |
| PostgreSQL | 10.000 | 0,505 | 0,085 | 0,092 | 1.638.182 | 16.817.175 |
| PostgreSQL | 50.000 | 1,367 | 0,266 | 0,276 | 1.820.406 | 24.452.119 |
| PostgreSQL | 100.000 | 2,432 | 0,579 | 0,653 | 1.799.459 | 34.110.487 |

Synthetisch je 1.000 Teilnehmende und Familienmitglieder, 30 Tage, 100 Artikelgruppen. Nach der Aufwärmphase fünf Zeitmessungen je Variante ohne Datenaufbau. p50 ist der Median, p95 nach nächstem Rang (aufgerundet) bei fünf Werten das Maximum. Diese Stichprobe reicht nicht für eine Zusage zur Antwortzeit. `tracemalloc` misst separat Python-Allokationen, keine Prozess- oder DB-Server-Spitze. Beide 100.000er-Fälle halten 5 s Median und 128 MiB ein. Für #715 fehlen noch gleichzeitige Camps, Worker-Rückstau, Exportlast und Wiederanlauf unter Last.

Zur Wiederholung in einer leeren Testumgebung pro Backend `POSITION_REPORT_PERFORMANCE=1`, `POSITION_REPORT_BENCHMARK_JSON` (Ergebnisdatei) und `DATABASE_URL` wie im Benchmark-Job setzen und `.venv/bin/python -m pytest tests/test_position_report_performance.py -m position_report_performance -q` ausführen. Für PostgreSQL ausschließlich eine isolierte Testdatenbank verwenden. JSON vor Ablauf der Artefakte auswerten, `base_commit`, `worktree_dirty`, `optimized_services_sha256`, Backend und Stichprobengröße abgleichen.

### Lokale Gegenproben und Abfragezahlen

Python 3.13.5, Django 6.1.4, SQLite, Ruff 0.17.8 und mypy 2.5.0. Die lokale Umgebung hatte ein CPU-Kontingent von vier Kernen und ein Speicherlimit von 16 GiB. Das sind Obergrenzen. `ruff check .`, `ruff format --check .` (710 Dateien), `python src/manage.py check`, `mypy src --warn-unreachable` (252 Dateien) und `node --test tests/requestFailureFilter.test.js` bestanden. `pyproject.toml` aktiviert die Prüfung unerreichbaren Codes bereits. mypy weist auf ungeprüfte untypisierte Funktionskörper in `importers.py`, `admin.py` und `views.py` hin. Ein grünes Ergebnis beweist keine vollständige Erreichbarkeit.

| Pytest-Fall unter `tests/` | Stichprobe | SQL-Abfragen |
| --- | --- | ---: |
| `test_position_report.py::test_position_report_query_budget_is_bounded_as_camp_size_grows` | 1 bzw. 4 Personen mit Familie, Mahlzeit und Buchung | 5 / 5 |
| `test_finance_export.py::test_finance_document_query_count_is_constant_with_group_tariff_rows` | 2 bzw. 14 Zeilen, Gruppentarif | 21 / 21 |
| `test_family_billing.py::test_tracked_attendance_keeps_batch_settlements_query_bounded` | 3 Familien mit erfasster Anwesenheit | 11 |
| `test_settlements.py::test_participant_kiosk_summaries_batch_partner_billing_queries` | 3 Personen mit Buchungen und Auslagen | 9 |

Alle vier Fälle bestanden. Für die exakte Wiederholung die obigen Node-IDs als Argumente übergeben. Die Messung ergänzt die bereits vorhandenen Abfrage-Kontexte um die Anzahl nach dem regulären Abschluss. Sie protokolliert keinen SQL-Inhalt.

```bash
.venv/bin/python - tests/test_position_report.py::test_position_report_query_budget_is_bounded_as_camp_size_grows <<'PY'
import sys
import pytest
from django.test.utils import CaptureQueriesContext

original = CaptureQueriesContext.__exit__
def count(context, *args):
    result = original(context, *args)
    print("queries", len(context))
    return result

CaptureQueriesContext.__exit__ = count
raise SystemExit(pytest.main(["-qs", *sys.argv[1:]]))
PY
```

Die Stichproben zeigen keine Zunahme in den beiden Größenvergleichen. Erst ein gemessener Anstieg oder ein langsamer Abfrageplan rechtfertigt zusätzliche Indizes oder Caches.

### Abdeckung kritischer Pfade

Der reguläre SQLite-Lauf mit Branch-Coverage (pytest 9.2.0, pytest-cov 7.1.0, coverage.py 7.18.0, zwei Worker) ergab **3.753 bestanden, 65 übersprungen, 1.909 Warnungen in 963,94 s**. Gemessen wurde der Anwendungscode von `472c65b` mit reinem Dokumentationsdiff. Die Messung umfasst weder den separaten Migrationslauf noch die PostgreSQL-Matrix oder Browser. Die Instrumentierung verändert die Laufzeit. Dieser Wert lässt sich nur mit einer gleich instrumentierten Wiederholung vergleichen.

Im ersten Versuch sperrte die Sandbox das Erzeugen lokaler Sockets. 3.713 Fälle bestanden, 65 wurden übersprungen, 31 scheiterten und 9 meldeten Einrichtungsfehler (Exit 1 nach 1.029,55 s). Alle 40 betroffenen Fälle in `test_deployment_agent.py`, `test_sbom.py`, `test_gunicorn_parser_guard.py`, `test_gunicorn_logging.py` und `test_updater_policy.py` bestanden mit lokalen Sockets in 33,80 s. Danach folgte der oben ausgewiesene vollständige Wiederholungslauf ohne Teständerung.

**Messgrenze in `pyproject.toml`.** Der Ausschlussausdruck `pass` trifft auch `password` und `user_passes_test`. Damit kann die Auswertung ganze Authentifizierungsfunktionen ausblenden. Die Gegenprobe liest dieselben Ausführungsdaten mit einer temporären Konfiguration, die nur alleinstehende `pass`-Zeilen ausschließt. Beide Auswertungen zeigen getroffen/gezählt. „–“ bedeutet keine von coverage.py gezählten Zweige. Die Funktionszeilen sind Ausschnitte der Module. Sie dürfen nicht zu den Modulwerten addiert werden.

| Bereich | Projekt · Anweisungen | Projekt · Zweige | Gegenprobe · Anweisungen | Gegenprobe · Zweige |
| --- | ---: | ---: | ---: | ---: |
| Verwaltungslogin · `auth.py` | 11/14 | 0/2 | 38/43 | 6/8 |
| Rollen · `permissions.py` | 17/19 | 0/2 | 22/24 | 0/2 |
| Gerätezugang · `kiosk_access.py` | 73/79 | 15/18 | 73/79 | 15/18 |
| Kiosk · `kiosk_security.py` | 138/145 | 39/48 | 138/145 | 39/48 |
| Einwilligung · `consent_requirements.py` | 95/97 | 38/40 | 95/97 | 38/40 |
| Fachlogik · `services.py` | 1258/1347 | 430/510 | 1258/1347 | 430/510 |
| Finanzexport · `finance_export.py` | 344/392 | 141/186 | 344/392 | 141/186 |
| Förderung · `kjfp_export.py` | 387/392 | 62/66 | 387/392 | 62/66 |
| Mail · `email_delivery.py` | 357/371 | 98/114 | 357/372 | 98/116 |
| Aufbewahrung · `retention.py` | 214/219 | 43/52 | 214/219 | 43/52 |
| `views.kiosk_self_register` | 35/44 | 13/18 | 35/44 | 13/18 |
| `views.approve_participant_registration` | 17/20 | 4/4 | 17/20 | 4/4 |
| `services.calculate_participant_settlement` | 12/12 | – | 12/12 | – |
| `services.calculate_participant_settlements` | 23/24 | 7/8 | 23/24 | 7/8 |
| `services.create_credit_payout` | 26/30 | 12/16 | 26/30 | 12/16 |
| `services.restore_payment_from_audit_log` | 24/30 | 6/8 | 24/30 | 6/8 |
| `services.calculate_position_report` | 96/98 | 52/56 | 96/98 | 52/56 |
| `consent_views._age_on_camp_start` | 0/6 | 0/2 | 0/6 | 0/2 |

Wiederholung aus der Repository-Wurzel, ohne Änderung an der Projektkonfiguration. Vorherige lokale Coverage-Daten bei Bedarf separat sichern.

```bash
.venv/bin/python -m pytest -n 2 --dist=loadfile --ignore=tests/test_migrations.py --durations=25 \
  --cov=billing --cov-report=json:coverage-project.json -q
.venv/bin/python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

source = Path("pyproject.toml").read_text()
assert source.count('"pass",') == 1
with TemporaryDirectory() as directory:
    alternate = Path(directory) / "coverage.toml"
    alternate.write_text(source.replace('"pass",', r'"^\\s*pass\\s*$",'))
    subprocess.run([sys.executable, "-m", "coverage", "json", f"--rcfile={alternate}",
                    "-o", "coverage-comparison.json"], check=True)
PY
```

#669 sollte zuerst diese Messgrenze mit einem kleinen Regressionstest für beide Namensformen klären. Bei einer Änderung des Nenners beide Stände mit derselben Regel erneut auswerten. Für #720 zählen weiterhin beobachtbare Rollen-, Wiederholungs- und Fehlerfälle. Auch ein vollständig durchlaufener Zweig belegt keine fachlich richtige Assertion.

## Bereinigungsplan für #669

Die Reihenfolge gilt innerhalb **eines** PRs. P0 schützt Verträge und beseitigt nachgewiesene Blocker. P1 bezeichnet gezielte Verbesserungen, die bei fehlender Sicherheit zurückstehen. Vor jeder Verhaltensänderung Regression mit unverändertem Anwendungscode reproduzieren. Bei reiner Konsolidierung zunächst beide bestehenden Verträge charakterisieren. Jede Änderung separat prüfen und zuordnen.

| Reihenfolge | Fundstelle und Befund | Risiko, Abhängigkeit und Abnahme |
| --- | --- | --- |
| 1 · P0 | Referenzbestand auf neuem grünem Main einfrieren. `tests/TEST_MAP.md` nennt historische 119 Python-Module, 19 Specs und einen Node-Test. Heute sind es 173, 38 und 1. In der Datei fehlen 52 Python- und 19 Spec-Dateinamen, u. a. `test_finance_export.py`. | Je Pfad aus `git ls-files 'tests/test_*.py' 'tests/e2e/*.spec.js' 'tests/*.test.js'` den Basisnamen gegen die Landkarte prüfen. Jede Datei einem Fachgebiet zuordnen, historische Zahlen als solche bewahren. Direkte Node-Tests, Rollengrenzen, Migrationszweige und Backend-Auswahl gesondert ausweisen. |
| 2 · P0 | `services.py` berechnet in `calculate_participant_settlement` und `calculate_participant_settlements` Summen und Saldo parallel. Der Stapelpfad lädt gezielt vor. `test_family_billing.py`, `test_credit_payout.py`, `test_settlements.py` und `test_settlement_runs.py` bilden den Ausgangspunkt. | Nur die gemeinsame reine Rechnung nach Paritätstest zusammenführen. Einzel- und Stapelpfad mit Familie, Tarifwechsel, Storno, Zahlung, Auslage, Guthaben und leerer Liste vergleichen. Kein geändertes Runden, keine zusätzliche Abfrage, unveränderte historische Exporte und Auditfolge. Bei Abweichung vor #718 fachlich klären. |
| 3 · P0 | `Camp.save`, `signals.py`, `permissions.py`, `feature_controls.py`, `kiosk_access.py`, `urls.py` und `src/config/middleware.py` bestimmen heute globale und lagerbezogene Grenzen. `operator_policy.py` und `runtime_limits.py` verwalten installationsweite Vorgaben. | Für #713/#714 erhalten. Ein mehrfacher Check kann unterschiedliche Einstiege oder eine erneute Prüfung unter Sperre schützen. Aufruf über URL, Template, Admin, Worker und Wiederholung prüfen. Nur nach gleichwertigen Positiv- und Negativtests ändern. Keine Organisationsgrenze vorwegnehmen. |
| 4 · P1 | In `models.py` sind `Participant.clean` und `ParticipantFamilyMember.clean` (1205/1375) sowie beide `age_on` (1230/1410) jeweils identisch. | Die Geburtstags-, Schalttags- und Zukunftsfälle aus `test_daily_attendance.py` wiederverwenden. Fehlende Varianten für beide Modelle einschließlich leerem Datum und PLZ-Leerraum ergänzen. Feldbezogene Validierung und Aufruf von `super().clean()` erhalten. In `test_forms.py` und `test_family_billing.py` den ergänzten Vertrag nachweisen. |
| 5 · P1 | `email_credentials.py:30`, `importers.py:457` und `receipt_storage.py:50` normalisieren die Liste der Ersatzschlüssel identisch. | Hohes Schadenspotenzial bei Rotation. Nur die Auswertung der Konfiguration erwägen. Fachliche Formate, Schlüsselzwecke und historische Lesbarkeit getrennt erhalten. `test_email_delivery.py` und `test_upload_storage_hardening.py` mit Wechsel, Duplikaten, ungültigen Werten und Wiederherstellung prüfen. Bei Unsicherheit zurückstellen, damit #713 Daten weiter zuordnen kann. |
| 6 · P1 | `test_cost_center_management.py:21` und `test_tariff_management.py:16` erstellen dieselbe angemeldete Gruppenrolle. `tests/factories.py` und `tests/conftest.py` sind die gemeinsamen Einstiege. | Jeder Test erhält weiterhin eigene Daten und einen eigenen Client. Keinen Superuser für die normale Admin-Gruppe einsetzen. Nur Setup zusammenführen, Kostenstellen- und Tarifassertionen getrennt lassen. Laufzeitgewinn nur bei Messnachweis angeben. |
| 7 · P1 | Wiederholte lokale Testhilfen in `test_credit_payout.py:265/307`, `test_kiosk_partner_access.py:1150/1194`, `test_meal_booking_overrides.py:276/344` und `test_security_concurrency.py:542/704` sowie `:633/783`. | Nur identische Vorbereitung bündeln. Identische und abweichende Wiederholung, Einladung und Annahme, Buchung und Rücknahme sowie manuelles Schließen und Bestellversand separat prüfen. Unabhängige PostgreSQL-Verbindungen, Synchronisationspunkte und klare Fehlerorte bewahren. |
| 8 · P1 | `e2e/fixtures.js` bietet `openAdmin`. `camp_feature_controls.spec.js`, `legal_pages.spec.js` und `kjfp_export.spec.js` enthalten eigene Setup-Sequenzen. In der Main-CI ist Firefox der längste Job. | Gleichwertigen Login teilen, echte Setup-/CSRF-Tests, unterschiedliche Konten, Administrationsoberfläche, Gastzugang, PIN, private und zentrale Geräte trennen. Navigationen und isolierte DB-Starts je Szenario vor und nach zählen. Je Engine gleiche Auswahl, keine geteilte veränderliche Sitzung. |
| 9 · P1 | Templates, JS, CSS, Icons und Manifest gegen `pwa_views.service_worker` und `src/templates/billing/service_worker.js` prüfen. `app-v8.css` hat aktive Template-Verbraucher. `package.json` deklariert Playwright. Python-Abhängigkeiten verteilen sich auf App, Updater und Entwicklung. | Vor Entfernung alle URL-Namen, Template-Tags, über CSS geladene Dateien, dynamischen Imports, optionale Dienstkonfiguration und Container prüfen. `collectstatic`, Offline-Start und Browser belegen. Bei Änderung gecachter Assets Version und exakten Cache-Test aktualisieren. Kein Paket allein wegen fehlendem Python-Import entfernen. |
| 10 · P1 | `docs/development.html` nennt pytest-mock, obwohl `requirements-dev.txt` und die Tests es nicht voraussetzen. CONTRIBUTING verweist auf zwei fehlende Adapter (CLAUDE.md und .agents/rules/repository-guidelines.md). `GEMINI.md` verweist inzwischen portabel auf AGENTS. `docs/README.md` verkürzt Rollen und Förderformel. | Unter #722 kanonische Quellen verlinken, Rollen und Gruppentarife nachziehen, veraltete Hinweise entfernen. CI-Befehle, Compose-Mounts, [Laufzeitoptionen](../runtime-settings.md) und Upgradeanleitung abgleichen. Unterschiedliche Worker-Rechte und Konfigurationen beibehalten. Keine neue parallele Dokumentationsstruktur. |

**Duplikatmessung.** Python 3.13, 284 Dateien in `src/billing/` ohne Migrationen und in `tests/`. Neun Gruppen gleicher Funktionskörper, drei in der Anwendung und sechs in Testhilfen (Zeilen 4–7). Verglichen wurden auch verschachtelte Funktionen, mit Docstrings, ohne äußere Signatur, Dekoratoren und Positionen. Ähnliche Teilberechnungen wie die Saldoformel werden von diesem Vergleich nicht erfasst.

```python
import ast
from collections import defaultdict
from pathlib import Path

groups = defaultdict(list)
for root in (Path("src/billing"), Path("tests")):
    for path in root.rglob("*.py"):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and len(node.body) >= 4:
                key = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                groups[key].append((str(path), node.lineno))
print([items for items in groups.values() if len(items) > 1])
```

**Löschgrenze.** Ein einzelner statischer Treffer oder fehlende Coverage reicht nicht aus. In #669 Querverweise mit Django-Registrierung, Vorwärts- und Rückwärtsauflösung von URLs, gerenderten Templates, Signals, Commands, optionalen Integrationen und externen Upgradepfaden abgleichen. Für jede Entfernung den bisherigen Aufrufer oder sein nachgewiesenes Ende, verbleibende Assertions und Rückfallweg dokumentieren. Unklare Pfade mit Grund und Wirkung auf #713 erhalten.

**Vergleichsprotokoll.** Bei gleicher Revision der Tools, Datenmenge, Workerzahl, Engine und Auswahl getrennt messen. Fokussierte Kandidaten nach einem Aufwärmlauf mehrfach vor und nach dem Eingriff ausführen und Einzelzeiten, Median und Streuung festhalten. Dazu Abfragen, Browsernavigationen, Aufbauten, getroffene Zweige, Fehlschläge und Skips ausweisen. Migrationslauf seriell lassen. Die in der Test-Landkarte bereits eingesparten Manifestaufrufe und Workbook-Aufbauten gehören zur Ausgangslage. Es gibt noch keine #669-Einsparung.

### Ein möglicher verwaister Helfer

Von 2.030 Dateien aus `git ls-tree -r --name-only 472c65b` waren 1.166 als UTF-8 ohne NUL lesbar. Die AST-Suche in `src/billing/` und `src/config/` ergab 425 modulweite private Funktionen mit 419 verschiedenen Namen. Gezählt wurden synchrone und asynchrone Definitionen mit einfachem führendem Unterstrich, ohne Klassenmethoden, verschachtelte Funktionen und Migrationsdefinitionen. Für die Referenzsuche zählten alle Textdateien einschließlich Migrationen.

Nur ein Name kam als eigenständiges Wort genau einmal vor. `git grep -w _age_on_camp_start 472c65b` liefert die Definition in `consent_views.py:53`. Die Funktion kam mit #683 und hat keinen Dekorator. Im instrumentierten SQLite-Lauf wurde keine ihrer sechs Anweisungen ausgeführt. `consent_menu` nutzt heute die Altersprüfung in `consent_requirements.py:148–150`. Der ähnlich benannte Test in `test_daily_attendance.py` ruft die Modellmethoden auf. In #669 zuerst Laufzeit und externe Verwendung klären. `test_consent_requirements.py::test_missing_birth_or_camp_start_is_unresolved_for_minor_target` und die Tests für Sorgeberechtigte müssen weiterhin ein ungeklärtes Alter korrekt behandeln. Nur den überzähligen Helfer entfernen, falls der Nachweis gelingt.

## Vorschlag für #154 und Milestone 4

**Abnahme von #712 ausstehend.** Dieser PR bereitet die Beschreibungen vor. Die direkte Übernahme in #154 und die betroffenen Einzelissues sowie deren abschließende Abnahme liegen bei Jan.

**Leseschlüssel.** 38 Pakete ergeben 41 Schritte. #713 trennt ADR und Umsetzung, #694 trennt Interviews und Pilot, #692 trennt Kalkulation und Preisfreigabe. Die Spalte „Kriterien“ bewertet jede Checkbox in der Reihenfolge des am 25.12.2026 gelesenen Issue-Textes, einschließlich nachträglicher Abschnitte. Bei #691 entfällt beispielsweise das fünfte Kriterium, der separate Self-hosted-Vertrag. Ein Strich bedeutet, dass der Auftrag keine Checkboxen enthielt. Dann gilt der Paketstatus für den beschriebenen Umfang.

- **U** umgesetzt, **T** teilweise umgesetzt, **O** offen, **E** entfallen, **N** nicht verifiziert. Bei gemischtem Umfang gilt T für einen konkret vorhandenen Teil. Bei externen Nachweisen steht N, solange keine belastbare Freigabe vorliegt. Tests in solchen Zeilen belegen ausschließlich die genannte Produktfunktion. Eine Rechtsprüfung, Marktvalidierung oder Versicherungsbestätigung lässt sich daraus nicht ableiten.
- **T** in der Spalte „Parallel“ steht für Technik, **B** für Betrieb, **R** für Recht und kaufmännische Arbeit, **M** für Markt und Produkt. Unabhängige Arbeiten dürfen parallel geplant werden. Der konkrete Auftrag führt ausschließlich Nr. 1 → 2 → 3 aus. Zwischen den drei PRs müssen jeweils Review des aktuellen Stands, der Merge durch Jan und grüne Main-CI liegen.
- **P0** bezeichnet notwendige Ergebnisse. Bei **P1** müssen nur gesetzlich, betrieblich oder vertraglich erforderliche Teile vorliegen. Die Vorgänger 15, 16 und 17 bezeichnen jeweils nur die Mindestregeln zu Aufbewahrung, Notfall und angebotenen Tarifen. Vollautomatisierung und Erweiterungen folgen später. Für #340, #636, #649 und #799 sind die Prioritäten Vorschläge. #758 bleibt P2.
- **PT** sind geschätzte restliche Personentage zu acht Stunden einschließlich fachnaher Tests. Die Untergrenze unterstellt Wiederverwendung und einen Anbieter, die Obergrenze zusätzliche Integrations- und Korrekturschleifen. Beratung, Wartezeit, externer Pilotzeitraum und ungeplante Datenbereinigung sind nicht eingerechnet. Bei externen Aufgaben zählt nur der eigene Anteil. Die Spannen sind Planungshilfen und keine gemessenen Geschwindigkeiten.

**Vorgänger** beziehen sich auf das Ergebnis der nummerierten Etappe, nicht auf den Abschluss eines ganzen GitHub-Issues. So braucht die manuelle Pilotanlage einen freigegebenen Vertragsentwurf. Die abschließende Echtdatenfreigabe prüft später die gebaute Verarbeitung. Ebenso benötigt das Betreiberportal zunächst die Schnittstelle für Freischaltungen, der vollständige Zahlungsnachweis folgt mit Nr. 20.

### Analyse, Entscheidungen und frühe Zuarbeit

| Nr. | Paket | Prio · Ist | Kriterien | PT | Muss vorher fertig sein | Parallel · Blocker | Beleg und Abnahme |
| ---: | --- | --- | --- | ---: | --- | --- | --- |
| 1 | [#712 Bestandsaufnahme](https://github.com/Camptower/camptower/issues/712) | P0 · teilweise | U U U U T U U U U T O | 1–2 | – | T · Abnahme und Übernahme durch Jan | Diese Analyse, `tests/TEST_MAP.md` und der dokumentierte Main-Lauf. #154 erhält die freigegebene Reihenfolge, Messgrenzen bleiben erkennbar. |
| 2 | [#669 Bereinigung](https://github.com/Camptower/camptower/issues/669) | P0 · teilweise | T T O O O O O O O | 5–12 | 1 | T · dynamische Nutzer und offene Updates | Siehe Bereinigungsplan, `models.py`, `test_family_billing.py`. Zuordnung jeder entfernten Wiederholung, gleiche Assertions und vergleichbare Messung vor und nach dem Eingriff. |
| 3 | [#713 ADR und Planung](https://github.com/Camptower/camptower/issues/713) | P0 · offen | O O O O O O | 3–6 | 2 | T · Betriebsbudget, Schutzbedarf | Globale Camp-Regel in `models.py`, `test_kiosk_access.py`. Drei DB-Varianten, Kontext, Migration, Negativ- und Lastplan sowie finale Reihenfolge abnehmen. Nr. 10 liefert frühe Hinweise. Der vollständige Nachweis folgt ab Nr. 11. |
| 4 | [#722 Governance](https://github.com/Camptower/camptower/issues/722) | P0 · teilweise | T T T T T U | 2–4 | – | B · Zuständigkeiten | `AGENTS.md`, `CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `test_actions_workflows.py`. Prüfumfang pro Änderungsart, CLA, Review, Datenschutz, Rückfall und Nachweise im Template abgleichen. |
| 5 | [#710 Produktgrenze](https://github.com/Camptower/camptower/issues/710) | P1 · teilweise | U T T T | 1–2 | – | M · Angebotsfreigabe | #154, `feature_controls.py`, `test_camp_feature_controls.py`. Umfang für 1.0 nur begründet erweitern. Website und Handbuch grenzen Campkern gegen Vereinsbuchhaltung, Zahlungsdienst und optionale Erweiterungen ab. |
| 6 | [#691 Nutzungsrechte](https://github.com/Camptower/camptower/issues/691) | P0 · nicht verifiziert | N N T T E O | 3–8 | – | R · Rechtsberatung und Rechtekette | `LICENSE.md`, `CLA.md`, `COMMERCIAL-LICENSING.md`. `test_release_integrity.py` prüft Artefakte. Historische Rechte, Beiträge und Hinweise je Distribution fachkundig klären. Neuer Self-hosted-Vertrag entfällt zum Start. |
| 7 | [#695 Anwendbares Recht](https://github.com/Camptower/camptower/issues/695) | P0 · nicht verifiziert | N N N N N | 4–8 | – | R · Rechts- und Steuerprüfung | `SECURITY.md`, `legal_views.py`, `test_legal_pages.py`. Datiertes Kataster zu CRA, Data Act, AO/KassenSichV, GoBD und Datenschutz mit Quellen, Fristen, Verantwortlichen und Maßnahmen für das konkrete Angebot. |
| 8 | [#692 Preismodell](https://github.com/Camptower/camptower/issues/692) | P0 · nicht verifiziert | N N N N | 4–8 | – | M · Kosten- und Mengenannahmen | `services.py`, `test_price_rules.py` behandeln Lagerpreise. Vollkosten, saisonale Spitzen, Tarifmix, Sensitivität, Liquidität und Deckungsbeitrag der drei SaaS-Tarife rechnen. Preisfreigabe nach Pilot. |
| 9 | [#694 Interviews und Pilotdesign](https://github.com/Camptower/camptower/issues/694) | P0 · nicht verifiziert | N N N N | 2–4 | – | M · unabhängige Stichprobe | `e2e/fliegerlager.spec.js` liefert Szenarien. Interviewleitfaden, Organisationsarten, Vergleichsangebote, Zielwerte, Einwilligung und Auswertungsmethode vorab festhalten. |
| 10 | [#703 Schutzbedarf und Kontrollen](https://github.com/Camptower/camptower/issues/703) | P0 · teilweise | T T T O | 4–8 | 1 | T/B · Datenflüsse und Rollen | `kiosk_security.py`, `receipt_storage.py`, `test_kiosk_pin_limits.py`, `test_upload_storage_hardening.py`. Schutzgüter, Vertrauensgrenzen, Verantwortliche, Registrierungs- und Demolimits, Maßnahmen sowie unabhängigen Prüfumfang festlegen. Wirksamkeit vor Pilot belegen. |

### Technische Umsetzung nach getrenntem Auftrag

| Nr. | Paket | Prio · Ist | Kriterien | PT | Muss vorher fertig sein | Parallel · Blocker | Beleg und Abnahme |
| ---: | --- | --- | --- | ---: | --- | --- | --- |
| 11 | [#713 Isolationsfundament](https://github.com/Camptower/camptower/issues/713) | P0 · offen | siehe Nr. 3 | 15–30 | 3, 10 | T · separater Implementierungsauftrag | `models.py`, `permissions.py`, `test_security_concurrency.py`. Für Kriterien 2–6 fehlenden Kontext sperren, zwei Vereine samt Jobs, Suche, Dateien, Cache, Restore und Löschung trennen. Constraints und Abfragepläne unter Last belegen. |
| 12 | [#714 Identitäten und Rechte](https://github.com/Camptower/camptower/issues/714) | P0 · teilweise | T T T T | 8–16 | 11 | T · Rollenverantwortung | `auth.py`, `roles.py`, `test_permissions.py`, `test_passkeys.py`, `test_account_recovery.py`. Rollenmatrix bis Sorgeberechtigte, privilegierte MFA, Einladung, Widerruf, Gerätewechsel und zeitlich begrenzten Supportzugriff mit Audit prüfen. |
| 13 | [#715 SaaS-Betrieb](https://github.com/Camptower/camptower/issues/715) | P0 · teilweise | T T N O T | 10–20 | 3, 10 | B · Standort und Kapazitätsbudget | `docker-compose.yml`, `src/config/settings.py`, `test_compose_configuration.py`, `test_deployment_updates.py`. Netze, Umgebungen und Secrets trennen. Externe Alarme, Mail/DNS, datensparsame Metriken, Restore, Cloud-Auslöser und Kapazität belegen. Lastabnahme mit Nr. 11. |
| 14 | [#705 Release und Meldungen](https://github.com/Camptower/camptower/issues/705) | P0 · teilweise | T T T T T | 4–9 | 4, 7 | B · Supportfristen, Verantwortliche | `SECURITY.md`, `docs/release-security.md`, `test_security_release_governance.py`, `test_sbom.py`. #809 und Rulesets nutzen. Meldepflichten, Supportfenster, Integrität, Ausnahmen und geübten Update-/Rollbackweg dokumentieren. |
| 15 | [#696 Lebenszyklus und Grenzen](https://github.com/Camptower/camptower/issues/696) | P1 · teilweise | T O T O | 4–9 | 7, 11 | T/R · Speicher- und Aufbewahrungskosten | `retention.py`, `runtime_limits.py`, `test_data_retention_gdpr.py`, `test_receipt_quota.py`. Fristen nach Zweck, Legal Holds, Vorwarnung, Export, Quoten und idempotente Löschung auch für Backups prüfen. Kein verstecktes Camp-Limit. |
| 16 | [#698 Vertretung und Exit](https://github.com/Camptower/camptower/issues/698) | P1 · teilweise | N T O O | 4–8 | 13 | B · Vertretung und Offsite-Ziel | `daily_settlement_backups.py`, `test_db_transport_backup_hardening.py`. Ausfallfolgen, RTO/RPO vorab liefern. Strom-, Netz- und Betreiberausfall, Vertretung, Kommunikation und Export bei Aufgabe durchspielen. |
| 17 | [#697 Tarifregeln](https://github.com/Camptower/camptower/issues/697) | P1 · teilweise | O T T O | 3–7 | 7, 8 | R/M · Vertragsentscheidung | #154 und Website #21 beschreiben Grenzen. `test_credit_payout.py` prüft Vereinsgeld. Storno, Verschiebung, Teilnehmertage, Erstattung, Ausfall, Tarifwechsel und Verlängerung als Fallmatrix beschließen. Technische Abnahme in Nr. 20. |
| 18 | [#701 Betreiberportal](https://github.com/Camptower/camptower/issues/701) | P0 · teilweise | O T O O | 6–12 | 12 | T · minimaler Datenumfang | `operator_views.py`, `test_operator_policy.py` betreffen die Installation. Getrennte Betreiberrollen, MFA und Audit für Status, Freigabe auf Rechnung, Sperre, Korrektur und Export prüfen. Keine allgemeine Einsicht in Teilnehmerdaten. |
| 19 | [#702 Kundenaufnahme](https://github.com/Camptower/camptower/issues/702) | P0 · teilweise | T O T T | 8–15 | 6, 7, 18 | T/R · Vertrags- und AVV-Entwurf | `views.py`, `test_setup_flow.py`, `test_kiosk.py`, `test_seed_staging_demo.py`. Interessent, manuell provisionierter Pilot und Teilnehmer getrennt testen. Vertretungsrecht, versionierte Zustimmung, Wiederholung, Rücknahme, rein synthetische Demo und reguläres Onboarding abnehmen. |
| 20 | [#704 Lizenz und Zahlung](https://github.com/Camptower/camptower/issues/704) | P0 · offen | O O O O O | 10–20 | 17, 19 | T/M · Zahlungsanbieter und Sandbox | `Payment` in `models.py`, `test_payment_audit.py` betreffen den Verein. Drei Tarife, Preisstand, getrennte Zustände, idempotente signierte Ereignisse, Rechnung, Erstattung und Zeitgrenzen im unten beschriebenen Lizenztest abnehmen. |
| 21 | [#718 Finanzintegrität](https://github.com/Camptower/camptower/issues/718) | P0 · teilweise | T T T T U | 5–10 | 11, 12 | T · fachliche Abstimmung | `services.py`, `test_settlement_runs.py`, `test_finance_export.py`, `test_security_concurrency.py`. Rundung, parallele Buchung, Teilzahlung, Wiederholung, Storno, Guthaben und historische Exporte centgenau abstimmen. Lizenzbuchungen bleiben getrennt. |
| 22 | [#693 Notbetrieb](https://github.com/Camptower/camptower/issues/693) | P0 · teilweise | T O O O | 4–10 | 16, 20, 21 | B/T · Entscheidung zum Ersatzverfahren | `src/templates/billing/service_worker.js`, `e2e/pwa.spec.js`. Minimalen manuellen oder technischen Ersatz bei Ausfall, Geräteverlust, Ablauf und Wiederanlauf einschließlich Buchungsabgleich erproben. Synchronisation nur für zugesagte Offline-Schreibzugriffe. |
| 23 | [#716 Datenschutzfreigabe](https://github.com/Camptower/camptower/issues/716) | P0 · teilweise | N N T N N | 6–12 | 7, 10, 12, 13, 15, 19 | R/B · Fachprüfung, Anbieter und Region | `consent_uploads.py`, `retention.py`, `test_consent_retention.py`. Verzeichnis, TOMs, AVV, Unterauftragnehmer, Transfers, Minderjährige, Art. 9, DSFA, Auskunft, Löschung und Vorfälle prüfen. Freigabe vor externen Echtdaten protokollieren. |
| 24 | [#719 Bestandsmigration](https://github.com/Camptower/camptower/issues/719) | P0 · offen | N O O N O | 8–16 | 6, 15, 16, 20, 21 | T/B · Zuordnung und Rückfall | `src/billing/migrations/`, `test_migrations.py`, `test_persistence_migration.py`. Synthetischer Trockenlauf mit Vorher-/Nachher-Abgleich, Rollen, Salden, Dokumenten, Wiederanlauf und Rollback. Reale Umstellung nur nach Nr. 23, Vereinsfreigabe und Wartungsfenster. |
| 25 | [#706 Handbücher](https://github.com/Camptower/camptower/issues/706) | P0 · teilweise | T T T N | 4–8 | 14, 19, 20, 22 | B/M · stabile Abläufe | `docs/operations.html`, `deploy/README.md`, `test_local_test_script.py`. Versionierte Betreiber-, Vereins- und Kioskanleitung mit Fehlern, Ablauf, Export und Notfall. Selbstbedienung im Pilot nachweisen. |

### Pilot, Preisentscheidung und Freigabe

| Nr. | Paket | Prio · Ist | Kriterien | PT | Muss vorher fertig sein | Parallel · Blocker | Beleg und Abnahme |
| ---: | --- | --- | --- | ---: | --- | --- | --- |
| 26 | [#694 Externer Pilot](https://github.com/Camptower/camptower/issues/694) | P0 · nicht verifiziert | siehe Nr. 9 | 3–6 | 9, 11, 12, 13, 18, 20, 21, 22, 23, 25 | M · individuelle Freigaben | `e2e/admin_meal_overview.spec.js`, `e2e/kjfp_export.spec.js`. Vollständigen Zyklus mit Einrichtung, Wiederbuchung, Kosten, Supportzeit und Zahlungsbereitschaft auswerten. Vorher nur synthetische Proben. |
| 27 | [#692 Preisentscheidung](https://github.com/Camptower/camptower/issues/692) | P0 · nicht verifiziert | siehe Nr. 8 | 1–3 | 8, 26 | M · Stichprobengüte | #21 und #694 gegen das Rechenmodell prüfen. Preis je Tarif und Abgleichsregel freigeben, sonst Angebot zurückstellen. Keine Produktionspreise aus `test_price_rules.py` übernehmen. |
| 28 | [#717 Kaufmännische Freigabe](https://github.com/Camptower/camptower/issues/717) | P0 · nicht verifiziert | N N N N N | 3–7 | 6, 7, 20, 23, 27 | R · Beratung und Deckung | `legal_views.py`, `test_legal_pages.py` belegen nur die Darstellung. Rechtsform, Nebentätigkeit, Gewerbe, Steuer, Konto, Buchhaltung, Haftpflicht, ggf. Cyberdeckung und E-Rechnung privat nachweisen. Früh erforderliche Pflichten vor dem betreffenden Vorgang klären. |
| 29 | [#720 Go/No-go](https://github.com/Camptower/camptower/issues/720) | P0 · teilweise | T O T N O T | 8–15 | 4, 10, 14, 24, 26, 28 | T/B/R/M · alle Mindestnachweise | `tests/TEST_MAP.md`, `.github/workflows/ci.yml`, `test_actions_workflows.py`. Abnahmematrix je Version mit Verantwortlichen, Umgebung, Daten, Soll/Ist und Beleg. Pilot, Isolation, Last, Barrierefreiheit, Recht, Website und Rückfall abzeichnen. Stufen und Stoppkriterien festhalten. |

### Optionen und nachgelagerte Pakete

| Nr. | Paket | Prio · Ist | Kriterien | PT | Muss vorher fertig sein | Parallel · Blocker | Beleg und Abnahme |
| ---: | --- | --- | --- | ---: | --- | --- | --- |
| 30 | [#699 Markenprüfung](https://github.com/Camptower/camptower/issues/699) | P1 · nicht verifiziert | N N N N | 1–3 | – | R/M · Registerauskünfte | #688, `pwa_views.py` und `test_pwa.py` zeigen Produktnamen. Klassen, Gebiete, ähnliche Namen und Rechte am Logo prüfen. Wesentliche Konflikte vor Vermarktung klären, Anmeldung gesondert entscheiden. |
| 31 | [#721 Branding und Domains](https://github.com/Camptower/camptower/issues/721) | P1 · offen | O O O O | 6–12 | 12, 13, 19 | T/B · zugesagte Domains | `src/config/settings.py`, `test_canonical_origin.py` und `e2e/contrast_mode.spec.js` betreffen die Basis. Standarddomain vor Pilot absichern. Bei Zusage Besitz, TLS-Erneuerung, Entfernung, Cookies, Links, Kontrast, Vorschau und Rücksetzen prüfen. |
| 32 | [#636 Mailbetrieb](https://github.com/Camptower/camptower/issues/636) | P1 · nicht verifiziert | – | 1–4 | – | B · Ziel unklar | #636 liefert keinen prüfbaren Auftrag. `email_delivery.py`, `cloudflare_email.py`, `test_email_delivery.py`, `test_cloudflare_email.py` belegen Zustellungskomponenten. Ziel klären, Fehleralarm und erneute Zustellung im Mindestbetrieb prüfen. |
| 33 | [#708 Status und Kommunikation](https://github.com/Camptower/camptower/issues/708) | P1 · offen | O O O O | 2–5 | 16, 22 | B · unabhängiger Kanal | `email_delivery.py`, `test_email_delivery.py` belegen die Outbox. Meldewege bei Primärausfall erproben, Wartungs- und Abschlussmeldung ohne Kundendetails prüfen. Eigene Statusseite nach Bedarf. |
| 34 | [#340 Review-Instanzen](https://github.com/Camptower/camptower/issues/340) | P1 · offen | – | 2–5 | 4 | B · Hosting und Löschfrist | `.github/workflows/docker.yml`, `test_deployment_agent.py` belegen Images und Deploymenthilfe. Isolierte Instanz je PR mit synthetischen Daten, Zugriffsschutz und automatischem Abbau erst bei Bedarf nachweisen. |
| 35 | [#649 Stripe-Alternative](https://github.com/Camptower/camptower/issues/649) | P1 · nicht verifiziert | – | 3–8 | 7 | M/T · Zahlungszweck unklar | `models.py`, `test_payment_audit.py` belegen Vereinszahlungen. Zweck und Vertragspartner vorab klären. Nur bei Beauftragung Sandbox-Abgleich von Zahlung, Wiederholung, Korrektur und Erstattung. Kein Vorgänger von #704. |
| 36 | [#707 Kundenimport](https://github.com/Camptower/camptower/issues/707) | P1 · teilweise | T T T T | 4–9 | 15, 19 | T · Datenquellen im Pilot | `importers.py`, `test_importers.py`, `test_spreadsheet_security.py`. Teilnehmerimport ausbauen, falls nötig. Zuordnung, Dubletten, Fehler, Rücknahme, Löschung temporärer Daten und Exportrücklauf je Organisation prüfen. |
| 37 | [#709 Kennzahlen](https://github.com/Camptower/camptower/issues/709) | P1 · offen | O O O N | 3–6 | 18, 26 | M/B · Datengrundlage | `camp_dashboard.py`, `test_camp_dashboard.py` betreffen ein Lager. Formeln, Zeiträume, fehlende Werte und aggregierte Kosten, Conversion, Einrichtung, Verfügbarkeit und Support datensparsam belegen. |
| 38 | [#700 Vertrieb](https://github.com/Camptower/camptower/issues/700) | P1 · nicht verifiziert | N N N N N N N N | 3–6 | 26, 27 | M · Beschaffungsrollen | `kjfp_export.py`, `test_kjfp_export.py` belegen den Export. Segmente, Konkurrenz, Akquise und Wiederbuchung prüfen. Synthetische Vorführung bei zwei Vereinen und Geschäftsstelle auswerten, Interessenkonflikte und Entscheidung zu #758 festhalten. |
| 39 | [#711 Tink](https://github.com/Camptower/camptower/issues/711) | P1 · offen | N O O O O O | 8–18 | 7, 12, 21, 23 | T/R · Anbieter, Kosten, PSD2/ZAG | `models.py`, `test_payment_audit.py` belegen interne Zahlungen. Erst nach Freigabe rein lesenden Sandbox-Abgleich mit Widerruf, Ausfall, Dubletten, manueller Zuordnung und getrennter Alternative testen. |
| 40 | [#758 Verbandslizenz](https://github.com/Camptower/camptower/issues/758) | P2 · offen | O O O O T O | 8–15 | 20, 38 | M/T · Bedarf und Vorlagenvertrag | `kjfp_export.py`, `e2e/kjfp_export.spec.js`. Zwei Vereine und ein Verband, kein Datenzugriff durch Kostenübernahme. Kontingent, Austritt, Doppelabrechnung und reproduzierbare Förderjahre prüfen. |
| 41 | [#799 REST und MCP](https://github.com/Camptower/camptower/issues/799) | P2 · offen | – | 8–16 | 11, 12 | T · validierter Bedarf | `urls.py`, `permissions.py`, `test_permissions.py` belegen Webrouten und Rollen. Beide optionalen Schnittstellen standardmäßig aus, lesend und aggregiert. Schlüssel begrenzen, widerrufen und Rechteentzug samt Audit prüfen. |

### Kritischer Pfad und Übergaben

Die 41 Nummern bilden eine topologische Reihenfolge. Beim Abgleich der 85 Vorgängerbeziehungen gegen die Tabelle zeigte jede Kante auf eine vorhandene kleinere Nummer. Damit gibt es weder Zyklen noch fehlende Vorgänger. Die 172 Checkboxen der 34 Pakete mit Checklisten sind je einmal zugeordnet. Die beiden jüngeren Pakete #758 und #799 gehören trotz ihrer späteren Umsetzung zum Bestand.

Bei Addition der jeweiligen Intervallmitten entlang des längsten Vorgängerpfads bis Nr. 29 ergibt sich **1 → 2 → 3 → 11 → 12 → 18 → 19 → 20 → 22 → 25 → 26 → 27 → 28 → 29**. Die Spannen entlang dieser Kette summieren sich auf 79–162 PT. Das Modell nimmt verfügbare Parallelkapazität an. Die Summe für Nr. 1–29 einschließlich der dort aufgeführten P1-Arbeit beträgt 143–295 PT. Bei beispielhaft zwei eigenen PT je Woche teilen sich Technik und Betrieb dieselbe Kapazität. Fachprüfung, Lieferanten, Pilotfenster und zusätzliche vertragliche Pflichten können den Engpass verschieben. Nach #669 und der ADR neu schätzen. Es gibt keinen zugesagten Termin.

**Frühe Inputs.** #703 liefert vor der ADR die Schutzgüter und Grenzen aus dieser Analyse, #696 Datenklassen, #698 Wiederanlaufziele und #701/#702/#704 die benötigten Produktabläufe. Ihre fertigen Implementierungen sind keine Voraussetzungen der ADR. Nr. 10 schließt die konkreten Maßnahmen für die Umsetzung ab. #710/#722 begrenzen neue Anforderungen auf belegten Nutzen, Verpflichtung oder relevantes Betriebsrisiko mit Aufwand und Folgen. #705 und #720 definieren Nachweisform und Abnahmematrix früh. Nur die Schlussprüfung findet am Ende statt.

**Vor dem Pilot.** Synthetische Demo ohne produktive Buchungen und ohne Freischaltung durch Kopie, Datums- oder Rollenwechsel. Individuelle Pilotvereinbarung und manuelle Anlage durch den Betreiber. Vor externen Echtdaten müssen #716, eine dokumentierte unabhängige Sicherheitsbewertung, Isolation und Last mit zwei Vereinen, Restore/Rollback, Notbetrieb sowie sichere Standarddomain, Mail und Notfallkontakt belegt sein. Mindestteile aus Nr. 31–33 sind in Nr. 13, 19 und 22 zu prüfen. Zusätzliche Domains erst nach Eigentums- und TLS-Nachweis anbieten. Zielvorschläge aus #694 (20 Interviews, 5–10 Piloten, drei Organisationsarten, mindestens fünf belastbare Kaufinteressen) sind Hypothesen. Einrichtung ohne Hilfe, Supportminuten und Wiederbuchungsabsicht mit Nenner und Methode ausweisen. E-Mail und Dokumentation sind regulär vorgesehen, Telefon nur im Pilot.

**Lizenztest für Nr. 20.** Kostenlose Vorbereitung, begrenzte Voranmeldung und administrative Nachbereitung separat prüfen. Produktive Teilnehmeraktionen erfordern Campzeit und Freischaltung. Veranstaltungspauschale und Teilnehmertage grundsätzlich vorausbezahlen, nachträgliche Rechnung nur nach autorisierter Ausnahme. Jahreslizenz je rechtlich eigenständigem Verein einschließlich unselbstständiger Abteilungen, unbegrenzt viele Camps, keine Funktionssperren je Tarif. Planung außerhalb der Laufzeit und bevorstehendes Ende müssen Warnungen auslösen. Bei tatsächlichem Ablauf auch mitten im Camp Kiosk und Teilnehmerbuchungen sofort sperren. Zahlungsstörung getrennt behandeln. Europe/Berlin, Sommerzeitwechsel, Neustart, laufende Session, Jobs, direkte Aufrufe, manuelle und automatische Verlängerung sowie erneute Freischaltung prüfen. Korrektur, Abrechnung, Historie und Export innerhalb der Aufbewahrungsregeln erhalten. Kein automatisches Löschen.

**Vor dem Bezahlstart.** #720 bündelt die Einzelnachweise, ohne die Tests zu duplizieren. Kritische oder hohe launchrelevante Sicherheits- und Integritätsmängel, unklare rechtliche Pflichten, ungeklärte wesentliche Namenskonflikte, fehlende Betriebs- oder Preisfreigabe bedeuten No-go. Nr. 30 früh beginnen. Bei einem Ausfall während der stufenweisen Öffnung Neuaufnahmen stoppen, aktive Camps schützen und den geübten Rückfallweg nutzen. Die sichere Probe aus Nr. 24 ist vom realen Umschalttermin getrennt.

### Textvorschlag zur Übernahme durch Jan

> #154 bleibt das zentrale Tracking für den SaaS-Start. Die nummerierte Reihenfolge aus #712 ersetzt den veralteten PR-Stand und die festen Monatsannahmen. #669 folgt nach Abnahme der Analyse, #713 entscheidet danach ausschließlich die Architektur. Die Isolationsimplementierung wird separat beauftragt. Frühe Zuarbeit und Freigaben gelten gemäß Tabelle. Kein einzelner PR schließt #154.

Für #669 die Verweise auf #713/#714/#718 als zu schützende Verträge markieren. Für #713 die Gegenverweise auf #701/#702/#704 als Anforderungen führen. In #691/#692/#695/#702/#704/#705/#706/#715/#716/#720 den neuen Self-hosted-Vertrieb aus der Erstfreigabe herausnehmen, bestehende Rechte und Betriebswege erhalten. #694 vor und nach Pilot, #692 vor und nach Preisvalidierung unterscheiden. #719 als gesonderte Umstellung führen. In #722 den aktuellen Stand von SECURITY, GEMINI und Rulesets übernehmen. #713 soll nach dem Cleanup die Planung in die finale Roadmap überführen und die vorläufige Reihenfolge hier durch einen Verweis ersetzen. Die Issue-Texte selbst wurden nicht geändert.
