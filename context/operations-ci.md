# Betrieb und CI

**Geprüft:** 22.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/4b83484469dab30d0d33eef21ccfdb0191d27e4d) sowie Branch-Änderungen (`chore/705-release-security-management`). Code, Workflows, GitHub-Rulesets und vorhandene Testassertionen geprüft.

- **Betriebsaufgabe:** [Betrieb und Admin-Abläufe](../docs/operations.html) ist der Einstieg für Start, Konfiguration, Backup und Wiederherstellung. Prüfe bei Änderungen die betroffenen Befehle und die im jeweiligen Checkout geltende [AGENTS.md](../AGENTS.md). Keine Produktionszugänge oder realen Daten für lokale Tests verwenden.
- **Staging-Demo** über [den manuellen Einmalaufruf](../docs/staging-demo.md). Der [Befehl](../src/billing/management/commands/seed_staging_demo.py) setzt die separate Ersteinrichtung voraus. Die [optionale Erweiterung](../src/billing/management/commands/extend_staging_demo.py) benötigt die ursprüngliche Datenbank und eine separate Freigabe. [Erweiterungstests](../tests/test_extend_staging_demo.py) prüfen die Herkunft pro Lager, den Schutz manueller Buchungen, den Kiosk-Storno und die Winterabrechnung. Die [Guard- und Datentests](../tests/test_seed_staging_demo.py) laufen in SQLite und im PostgreSQL-16-Job mit Originalmigrationen.
- **Welche Tests?** Die [Test-Landkarte](../tests/TEST_MAP.md) ordnet Fachbereiche den Testdateien zu. Bei einer Fachänderung zuerst die betroffenen Rollen und Fehlerfälle testen, bei UI-Änderungen den konkreten Browserpfad. Historische Bestandszahlen in der Landkarte nicht als heutiges CI-Ergebnis ausgeben.
- **Lokal testen** mit [`npm run test:local`](../tests/README.md#lokal-ausführen). Mit Standardeinstellungen, ohne konfigurierte Datenbank und ohne `.env` kann der serielle Migrationslauf neben den regulären Tests laufen. Bei ausreichender CPU-Kapazität starten auch die Browser gleichzeitig. [Playwright](../tests/e2e/README.md#server-und-daten) kopiert ein leeres migriertes Schema je Server. Der [Runner-Test](../tests/test_local_test_script.py) prüft beide Abläufe und den Fehlerfall, der [Fixture-Test](../tests/test_e2e_fixture_contract.py) die Trennung der Datenbanken.
- **Chromium in Pull Requests** verteilt alle Fälle auf [zwei isolierte Jobs](../.github/workflows/README.md#playwright-laufzeit). Bei der Fehleranalyse die Shard-Nummer im Job- und Artefaktnamen beachten. Auf `main` bleibt es bei einem vollständigen Job je Browser.
- **Welche CI-Stufe?** [.github/workflows/ci.yml](../.github/workflows/ci.yml) ist die Quelle für Ausführung und Bedingungen. Python läuft parallel, Migrationstests separat. Bei PRs ist Chromium die volle UI-Basis, Firefox und WebKit prüfen markierte `@cross-browser`-Fälle. Prüfe bei einer Diagnose PR oder Branch, Ereignis, Revision und den konkreten Schritt; ein erfolgreicher Teillauf ist kein Nachweis der Gesamtprüfung.
- **PR-Titel** prüft [PR Title Check](../.github/workflows/pr-title.yml) lesend über die API. Die [Daybreak-Korrektur](../.github/workflows/daybreak-title.yml) läuft getrennt aus dem Standardbranch. [Offline-Tests](../tests/test_daybreak_pr_title.py) prüfen die Zuordnung über App, Head und Patch-ID sowie die unveränderte Pflichtprüfung.
- **Container-SBOMs:** [SBOM-Betriebsdokumentation](../docs/sbom.md), [scripts/sbom.py](../scripts/sbom.py) und [tests/test_sbom.py](../tests/test_sbom.py). `docker.yml` (`docker-test` per OCI-Probe, `docker-publish` per BuildKit `sbom: true` + Registry-Check vor finalen `<sha>`/`staging-<sha>`-Tags und Digest-gepinnter `:latest`-Promotion) und `release.yml` (Registry-Check + Artefakt-Upload vor Digest-gepinnter `:prod`-Promotion) erzeugen und prüfen exakte SPDX-2.3-SBOMs inkl. vollständiger OCI-Digest-Kette, in-toto-Subject-Prüfung, Plattform-Config-Labels und PEP-440-Constraints.
- **Optionales Staging:** [Ablauf und Statuscodes](../.github/workflows/README.md#optionales-staging-nach-der-main-promotion) und [Staging-Tests](../scripts/ci/test_deploy_staging.py). Nach erfolgreicher Main-Promotion prüft `deploy-staging` den vollständigen `Tests`-Versuch, Trivy und den vertrauenswürdigen ZAP-Job für denselben Main-Push. Der [Revisionscheck](../docker/check-image-revision.sh) vergleicht die im Image gespeicherte Revision mit `APP_REVISION` ([Tests](../scripts/ci/test_image_revision.py)). Nur der bestätigte App-Digest darf an den Deploy Hook gehen.
- **Security Disclosure & Release-Sicherheit (`#705`):** [SECURITY.md](../SECURITY.md), [docs/release-security.md](../docs/release-security.md) und [tests/test_security_release_governance.py](../tests/test_security_release_governance.py). Definiert privaten Meldeweg (GitHub Private Vulnerability Reporting), CRA-Abgrenzung (`#695`), Release-Kanäle (SaaS vs. Self-hosted), Update-/Rollback-Runbook, verifizierten GitHub-Ruleset-/Environment-Stand, Ausnahmenregister (Trivy, 9 ZAP-Regeln, `SEC-004`/`SEC-005`) und Kompatibilitätsmatrix. `security.yml` läuft ohne `paths-ignore` mit Job-Level `timeout-minutes: 15` und `permissions: contents: read`.

Die [Betreiberkonfiguration](../docs/runtime-settings.md) dokumentiert die neun Compose-Pflichtwerte, HTTPS-Ableitung, explizite Proxy-Grenzen, die Portainer-Abhängigkeit und den Umstieg auf gespeicherte Ressourcenlimits. [Starttests](../tests/test_canonical_origin.py) und [Compose-Tests](../tests/test_compose_configuration.py) prüfen die Übergabe.

Die [Laufzeitoptionen](../docs/runtime-settings.md#was-sich-im-betreiberbereich-ändern-lässt)
haben ab Migration 0108 Vorrang je gespeichertem Bereich. Vor einem Neustart
externe Schlüssel und erlaubte Dienste für App und Worker gemeinsam prüfen.
[Worker-Tests](../tests/test_operator_push_worker.py) decken Schlafintervalle
und die Wiederaufnahme nach Deaktivierung ab.

Die [erweiterten Updater-Einstellungen](../docs/runtime-settings.md#updates-und-sicherungen--erweitert)
gehören zum bestehenden Update-Bereich. [Django](../src/billing/updater_settings.py)
prüft HTTPS, aktive Superuser und Passwort. Der isolierte Dienst speichert
[validierte Abweichungen](../src/config/updater_policy.py) für den Neustart.
[Rechte](../tests/test_updater_settings.py), [Agent-HTTP](../tests/test_updater_policy.py)
und [Persistenz](../tests/test_updater_persistence.py) getrennt prüfen.
Migration 0110 ergänzt die Auswahl eines extern freigegebenen Push-Dienstes.
[Migration 0111](../src/billing/migrations/0111_merge_login_email_and_settings.py)
führt diese Kette mit der Anmelde-E-Mail zusammen. Die
[Migrationstests](../tests/test_migrations.py) prüfen beide Upgrade-Pfade.
Die [Kontotests](../tests/test_login_email_change.py) prüfen auch eine
Deaktivierung von Passkeys zwischen Bestätigung und Einlösen.

Für den [Updater-Neustart](../deployment_agent.py) prüft Django zusätzlich
das fünf Minuten gültige, an Konto und Revision gebundene Ticket sowie die
Bestätigung. Der Agent prüft Revision, ausstehende Werte und Betriebssperren.
HTTP 202 bestätigt die Annahme. Erst nach einem neuen Statusabruf stehen
die wirksamen Werte fest. Ältere Updater erfordern einen manuellen Neustart.
Die [Bildnachweise](../docs/design/stitch-review/limits-812/README.md#kontrollierter-updater-neustart)
zeigen Entwürfe und Browserprüfung.

[Migration 0112](../src/billing/migrations/0112_merge_tariffs_and_settings.py)
verbindet den Tarifmodus aus `0110_camp_tariff_mode` mit dem Stand
`0111_merge_login_email_and_settings`. Sie verändert keine Tabellen oder
Daten. Die [Upgrade-Tests](../tests/test_migrations.py) prüfen die
Tarifzuordnung, Kostenstelle, Anmelde-E-Mail und gespeicherten Einstellungen
bei einem Upgrade aus beiden Richtungen.

[Migration 0113](../src/billing/migrations/0113_merge_email_provider_and_settings.py)
verbindet die E-Mail-Provider-Migration 0109 mit dem Tarif- und Einstellungszweig
0112 ohne erneute Schemaoperationen. [Regressionstests](../tests/test_email_provider_migrations.py)
prüfen einen gemeinsamen Billing-Endknoten und beide Upgrade-Pfade mit bestehenden Mail-Konfigurationen.

## Tarifbeispiele in der lokalen Testinstanz

[Start der Testinstanz](../scripts/start-testinstanz.sh) setzt `CAMPTOWER_LOCAL_TEST_INSTANCE=1` und ruft `seed_local_test_db --consent-demo --visual-demo --realistic-demo --active-today` auf. Für die Tarifbeispiele sind SQLite, DEBUG, der lokale Schalter und `--realistic-demo` erforderlich. Die übrigen Seed-Aufrufe erhalten keine Tarifbeispiele.

[Der Seed-Befehl](../src/billing/management/commands/seed_local_test_db.py) übergibt nach Aufbau des Personenbestands das aktive Demolager und das nach Vornamen indizierte Personenverzeichnis an [seed_local_tariffs](../src/billing/management/commands/_local_demo_tariffs.py). Die weiteren Parameter sind `fresh_camp` für die erstmalige Anlage, `seed_key` für den Eigentumsnachweis und `admin` für die Zuordnung. Der Helfer läuft einmal pro Lager innerhalb der Seed-Transaktion. Ein eigener Eintrag in `LocalSeedOwnership` verhindert erneute Änderungen. Weitere Demo-Helfer können dieselben Eingabedaten unabhängig nutzen.

Bei einer neuen Datenbank verwendet das aktive Demolager den Gruppenfaktor, die anderen Lager persönliche Sätze. Für den Kletterkurs mit 20 € und 40 % Grundförderung ergeben sich bei Amira 6 € (75 %), Bela 4 € (50 %), Clara 2 € (25 %, Gruppe deaktiviert) und David 3,20 € (persönlich 50 % × 80 %). Das Workshopmaterial bleibt ungefördert. Bei einer bestehenden Datenbank bleiben Modus und persönliche Faktoren erhalten. Daher können dort andere Beträge erscheinen.

[Beispieldaten und Wiederholung](../tests/test_local_demo_tariffs.py) · [Jahreswechsel und Jugendgruppenstatus](../tests/test_tariff_seed_launcher.py).
