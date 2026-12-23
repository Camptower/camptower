# Sicherheitsrichtlinie (Security Policy)

Diese Richtlinie beschreibt die sichere Meldung von Sicherheitslücken und den Umgang mit Sicherheitsupdates für CampTower.
Sie begründet **keine allgemeine Sicherheitsgarantie**.

## Unterstützte Versionen

CampTower befindet sich vor dem ersten kommerziellen Release (`Pre-Launch`). Es existieren noch keine veröffentlichten GitHub Releases oder Git-Tags (`1.0`).

| Linie / Kanal | Status | Hinweise |
| --- | --- | --- |
| `main` / veröffentlichte Container-Kanäle (`staging`/`latest`, `prod`) | Aktiv gepflegt | Maßgeblich sind die dokumentierten Release-Kanäle in [docs/release-security.md](docs/release-security.md) und [deploy/README.md](deploy/README.md#release-kanäle). |
| Ältere Commits und `dev`-Vorschau-Images | Nicht unterstützt | Nur für Entwicklung und Pull-Request-Prüfungen. |

Verbindliche Support-Zeiträume, Wartungsfenster und Lizenzgrenzen für SaaS- und Self-hosted-Betrieb sind noch **offene Owner- und Rechtsentscheidungen** (`#691`, `#695`, `#697`).

## Sicherheitslücke privat melden

**GitHub Private Vulnerability Reporting** ist der **einziger derzeit aktiver privater Meldekanal** (erreichbar im Repository über `Security → Advisories → Report a vulnerability`):

- **Direktlink:** [https://github.com/Camptower/camptower/security/advisories/new](https://github.com/Camptower/camptower/security/advisories/new)

Eine dedizierte Sicherheits-E-Mail-Adresse, ein PGP-Schlüssel, verbindliche Reaktions-/Behebungsfristen (SLAs) sowie ein formaler CRA-Meldeprozess sind **derzeit nicht aktiv bzw. nicht eingerichtet** (offene Owner- und Rechtsentscheidungen).

**Wichtige Regeln für Meldungen:**

- Öffne **kein** öffentliches Issue mit Exploit-Details, Proof-of-Concept-Code oder aktiven Angriffswegen.
- Sende **keine** personenbezogenen Daten (PII), echten Teilnehmerdaten, Zahlungsdaten, PINs, Passwörter oder Secrets.
- Nutze ausschließlich synthetische Platzhalterdaten, um ein Problem nachvollziehbar zu beschreiben.
- Gib möglichst betroffene Version/Commit-SHA oder Container-Digest, reproduzierbare Schritte, erwartetes Verhalten und geschätzte Auswirkung an.

## Koordinierte Offenlegung, Triage, Behebung und Advisories

Der folgende **vorgesehene Bearbeitungsablauf** gilt für Meldungen im aktiven GitHub-Private-Vulnerability-Reporting-Kanal:

1. **Eingang und Triage:** Die Maintainer sichten die Meldung im privaten Advisory-Entwurf und prüfen Reproduzierbarkeit und Geltungsbereich.
2. **Bewertung:** Das Team bewertet Schweregrad, Ausnutzbarkeit und betroffene Kanäle (SaaS, Self-hosted, `app`, `updater`).
3. **Private Behebung und Prüfung:** Der Fix entsteht außerhalb öffentlicher Hinweise zusammen mit Regressionstests, CI-Prüfungen und SBOM-Verifikation (siehe [docs/sbom.md](docs/sbom.md)).
4. **Koordiniertes Release:** Das behobene Image-Paar wird über den dokumentierten Promotion-Weg in [docs/release-security.md](docs/release-security.md) bereitgestellt.
5. **Advisory:** Nach Verfügbarkeit des Fixes und Abstimmung im privaten Vorgang veröffentlichen die Maintainer ein GitHub Security Advisory. Bisher wurden `0` Security Advisories veröffentlicht (Stand: `22.12.2026`).

Verbindliche Reaktions-, Triage- oder Behebungsfristen (SLAs) sind **derzeit nicht aktiv** (offene Owner-Entscheidung). Diese Richtlinie nennt bewusst keine erfundenen Fristen.

## CRA-Meldeprozess (Vorbereitung gemäß #695)

Die Vorbereitung auf mögliche Pflichten nach dem EU Cyber Resilience Act (CRA) wird in Issue `#695` verfolgt. Ein formaler CRA-Meldeprozess ist **derzeit nicht aktiv**.

Folgende Punkte sind ausdrücklich **offene Rechts- und Owner-Entscheidungen in `#695`** und werden in diesem Dokument nicht vorweggenommen:

- Anwendbarkeit des CRA auf CampTower (getrennt nach SaaS-Betrieb und kostenpflichtigem Self-hosted-Kanal).
- Herstellerrolle und Produktklassifizierung.
- Zuständige Meldestellen, Meldewege und gesetzliche Meldefristen.
- Verbindliche Support-Zeiträume und Sicherheitsupdate-Pflichten je Auslieferungsmodell.

## Weiterführende Dokumentation

- [docs/release-security.md](docs/release-security.md): Release-Kanäle, Update-/Rollback-Runbook, CI-Gates, Schutzmaßnahmen, Ausnahmenregister und Kompatibilitätsmatrix.
- [docs/sbom.md](docs/sbom.md): Container-SBOMs (SPDX 2.3), Digest-Kette und Verifikation.
- [CONTRIBUTING.md](CONTRIBUTING.md): Entwicklungs-, Prüf- und Beitragsstandards.
- Issue `#695`: CRA- und Support-Rechtsentscheidungen (`https://github.com/Camptower/camptower/issues/695`).
