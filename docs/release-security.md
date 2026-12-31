# Release- und Sicherheitsmanagement

## Kurzfassung

Dieses Dokument bündelt den aktuellen Stand von Release-Sicherheit, Update-/Rollback-Abläufen, CI-Gates, Security-Ausnahmen und Kompatibilität für CampTower.
CampTower befindet sich im Pre-Launch-Status ohne veröffentlichtes kommerzielles `1.0`-Release.
Dieses Dokument begründet **keine allgemeine Sicherheitsgarantie**.

- Sicherheitslücken werden ausschließlich privat über [SECURITY.md](../SECURITY.md) gemeldet.
- `main` wird über GitHub Repository-Rulesets und automatisierte Prüfungen (`CI gate`, CodeQL) geschützt.
- Container-Images werden nach `linux/amd64` und `linux/arm64` gebaut, über unveränderliche SHA-256-Digests befördert und mit BuildKit-SPDX-2.3-SBOMs ausgeliefert (siehe [docs/sbom.md](sbom.md)).
- Vor dem kommerziellen Launch bleiben mehrere Owner-, Admin- und Rechtsentscheidungen offen (siehe [Abschnitt 8](#8-offene-owner--und-rechtsentscheidungen)), darunter `#695` (CRA), die Absicherung von Rulesets und Deployment-Umgebungen sowie ein realer Staging-Update-/Rollback-Drill.

---

## 1. Sicherheitskontakt, koordinierte Offenlegung, Triage, Advisories und CRA (#695)

Der verbindliche Einstieg für Sicherheitsmeldungen, den Status unterstützter Versionen und den Offenlegungsablauf liegt in [SECURITY.md](../SECURITY.md).

- **Einziger derzeit aktiver privater Meldekanal (verifiziert am 22.12.2026):** GitHub Private Vulnerability Reporting unter [https://github.com/Camptower/camptower/security/advisories/new](https://github.com/Camptower/camptower/security/advisories/new). Veröffentlichte Advisories: `0`.
- **Noch nicht aktive / offene Punkte:** Eine dedizierte Sicherheits-E-Mail-Adresse, ein PGP-Schlüssel, verbindliche Reaktions-/Behebungsfristen (SLAs) sowie ein formaler CRA-Meldeprozess sind derzeit **nicht aktiv** (offene Owner- bzw. Rechtsentscheidungen).
- **Vorgesehener Triage-Workflow:** Private Meldung → Reproduzierbarkeits- und Scope-Prüfung → Einstufung nach Schweregrad und betroffenen Komponenten (`app`, `updater`, Compose/Deployment, SaaS vs. Self-hosted) → private Behebung mit Regressionstest, CI- und SBOM-Prüfung → koordiniertes Release → Veröffentlichung eines GitHub Security Advisory.
- **Abgrenzung CRA (`#695`):** Anwendbarkeit, Herstellerrolle, Produktklassifizierung, Meldebehörden/-fristen und Support-Zeiträume sind ausdrücklich **offene Rechts- und Owner-Entscheidungen in `#695`**.

---

## 2. Unterstützte Versionen, Support-Governance und Release-Kanäle (SaaS vs. Self-hosted)

Die technischen Details zu Tagging, Promotion, OCI-Migrationsmanifesten und Registry-Abgleich stehen in [deploy/README.md](../deploy/README.md#release-kanäle) und werden hier nicht dupliziert.

Aktueller Status (verifiziert am 22.12.2026): Es existieren **keine** veröffentlichten GitHub Releases oder Git-Tags (Pre-Launch).

### Bestehende Container-Kanäle

| Kanal | Tags | Zweck | Freigabeweg |
| --- | --- | --- | --- |
| `dev` | `dev-<PR>-<SHA>`, `dev` | Vorschau für Same-Repository-Pull-Requests (keine Fork-Publikation) | Automatisch via `docker.yml` nach erfolgreichem `Tests`-Lauf |
| `staging` | `staging-<SHA>`, `<SHA>`, `latest` | Integrierter Stand auf `main` vor Produktivfreigabe | Automatisch via `docker.yml` inkl. SPDX-2.3-SBOM-Prüfung (`scripts/sbom.py`) |
| `prod` | `prod-<SHA>`, `prod` | Freigegebenes Produktions-Image-Paar (`app` + `updater`) | Manuelle Promotion via `release.yml` ohne Neubau |

### Trennung: SaaS-Kanal vs. kostenpflichtiger Self-hosted-Kanal

| Merkmal | SaaS-Kanal (CampTower-betrieben) | Kostenpflichtiger Self-hosted-Kanal |
| --- | --- | --- |
| Auslieferung | Kontrollierte Promotion auf Basis des verifizierten `prod`-Paars | Unveränderliche Referenzen (`prod-<SHA>` bzw. `repo@sha256:...`-Digests) über GHCR oder freigegebene Registry |
| Update-Verantwortung | Betreiber von CampTower | Kunde / Betreiber des Portainer-Stacks (Details: [deploy/README.md](../deploy/README.md#updates)) |
| Migrations- und Upgrade-Hinweise | Internes Change- und Rollout-Fenster | Explizite Upgrade-, Migrations- und Breaking-Change-Hinweise je Release (getrennte Kommunikation) |
| Lizenzierung, SemVer & Support-Zeitraum | Offen (`#691`, `#695`) | Offen (`#691`, `#695`, `#697`) |

Eine verbindliche SemVer-Policy, LTS-Zusagen, Support-Enddaten und Lizenzverträge für den kommerziellen Betrieb werden hier bewusst nicht vorweggenommen.

---

## 3. Update- und Rollback-Runbook (SaaS und Self-hosted)

Die vollständigen Compose- und Portainer-Konfigurationshinweise stehen in [deploy/README.md](../deploy/README.md) und [docs/operations.html](operations.html). Die folgenden Schritte beschreiben den minimalen sicheren Pfad.

### 3.1 Minimaler sicherer Update-Pfad

1. **Pre-Flight prüfen:** `APP_IMAGE`, `UPDATER_IMAGE` und aktuellen laufenden Digest beider Container notieren. Bei GHCR-Promotion das geprüfte Paar und das zugehörige SBOM-Artefakt `production-sboms-<sha>` (im Workflow `release.yml` konkret `production-sboms-${{ github.sha }}`; der Workflow prüft zuvor, dass `github.sha` auf `main` exakt mit `org.opencontainers.image.revision` beider `:latest`-Images übereinstimmt) festhalten (siehe [docs/sbom.md](sbom.md)).
2. **Migrationsmanifest prüfen:** Feststellen, ob das Ziel-Image Datenbankmigrationen enthält und ob diese reversibel oder irreversibel (z. B. Spaltenlöschungen oder Datenmigrationen) sind. Bei irreversiblen Migrationen zwingend ein Wartungsfenster einplanen.
3. **Backup vor dem Update anlegen:** Automatisch durch den Update-Agent (`POST /install`) oder für ein geplantes Wartungsfenster alternativ manuell als separates Klartext-Backup per `./scripts/postgres-backup.sh`. Bei gesetztem `BACKUP_ENCRYPTION_KEY` schreibt der `updater` ein verschlüsseltes `.sql.gz.enc`-Archiv in den konfigurierten Host-Bind-Mount von `updater:/backups` (Standard `${PERSISTENCE_DIR:-./data}/backups` gemäß Compose-Konfiguration), der in Fall B über `docker compose config --format json` aufgelöst und vor `scripts/postgres-restore.sh` per `decrypt-backup` entschlüsselt wird. Bei manuellen Klartext-Backups restriktive Rechte (`0600`/`0700`) beibehalten, prüfen, dass die Datei nicht leer ist, und temporäre Klartextkopien danach löschen.
4. **Digest-gepinnten Rollout ausführen:** Über den CampTower-Updater (Portainer-API) oder manuell mit exakt gepinnten `repo@sha256:...`-Digests ausrollen.
5. **Nachprüfung:** `docker compose ps`, `curl -fsS http://127.0.0.1:8000/healthz/` und `docker compose logs --tail=200 app updater db` prüfen. Keine Secrets oder PII aus Logs weitergeben.

### 3.2 Minimaler sicherer Rollback-Pfad

- **Fall A — Migrationen rückwärtskompatibel (Image-only-Rollback):**
  - `APP_IMAGE` (und bei Bedarf `UPDATER_IMAGE`) auf den vorher dokumentierten unveränderlichen `repo@sha256:...`-Digest zurücksetzen (in Portainer: Stack-Umgebungsvariablen aktualisieren und den Stack neu bereitstellen; per Compose-CLI: Images ziehen und Container gezielt neu erstellen):
  ```bash
  # 1. APP_IMAGE (und ggf. UPDATER_IMAGE) auf den dokumentierten repo@sha256:... Rollback-Digest setzen
  docker compose pull app
  docker compose up -d --force-recreate --no-deps app
  # 2. Warten, bis `docker compose ps` den Dienst `app` als `healthy` meldet
  #    (`up -d` kehrt zurück, bevor `app-entrypoint.sh` migrate/bootstrap_roles/collectstatic beendet)
  curl -fsS http://127.0.0.1:8000/healthz/
  # Ausgabe vor Schritt 3 mit dem dokumentierten Rollback-Digest abgleichen:
  docker image inspect "$(docker inspect --format '{{.Image}}' "$(docker compose ps -q app)")" --format '{{json .RepoDigests}}'
  # 3. Optional, falls UPDATER_IMAGE zurückgesetzt wurde (vor daily-settlement-backup, wegen depends_on: updater healthy):
  docker compose pull updater
  docker compose up -d --force-recreate updater
  # 4. APP_IMAGE-basierte Worker auf denselben Rollback-Digest neu erstellen
  docker compose pull daily-settlement-backup push-worker email-worker account-recovery-worker
  docker compose up -d --force-recreate daily-settlement-backup push-worker email-worker account-recovery-worker
  # Optional, falls Profil consent-notices aktiv ist:
  docker compose --profile consent-notices pull consent-publication-notice-worker
  docker compose --profile consent-notices up -d --force-recreate consent-publication-notice-worker
  ```
  - Anschließend `docker compose ps` und `docker compose logs --tail=200 app updater db` prüfen. Hinweis: Der Update-Agent rollt das App-Image bei fehlgeschlagenem Healthcheck automatisch auf den gespeicherten Digest zurück, führt jedoch **keinen** automatischen Datenbank-Rollback aus.
- **Fall B — Irreversible oder fehlgeschlagene Migration (Wartungsfenster mit DB-Restore):**
  - Alle laufenden Container mit PostgreSQL-Verbindung (`app`, `updater` sowie die fünf `APP_IMAGE`-basierten Worker; der One-Shot-Service `storage-migrate` läuft nicht dauerhaft) stoppen, dabei `db` für den Restore laufen lassen:
  ```bash
  (
    set -euo pipefail
    # Im selben Deployment-Arbeitsverzeichnis mit identischem Projekt, Compose-Dateien und Env-Flags ausführen
    # (z. B. COMPOSE_PROJECT_NAME, COMPOSE_FILE, COMPOSE_ENV_FILES; .env niemals per source/. ausführen).
    BACKUP_FILE="fliegerlager-YYYYMMDDTHHMMSSZ.sql.gz.enc"
    ROLLBACK_APP_IMAGE="ghcr.io/camptower/camptower@sha256:<rollback-app-digest>"
    # Optional, falls UPDATER_IMAGE ebenfalls zurückgerollt wird:
    # ROLLBACK_UPDATER_IMAGE="ghcr.io/camptower/camptower-updater@sha256:<rollback-updater-digest>"

    # 1. Host-Bind-Mount des updater-Dienstes für /backups eindeutig aus Compose ableiten
    #    (gibt ausschließlich den Bind-Mount-Pfad aus, niemals die vollständige aufgelöste Konfiguration)
    BACKUP_HOST_DIR="$(
      docker compose config --format json | python3 -c '
import json, sys
data = json.load(sys.stdin)
mounts = [
    v.get("source", "")
    for v in data.get("services", {}).get("updater", {}).get("volumes", [])
    if v.get("type") == "bind" and v.get("target") == "/backups" and v.get("source")
]
if len(mounts) != 1:
    raise SystemExit(f"Erwartet genau 1 Bind-Mount für updater:/backups, gefunden: {len(mounts)}")
print(mounts[0])
'
    )"

    # 2. Eindeutigen nutzbaren Bind-Mount und konkrete Backup-Datei VOR Stoppen der Writer validieren
    [[ "${ROLLBACK_APP_IMAGE}" =~ ^[^[:space:]]+@sha256:[0-9a-f]{64}$ ]]
    case "${BACKUP_FILE}" in
      ""|*/*|"."|"..") echo "Ungültiger Backup-Dateiname" >&2; exit 2 ;;
    esac
    test -d "${BACKUP_HOST_DIR}"
    test -r "${BACKUP_HOST_DIR}"
    test -w "${BACKUP_HOST_DIR}"
    test -f "${BACKUP_HOST_DIR}/${BACKUP_FILE}"
    test -r "${BACKUP_HOST_DIR}/${BACKUP_FILE}"
    test -s "${BACKUP_HOST_DIR}/${BACKUP_FILE}"

    # 3. App, Updater und alle fünf APP_IMAGE-Worker stoppen (db bleibt für den Restore aktiv)
    docker compose --profile consent-notices stop app updater daily-settlement-backup push-worker email-worker account-recovery-worker consent-publication-notice-worker

    # 4. Eindeutiges privates 0700-Temporärverzeichnis im aufgelösten Bind-Mount durch updater
    #    (UID/GID 10001:10001) atomar reservieren, Cleanup ausschließlich dafür registrieren, entschlüsseln und wiederherstellen.
    #    BACKUP_ENCRYPTION_KEY wird ausschließlich über die Compose-Umgebung (.env) gelesen (nie als CLI-Argument/Log).
    #    decrypt-backup schreibt atomar mit Modus 0600 und überschreibt bestehende Dateien/Symlinks nur mit --force.
    RESTORE_TMP_SUBDIR="$(
      docker compose run --rm --no-deps updater python -c '
import os, tempfile
path = tempfile.mkdtemp(prefix=".restore-tmp-", dir="/backups")
os.chmod(path, 0o700)
print(os.path.basename(path))
'
    )"
    case "${RESTORE_TMP_SUBDIR}" in
      .restore-tmp-*) ;;
      *) echo "Ungültiges temporäres Restore-Verzeichnis" >&2; exit 2 ;;
    esac
    case "${RESTORE_TMP_SUBDIR}" in
      */*|"."|"..") echo "Ungültiges temporäres Restore-Verzeichnis" >&2; exit 2 ;;
    esac
    RESTORE_TMP_DIR="${BACKUP_HOST_DIR}/${RESTORE_TMP_SUBDIR}"
    test -d "${RESTORE_TMP_DIR}"
    test ! -L "${RESTORE_TMP_DIR}"
    trap 'rm -rf -- "${RESTORE_TMP_DIR}"' EXIT
    docker compose run --rm --no-deps updater python /opt/updater/deployment_agent.py decrypt-backup --input "/backups/${BACKUP_FILE}" --output "/backups/${RESTORE_TMP_SUBDIR}/restore.sql.gz"
    BACKUP_DIR="${RESTORE_TMP_DIR}" RESTORE_CONFIRM=YES ./scripts/postgres-restore.sh restore.sql.gz
    rm -rf -- "${RESTORE_TMP_DIR}"
    trap - EXIT
    #    Alternativ bei unverschlüsseltem manuellem .sql.gz-Backup (Schritt 4 statt decrypt-backup):
    #    BACKUP_DIR="${BACKUP_HOST_DIR}" RESTORE_CONFIRM=YES ./scripts/postgres-restore.sh "${BACKUP_FILE}"

    # 5. APP_IMAGE (und ggf. UPDATER_IMAGE) auf den dokumentierten repo@sha256:... Rollback-Digest setzen
    #    und app explizit neu erstellen (nicht per docker compose start!; Digest danach dauerhaft in .env/Portainer pflegen)
    export APP_IMAGE="${ROLLBACK_APP_IMAGE}"
    # Optional: export UPDATER_IMAGE="${ROLLBACK_UPDATER_IMAGE}"
    docker compose pull app
    docker compose up -d --force-recreate --no-deps app

    # 6. Warten, bis `app` bereit ist (`up -d` kehrt zurück, bevor `app-entrypoint.sh`
    #    migrate/bootstrap_roles/collectstatic beendet), dann Healthcheck und laufenden Digest prüfen
    for _ in $(seq 1 30); do curl -fsS http://127.0.0.1:8000/healthz/ >/dev/null 2>&1 && break; sleep 2; done
    curl -fsS http://127.0.0.1:8000/healthz/
    docker image inspect "$(docker inspect --format '{{.Image}}' "$(docker compose ps -q app)")" --format '{{json .RepoDigests}}' | python3 -c '
import json, sys
expected = sys.argv[1]
digests = json.load(sys.stdin)
if not isinstance(digests, list) or expected not in digests:
    raise SystemExit(f"Abweichender App-Image-Digest: erwartet {expected}, gefunden {digests!r}")
' "${ROLLBACK_APP_IMAGE}"

    # 7. Updater (bei geändertem UPDATER_IMAGE vorab ziehen) und App-Worker auf den Rollback-Digest neu erstellen
    docker compose pull updater
    docker compose up -d --force-recreate updater daily-settlement-backup push-worker email-worker account-recovery-worker
    # Optional, falls Profil consent-notices aktiv ist:
    docker compose --profile consent-notices up -d --force-recreate consent-publication-notice-worker
    docker compose ps
    docker compose logs --tail=200 app updater db
  )
  ```
  - **Rechte & Cleanup bei verschlüsselten Backups:**
    - `BACKUP_HOST_DIR` wird eindeutig aus `docker compose config --format json` (identisches Arbeitsverzeichnis, Projekt, Compose-Dateien und Env-Flags, z. B. `COMPOSE_PROJECT_NAME`, `COMPOSE_FILE`, `COMPOSE_ENV_FILES`) abgeleitet; es wird ausschließlich dieser Bind-Mount-Pfad ausgegeben (nie die vollständige aufgelöste Konfiguration, `.env` niemals per `source`/`.` ausführen).
    - Vor dem Stoppen der Writer werden `ROLLBACK_APP_IMAGE` (exaktes Format `@sha256:<64-hex>`), der eindeutige nutzbare Bind-Mount und die konkrete Backup-Datei geprüft. Jeder Restore-Lauf reserviert ein exklusives privates `0700`-Unterverzeichnis (`.restore-tmp-<zufall>`) in `${BACKUP_HOST_DIR}` über `updater` (UID/GID `10001:10001`) und prüft, dass es ein reguläres Verzeichnis und kein Symlink ist. Der Cleanup-`trap` wird **vor** `decrypt-backup` ausschließlich für dieses eigene temporäre Verzeichnis registriert und löscht oder kollidiert **niemals** mit vorbestehenden Dateien, Symlinks oder parallelen Läufen. Die Subshell `( set -euo pipefail ... )` verhindert bei Entschlüsselungs- oder Restore-Fehlern jede App-/Worker-Neuerstellung sowie in Schritt 6 bei abweichendem `RepoDigests`-Wert gegenüber `ROLLBACK_APP_IMAGE` jede Neuerstellung von `updater` oder Workern — auch beim interaktiven Einfügen.
    - `decrypt-backup` läuft im `updater`-Container als UID/GID `10001:10001` und legt die Klartextdatei atomar mit Modus `0600` an (Überschreiben bestehender Dateien/Symlinks nur mit `--force`; keine Teildatei bei falschem Schlüssel/Fehler). Die Wartungs-Shell auf dem Host benötigt Leserechte auf `${BACKUP_HOST_DIR}`, das private `0700`-Temporärverzeichnis und die `0600`-Datei (z. B. passende UID `10001` oder privilegierte Wartungs-Shell); Dateirechte dürfen **niemals** unnötig gelockert werden (kein `chmod a+r`, `644` oder `777`).
    - Restore und Cleanup verwenden exakt denselben aufgelösten `${BACKUP_HOST_DIR}` bzw. dessen exklusives Unterverzeichnis `${RESTORE_TMP_DIR}`; das verschlüsselte Originalarchiv (`.sql.gz.enc`) bleibt unverändert erhalten; `BACKUP_ENCRYPTION_KEY` niemals als CLI-Argument übergeben oder loggen.
  - **Wichtig — niemals `docker compose start app` nach einem DB-Restore verwenden:** `docker compose start app` startet lediglich den bestehenden Container des fehlgeschlagenen Releases neu und ignoriert das aktualisierte `APP_IMAGE`. Da `docker/app-entrypoint.sh` beim Start `python manage.py migrate --noinput` ausführt, kann das sofort wieder die irreversible Migration auf die wiederhergestellte Datenbank anwenden. (Hinweis: `consent-publication-notice-worker` nutzt ebenfalls den Standard-App-Entrypoint und muss bei aktivem Profil ebenfalls über `--force-recreate` neu erstellt werden.)
  - **Portainer-Hinweis:** Bei Portainer-Stacks nach dem DB-Restore `APP_IMAGE` (und ggf. `UPDATER_IMAGE`) auf den unveränderlichen `repo@sha256:...`-Rollback-Digest setzen und den Stack vollständig neu deployen (statt gestoppte Container nur neu zu starten).
  - `scripts/postgres-restore.sh` lehnt fehlende Argumente, Pfad-Traversal, fehlende Backup-Dateien und fehlendes `RESTORE_CONFIRM=YES` mit Exit-Code `2` ab.

### 3.3 Abgrenzung: Automatisierte Vertragstests vs. offener Staging-Drill

- **Vorhandene automatisierte Tests (Unit-/Vertrags-/Skript-Ebene):**
  - `tests/test_deployment_agent.py` (Update-Agent, Digest-Bindung, Healthcheck-Rollback, Backup-Lock)
  - `tests/test_release_build.py` (Build-Metadaten, Migrationsmanifest-Prüfung)
  - `tests/test_release_integrity.py` (Promotion- und Tag-Integrität)
  - `tests/test_db_transport_backup_hardening.py` (DB-Transport- und Backup-Härtung)
  - `tests/test_security_release_governance.py` (Workflow-, Ausnahmen-, Restore-Skript- und Doku-Verträge)
- **Noch offen (Pre-Launch-Gate):** Ein realer Ende-zu-Ende-Update- und Rollback-Drill auf einer **Staging-Instanz mit PostgreSQL**, inklusive tatsächlicher Migration und Restore aus einem Backup-Archiv, ist noch nicht abgeschlossen und dokumentiert.

---

## 4. Sicherheitsupdates, Kundenkommunikation, Regressionstests und Freigabenachweis

### 4.1 Patch-Lebenszyklus

1. Privaten Fix auf Basis der betroffenen Linie entwickeln und mit einem deterministischen Regressionstest absichern (kein Skippen oder Abschwächen bestehender Tests).
2. Vollständige lokale und CI-Prüfungen durchlaufen (inkl. `ci.yml`, `docker.yml`, `security.yml` und SBOM-Prüfung).
3. Image-Paar über `release.yml` auf `prod-<SHA>` / `prod` promoten (kein Neubau bei der Promotion).
4. Betroffene Betreiber informieren und bei Bedarf ein GitHub Security Advisory veröffentlichen.

### 4.2 Vorlage: Minimale Kundenkommunikation (ohne PII/Secrets)

```text
Betreff: CampTower Sicherheitsupdate – <Kennung / Titel>

Zusammenfassung: <Kurze, sachliche Beschreibung ohne Exploit-Details, PII oder Secrets.>
Betroffene Kanäle / Digests: <z. B. prod vor prod-<SHA> / sha256:...>
Behobene Version / Digest: <prod-<SHA> / repo@sha256:...>
Migrations-/Rollback-Typ: <Reversibel (Image-only-Rollback) | Irreversibel (Wartungsfenster + Backup/Restore)>
Empfohlene Maßnahme: <Update-Hinweis, ggf. Konfigurationsänderung>
Rückfragen / weitere Hinweise: <Link zum GitHub Security Advisory oder offiziellen Release-Eintrag>
Hinweis: Dieses Update begründet keine allgemeine Sicherheitsgarantie.
```

### 4.3 Vorlage: Freigabenachweis je Release

| Feld | Wert (Platzhalter) |
| --- | --- |
| Commit-SHA (`main`, 40-stellig) | `<sha>` |
| App-Image-Digest (`ghcr.io/camptower/camptower`) | `sha256:<digest>` |
| Updater-Image-Digest (`ghcr.io/camptower/camptower-updater`) | `sha256:<digest>` |
| CI-/Docker-/Release-Run-IDs | `ci.yml: <id>`, `docker.yml: <id>`, `release.yml: <id>` |
| SBOM-Artefakt (`production-sboms-<sha>`, Workflow: `production-sboms-${{ github.sha }}`) | `<Link / SHA-256 von sbom-manifest.json>` |
| Migrations- & Rollback-Klassifizierung | `<keine | reversibel | irreversibel + Restore-Hinweis>` |
| Security-Gates (Trivy, CodeQL, DAST-Review) | `<Status / offene Ausnahmen-IDs>` |
| Freigebender & Zeitstempel (UTC) | `<Name/Handle>`, `<YYYY-MM-DDTHH:MM:SSZ>` |

---

## 5. CI-Gates, lokale Prüfungen, Branch-Rulesets und Release-Promotion

### 5.1 Workflows und dynamische GitHub-Prüfungen

Details zu Build- und Promotion-Mechanik stehen in [../.github/workflows/README.md](../.github/workflows/README.md).

| Workflow / Prüfung | Auslöser | Zentrale Aufgabe & Berechtigungen |
| --- | --- | --- |
| `ci.yml` (`Tests`) | `push` (`main`), `pull_request` | `Change scope`, `Quality` (Ruff, `mypy src`), `Python tests`, `PostgreSQL security concurrency tests`, `Browser UI tests` (Chromium, Firefox, WebKit), `Position report benchmark`, aggregiertes `CI gate`. `permissions: contents: read`. |
| `docker.yml` (`Docker`) | `pull_request`, `workflow_run` (`Tests`) | Baut & testet `app` und `updater` (inkl. `linux/amd64`-SBOM-Probe auf PRs). Veröffentlicht Multi-Arch-Images (`linux/amd64`, `linux/arm64`) inkl. `scripts/sbom.py verify-registry` nur im getrennten Publish-Job mit `packages: write`. |
| `release.yml` (`Promote production images`) | `workflow_dispatch` (`main`) | `environment: production`. Verifiziert `:latest`-Revisionen und Multi-Arch-SBOMs vor dem Umschalten von `prod-<SHA>` und `:prod` (`packages: write`, `contents: read`). |
| `dev-migration.yml` | `workflow_dispatch` (`main`) | Einmalige, streng begrenzte Migration eines bekannten Legacy-`:dev`-Pointer-Paars (`contents: read`, `packages: write`, `actions: read`, `pull-requests: read`). |
| `security.yml` (`Security Scan`) | `push` (`main`), `pull_request`, wöchentlich (`0 4 * * 1`) | Trivy Repo-FS-Scan (`CRITICAL,HIGH`, `exit-code: 1`, `ignore-unfixed: true`). Im Zuge von `#705` ohne `paths-ignore`, mit Job-Level `timeout-minutes: 15` und `permissions: contents: read`. |
| `dast.yml` (`DAST ZAP Scan`) | `push` (`main`), `pull_request`, wöchentlich (`0 5 * * 1`) | OWASP ZAP Baseline Scan gegen synthetisches Docker-Ziel mit `.zap/rules.tsv`. Beide Jobs (`zap_scan_pr`, `zap_scan_trusted`) laufen mit `contents: read` und `allow_issue_writing: false` (report-only). |
| `pr-title.yml` (`PR Title Check`) | `pull_request` | Prüft nach optionalem Warten den aktuellen PR-Titel mit `pull-requests: read`. Kein `pull_request_target`, kein Checkout. |
| `daybreak-title.yml` | `workflow_run` (`PR Title Check`, `in_progress`) | Prüft App, Repository, Head und Patch-Marker aus dem Standardbranch. Nur der Korrekturjob bekommt `issues: read` und `pull-requests: write`. Nur Titeländerung, kein Checkout oder PR-Code. |
| `changelog-check.yml` (`Changelog Enforcer`) | `pull_request` | Erzwingt bei Änderungen unter `src/` einen Eintrag unter `changelog/` (`permissions: contents: read`). |
| `CodeQL` / `CodeQL - Code Quality` | GitHub Default Setup | Dynamisches Code-Scanning auf `main` (siehe Ruleset `CodeQL on main`). |
| `Dependabot Updates` / `Dependency Graph` | `.github/dependabot.yml` (wöchentlich) | Automatische Updates für `pip`, `npm` und `github-actions` sowie Repository-Dependency-Graph. |

### 5.2 Lokale Prüfungen

- **Pre-commit (`.pre-commit-config.yaml`):** `check-added-large-files`, `check-ast`, `check-json`, `check-toml`, `check-yaml`, `end-of-file-fixer`, `trailing-whitespace`, `ruff`, `ruff-format` und `gitleaks`.
- **Projekt-Git-Hook (`.githooks/pre-commit`):** Führt `pre-commit run --all-files` und anschließend `pytest` aus.
- **Vollständige lokale Verifikation:** `npm run test:local` (Ruff, Django-Check, pytest, Playwright) gefolgt von `.venv/bin/python -m mypy src`.

### 5.3 Branch-Schutz, Deployment-Umgebungen und offene Härtungsentscheidungen

| Bereich | Allgemeiner Stand | Offene Härtungsentscheidung vor Launch |
| --- | --- | --- |
| Branch-Schutz auf `main` | Geschützt über GitHub Repository-Rulesets (Lösch-/Force-Push-Schutz, Pull-Request-Pflicht, Status-Checks inkl. `CI gate`, CodeQL-Code-Scanning, Copilot-Review-Regel). | Verbindliche Ausweitung auf weitere Security-, Container- und Governance-Checks, Review-Mindestanforderungen, Branch-Aktualität sowie regelmäßige Überprüfung von Ausnahme-/Bypass-Regeln durch den Owner. |
| Release-Promotion & Deployment-Umgebung | `release.yml` ist auf `main` gebunden und referenziert `environment: production`. | Schutzregeln und Required Reviewers für `environment: production` vor dem ersten produktiven Release durch den Repository-Owner verifizieren und abnehmen. |
| Plattform-Sicherheitsfunktionen | Dependabot-Sicherheitsupdates und GitHub Private Vulnerability Reporting sind aktiviert. | Plattformseitige Secret-Scanning-Funktionen sowie ergänzende Schutzmaßnahmen vor Launch durch den Owner prüfen und entscheiden. |
| Releases & Advisories | Pre-Launch-Stand: noch keine veröffentlichten GitHub Releases, Git-Tags (`1.0`) oder Security Advisories. | Release-Freigabeprozess bei Einführung von `1.0` produktiv dokumentieren. |

Detailbefunde aus internen Prüfungen der Repository-Konfiguration werden aus Sicherheitsgründen nicht im öffentlichen Repository veröffentlicht, sondern direkt im internen Freigabeprozess mit dem Repository-Owner abgestimmt.

### 5.4 Non-Bypass-Garantien

- **SHA-gepinnte Actions:** Externe GitHub Actions sind auf 40-stellige Commit-SHAs gepinnt und werden durch `tests/test_workflow_action_pins.py` rekursiv geprüft.
- **Playwright-Image-Wächter:** `scripts/check_playwright_image.py` erzwingt die Übereinstimmung zwischen dem digest-gepinnten Playwright-Container in `ci.yml` und `package-lock.json`.
- **Kein False-Green bei `CI gate`:** `change-scope` in `ci.yml` nutzt `--no-renames` und erzwingt bei technischen Pfaden, Security-/Workflow-Dateien oder unklaren Base-SHAs volle CI. `CI gate` akzeptiert `skipped` ausschließlich bei `docs_only=true`.
- **Kein `paths-ignore` in `security.yml`:** Nach Entfernung von `paths-ignore` (siehe `#705`) werden auch Docs-/Markdown-PRs gescannt und der Job kann künftig als Required Status Check aktiviert werden, ohne bei Docs-PRs hängen zu bleiben.
- **Keine doppelten Workflows & Abstimmung mit `#722`:** Bestehende Workflows werden gehärtet statt dupliziert; weitere CI-/Ruleset-Verschärfungen werden mit `#722` abgestimmt.

---

## 6. SBOM, Provenance, Signatur und Security-Ausnahmen

### 6.1 SBOM-Erzeugung und Verifikation

Die Erzeugung, Digest-Zuordnung und Verifikation der SPDX-2.3-Container-SBOMs sind vollständig in [docs/sbom.md](sbom.md) dokumentiert (keine Re-Implementierung von `#795`).

### 6.2 Risikobewertung: Provenance & kryptografische Signatur

- **Aktueller Stand (kostenfrei):** Beide Produktionsimages werden über SHA-256-Digests, image-spezifische OCI-Metadatenlabels, `scripts/sbom.py` und die Digest-Prüfung in `deployment_agent.py` abgesichert:
  - `ghcr.io/camptower/camptower` (`Dockerfile`): `org.opencontainers.image.revision`, `org.opencontainers.image.version`, `org.opencontainers.image.created`, `io.camptower.migrations` (sowie `org.opencontainers.image.title`, `org.opencontainers.image.source`, `io.camptower.change`, `io.camptower.changelog`).
  - `ghcr.io/camptower/camptower-updater` (`Dockerfile.updater`): `org.opencontainers.image.revision`, `org.opencontainers.image.created`, `io.camptower.migrations` (sowie `org.opencontainers.image.title`, `org.opencontainers.image.source`; bewusst **kein** `org.opencontainers.image.version`-Label — konsistent mit `scripts/sbom.py` und [docs/sbom.md](sbom.md)).
- **Verbleibendes Risiko:** Ohne kryptografische Signatur könnte ein kompromittiertes GHCR-Schreibtoken Manifeste und Kanalzeiger (`prod`, `latest`) austauschen, sofern ein Kunde keine extern verifizierten Digests prüft.
- **Empfohlener nächster Schritt (kostenfrei, noch offen):** GitHub Artifact Attestations (`actions/attest-build-provenance` / Prüfung per `gh attestation verify`), sobald der Owner die dafür nötigen Workflow-Rechte (`id-token: write`, `attestations: write`) ausdrücklich freigibt. Es wird kein kostenpflichtiger Signaturdienst vorausgesetzt.

### 6.3 Risikobewertung: Trivy `ignore-unfixed: true`

- **Einordnung:** `security.yml` scannt das Repository-Dateisystem mit `severity: 'CRITICAL,HIGH'`, `exit-code: '1'` und `ignore-unfixed: true`.
- **Begründung:** Verhindert dauerhaft blockierte CI-Läufe für upstream ungelöste Findings ohne verfügbaren Fix.
- **Kompensation:** Wöchentliche Dependabot-Updates, `pip`/`npm`-Locking, wöchentliche geplante Scans, Container-SBOM-Dokumentation und manuelle Review-Prüfung.
- **Offene Lücke:** Im Repository existiert derzeit **keine** `.trivyignore`-Datei. Die finalen Container-OS-Images (`python:3.13-slim`, `python:3.13-alpine`) werden in `docker.yml` aktuell **noch nicht** durch einen eigenen Trivy-Image-Scan geprüft.

### 6.4 Security-Ausnahmenregister & Governance-Regel

Jede neue oder verlängerte Security-Ausnahme (z. B. in `.zap/rules.tsv`, einer künftigen `.trivyignore`-Datei oder im Audit-Bericht) benötigt Pflichtfelder: `ID`, `Tool/Scope`, `Risiko`, `Begründung`, `Kompensation`, `Owner`, `Review-/Ablaufdatum` und `Status`. Unbegründete oder unbefristete Neuausnahmen sind nicht zulässig. In einer künftigen Klartext-`.trivyignore` muss jedes Ablaufdatum als exaktes kleingeschriebenes `exp:YYYY-MM-DD` direkt auf derselben Eintragszeile vor `#` stehen (da Trivy Kommentarzeilen ignoriert), während `.trivyignore.yaml` die Felder `statement` und `expired_at` (`YYYY-MM-DD` oder zeitzonenbehaftetes RFC3339) verwendet.

*(Vorhandene Bestandsausnahmen ohne bisher verabschiedetes Ablaufdatum sind unten ausdrücklich als `Offen (vor kommerziellem Launch festzulegen)` markiert.)*

| ID | Tool / Scope | Risiko | Begründung (exakt aus Quelle) | Kompensation | Owner | Review-/Ablaufdatum | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `TRIVY-001` | Trivy Repo-FS (`security.yml`) | Mittel | `ignore-unfixed: true` blendet `CRITICAL`/`HIGH`-Findings ohne verfügbaren Upstream-Fix aus. | Wöchentliche Dependabot-Updates, SBOM-Tracking, manuelle Prüfung. Derzeit keine `.trivyignore` vorhanden. | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (Bestand) |
| `ZAP-10202` | OWASP ZAP (`.zap/rules.tsv`) | Niedrig | Django renders CSRF tokens server-side; ZAP flags false positives on non-mutating pages and repeated forms | Django-CSRF-Middleware und automatisierte CSRF-Tests | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10036` | OWASP ZAP (`.zap/rules.tsv`) | Info/Niedrig | Server header is controlled by the runtime server or reverse proxy, not Django application code | Härtung im Reverse Proxy (siehe `deploy/README.md`) | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10094` | OWASP ZAP (`.zap/rules.tsv`) | Niedrig | Base64 disclosure findings are false positives for static assets and framework-generated values | Review gegen echte Secrets über `gitleaks` / pre-commit | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10049` | OWASP ZAP (`.zap/rules.tsv`) | Info | Cacheability findings are informational for this local baseline target | Sensible Seiten im Produktivbetrieb nicht cachen (PWA/Cache-Tests) | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-90005` | OWASP ZAP (`.zap/rules.tsv`) | Info | Sec-Fetch request headers are browser-supplied client headers and not application response controls | Serverseitige CSRF-/Origin-/Auth-Prüfungen | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10111` | OWASP ZAP (`.zap/rules.tsv`) | Info | Authentication form detection is expected on setup and login pages | Rate-Limiting, Sperrlogik, HTTPS-Anforderung | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10112` | OWASP ZAP (`.zap/rules.tsv`) | Info | Session management detection is expected for Django session flows | Sichere Cookies (`DJANGO_HTTPS=1`), CSRF-Schutz | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10031` | OWASP ZAP (`.zap/rules.tsv`) | Niedrig | Setup form values are escaped by Django template rendering and covered by regression tests | Django-Auto-Escaping und Regressionstests | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `ZAP-10109` | OWASP ZAP (`.zap/rules.tsv`) | Info | The JavaScript-enhanced help page is expected to be detected as a modern web application; this informational alert does not identify a security issue | Keine Sicherheitsauswirkung (rein informativ) | Offen (Owner festzulegen) | Offen (vor kommerziellem Launch festzulegen) | Aktiv (`IGNORE`) |
| `SEC-004` | Audit 07.07.2026 ([security_best_practices_report.md](../security_best_practices_report.md)) | Mittel | Selbstvergabe einer noch nicht gesetzten Kiosk-PIN (`kiosk_login`, `kiosk_pin_setup`). | Kiosk nur auf kontrollierten Geräten/Netzen oder PINs vor Freigabe administrativ setzen; für öffentlichen Betrieb Einmalcode-/Einladungsfluss erforderlich. | Offen (Owner-Review vor Launch) | Offen (vor kommerziellem Launch festzulegen) | Akzeptiertes Restrisiko (Review vor Launch) |
| `SEC-005` | Audit 07.07.2026 ([security_best_practices_report.md](../security_best_practices_report.md)) | Niedrig/Info | Drei Bandit-SAST-Meldungen (`urlopen`, Migration-SQL-String, Dev-Fallback-Passwort) manuell als False Positives bzw. gesichert eingestuft. | Fester Zielpfad aus Settings, `quote_name`, Startabbruch bei `DJANGO_DEBUG=0` mit Standardpasswort. | Offen (Owner-Review vor Launch) | Offen (vor kommerziellem Launch festzulegen) | Geschlossen / False Positive |

---

## 7. Kompatibilitätsmatrix

| Komponente | Unterstützter Stand (Repo-Quelle) | Hinweise |
| --- | --- | --- |
| Python | `3.13` (`Dockerfile`, `Dockerfile.updater`, `ci.yml`) | App-Image: `python:3.13-slim`; Updater-Image: `python:3.13-alpine` + `postgresql-client`. |
| Django | `>=6.1.4,<6.2` (`requirements.txt`) | Weitere Kernpins u. a. `gunicorn==27.0.1`, `cryptography>=51.0.1,<52`, `psycopg[binary]>=3.3.10,<4`, `whitenoise>=6.12.0,<7`. |
| Datenbank (Produktion / Self-hosted) | `PostgreSQL` `16` (`docker-compose.yml`: `postgres:16-alpine`, `ci.yml`: `postgres:16`) | Einzige unterstützte Datenbank für Produktion, Docker und parallele Kiosk-Nutzung. |
| Datenbank (Entwicklung / Tests) | `SQLite` | **Nur** für lokale Entwicklung, Unit-Tests, E2E-Tests und Benchmarks. Nicht für Produktion oder Self-hosted unterstützt. |
| Browser-Matrix (Playwright `1.65.2`) | `Chromium`, `Firefox`, `WebKit` (`package.json`, `playwright.config.js`, `ci.yml`) | PRs: `Chromium` vollständig, `Firefox`/`WebKit` mit `@cross-browser`. `main`: alle drei Browser vollständig im digest-gepinnten Playwright-Image. |
| Container-Images & Architekturen | `ghcr.io/camptower/camptower` und `ghcr.io/camptower/camptower-updater` | Multi-Arch: `linux/amd64` und `linux/arm64` (`docker.yml` Publish-Job). OCI-Labels: `Dockerfile` setzt `revision`, `version`, `created`; `Dockerfile.updater` setzt `revision`, `created` (kein `org.opencontainers.image.version`). |
| Self-hosted-Upgrade-Pfad | Portainer-Stack-Vertrag gemäß [deploy/README.md](../deploy/README.md) | Migrationsmanifest in OCI-Labels. Legacy-Fallback für ältere `lsf-*`-Registry-/Storage-Migrationen ist in [deploy/README.md](../deploy/README.md#umstellung-der-container-registry-auf-camptower) beschrieben. LTS- und Skip-Version-Upgrade-Regeln sind noch **offen**. |

---

## 8. Offene Owner- und Rechtsentscheidungen

1. **Sicherheits-E-Mail-Adresse und PGP-Schlüssel:** Dedizierten Kontakt definieren und in `SECURITY.md` ergänzen (bis dahin ist GitHub Private Vulnerability Reporting der einzige aktive private Meldekanal).
2. **SLAs und Support-Zeiträume:** Verbindliche Reaktions-, Triage- und Behebungszeiten sowie Support-Fenster für SaaS und Self-hosted festlegen.
3. **CRA-Anwendbarkeit (`#695`):** Rechtsprüfung zu Herstellerrolle, Produktklassifizierung, Meldebehörden/-fristen und Support-Pflichten abschließen.
4. **Self-hosted-Lizenzierung & SemVer (`#691`, `#697`):** Lizenzmodell, Versionierungsschema, LTS- und Skip-Version-Regeln verabschieden.
5. **GitHub-Ruleset-Härtung, Deployment-Umgebung & Secret-Scanning:** Verbindliche Status-Checks, Review-Anforderungen, regelmäßige Überprüfung etwaiger Ruleset-Ausnahmen, Schutzregeln/Required Reviewers für `environment: production` sowie plattformseitiges Secret-Scanning vor dem kommerziellen Launch durch den Owner prüfen und festlegen.
6. **Realer Staging-Update- und Rollback-Drill:** Ende-zu-Ende-Übung mit PostgreSQL-Migration und Restore aus einem Backup-Archiv durchführen und protokollieren.
7. **Trivy-Container-Image-Gate:** Prüfen, ob neben dem Repo-FS-Scan in `security.yml` ein Trivy-Image-Scan für die gebauten OS-Images (`python:3.13-slim`, `python:3.13-alpine`) in `docker.yml` ergänzt wird.
8. **OIDC-/Sigstore-Attestierung:** Entscheidung über Erweiterung der Workflow-Rechte (`id-token: write`, `attestations: write`) für kostenfreie GitHub Artifact Attestations.
9. **Review bestehender Ausnahmen (`SEC-004`, ZAP, Trivy):** Owner-Zuständigkeiten und verbindliche Review-/Ablaufdaten vor dem kommerziellen Launch festlegen.
10. **Querverbindungen zu offenen Issues:** Abstimmung mit `#722`, `#698`, `#703`, `#712` und `#720` (CI-/Governance-/Release-Schnittstellen).
