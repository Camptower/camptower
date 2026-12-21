# SBOM (Software Bill of Materials)

CampTower erzeugt für alle ausgelieferten Produktionscontainer standardkonforme, maschinenlesbare SBOMs im Format **SPDX 2.3 JSON** und bindet sie eindeutig an Version, Git-Revision und Container-Image-Digest.

## Bestandsaufnahme und Abgrenzung

- **GitHub Dependency Graph (Repository-Ebene):** GitHub stellt unter `/repos/Camptower/camptower/dependency-graph/sbom` automatisch eine statische SPDX-2.3-Übersicht der Manifestdateien bereit. Sie enthält jedoch Entwicklungs- und Testabhängigkeiten (`requirements-dev.txt`, `@playwright/test`, GitHub Actions), löst nicht gepinnte Python-Versionen nur als `null` auf und erfasst keine OS-Pakete der Container.
- **Container-SBOMs (Produktionsauslieferung):** BuildKit (`sbom: true` in `docker/build-push-action`) erzeugt direkt beim Container-Build aus dem finalen Stage jeweils eine SPDX-2.3-SBOM pro Zielarchitektur (`linux/amd64` und `linux/arm64`) für beide produktiv ausgelieferten Images:
  - `ghcr.io/camptower/camptower` (`Dockerfile`: Debian-Basis `python:3.13-slim` + installiertes `/opt/venv` aus `requirements.txt` inkl. transitiver Python-Abhängigkeiten; keine Node-Laufzeitabhängigkeiten)
  - `ghcr.io/camptower/camptower-updater` (`Dockerfile.updater`: Alpine-Basis `python:3.13-alpine` + `postgresql-client` + `requirements-updater.txt` inkl. transitiver Abhängigkeiten)
- **Keine redundanten Scanner:** Trivy in `.github/workflows/security.yml` bleibt ausschließlich der Vulnerability-Scanner für das Repository. Für SBOMs wird ausschließlich die eingebaute BuildKit-SBOM-Erzeugung genutzt; es werden keine zusätzlichen kostenpflichtigen Dienste und keine erweiterten Workflow-Berechtigungen eingeführt.

## Zuordnung zu Version, Revision und Image-Digest

1. **In GHCR (OCI-Attestierung):** BuildKit legt die SPDX-2.3-SBOM als in-toto-Attestierungsmanifest (`application/vnd.in-toto+json`, `predicateType: https://spdx.dev/Document`) direkt im Multi-Architektur-OCI-Image-Index ab (`vnd.docker.reference.type=attestation-manifest`, `vnd.docker.reference.digest=<plattform-digest>`). Da `docker.yml` und `release.yml` den unveränderten Image-Index per `docker buildx imagetools create` weiterreichen, bleiben die SBOM-Attestierungen unter `<sha>`, `staging-<sha>`, `latest`, `prod-<sha>` und `prod` unverändert am selben Digest erhalten.
2. **In GitHub Actions (CI-Artefakte & Job-Summary):**
   - `docker-test` (PRs und `main`): erzeugt eine lokale `linux/amd64`-OCI-Probe (`--sbom=true --output type=oci`), prüft Struktur, Vollständigkeit und Abwesenheit von Dev-Paketen über `scripts/sbom.py verify-oci` und legt `container-sbom-probe` für 7 Tage ab.
   - `docker-publish` (`main` nach erfolgreichem `Tests`-Lauf): prüft die veröffentlichten Multi-Architektur-Images über `scripts/sbom.py verify-registry` **vor** der Promotion von `:latest` und archiviert `container-sboms-<sha>` für 90 Tage.
   - `release.yml` (manuelle Produktions-Promotion): prüft die SBOM-Attestierungen für `linux/amd64` und `linux/arm64` **vor** dem Umschalten von `:prod` und archiviert `production-sboms-<sha>` für 90 Tage.
   - Jedes Artefakt enthält die extrahierten `*.spdx.json`-Dateien sowie `sbom-manifest.json` mit `version` (`APP_VERSION`), `revision` (40-stelliger Git-SHA), `created`, `repository`, `index_digest`, Plattform-`image_digest`, `attestation_digest`, Paketanzahlen und `spdx_sha256`.

## Betrieb: SBOM abrufen und prüfen

### 1. SBOM direkt aus GHCR für einen bestimmten Digest abrufen

```bash
DIGEST="$(docker buildx imagetools inspect ghcr.io/camptower/camptower:prod --format '{{.Manifest.Digest}}')"
docker buildx imagetools inspect "ghcr.io/camptower/camptower@$DIGEST" --format '{{json .SBOM}}' \
  | jq '."linux/amd64".SPDX' > camptower-amd64.spdx.json
```

### 2. Veröffentlichtes Image-Paar reproduzierbar prüfen

```bash
APP_DIGEST="$(docker buildx imagetools inspect ghcr.io/camptower/camptower:prod --format '{{.Manifest.Digest}}')"
UPDATER_DIGEST="$(docker buildx imagetools inspect ghcr.io/camptower/camptower-updater:prod --format '{{.Manifest.Digest}}')"
python3 scripts/sbom.py verify-registry \
  --version "<APP_VERSION>" \
  --revision "<40-stelliger-git-sha>" \
  --created "<ISO-8601-zeitstempel>" \
  --image "app=ghcr.io/camptower/camptower@$APP_DIGEST" \
  --image "updater=ghcr.io/camptower/camptower-updater@$UPDATER_DIGEST" \
  --platforms linux/amd64,linux/arm64 \
  --output-dir ./sbom-out
```

### 3. Einzelne SPDX-Datei gegen die Produktions-Manifeste prüfen

```bash
python3 scripts/sbom.py validate-file --target app --file camptower-amd64.spdx.json
```

### 4. Lokale OCI-Probe prüfen (ohne Registry-Push)

```bash
docker buildx build --sbom=true --provenance=false --platform linux/amd64 \
  --output type=oci,dest=/tmp/app.oci.tar .
docker buildx build --sbom=true --provenance=false --platform linux/amd64 \
  --output type=oci,dest=/tmp/updater.oci.tar --file Dockerfile.updater .
python3 scripts/sbom.py verify-oci \
  --version "$(git rev-list --first-parent --count HEAD)" \
  --revision "$(git rev-parse HEAD)" \
  --created "$(git show -s --format=%cI HEAD)" \
  --oci "app=ghcr.io/camptower/camptower=/tmp/app.oci.tar" \
  --oci "updater=ghcr.io/camptower/camptower-updater=/tmp/updater.oci.tar" \
  --platforms linux/amd64 \
  --output-dir /tmp/sbom-probe
```

## Grenzen

- **Drittanbieter-Datenbankimage:** `postgres:16-alpine` wird unverändert aus dem Upstream-Registry-Image bezogen und nicht von CampTower gebaut; dessen SBOM liegt beim Upstream-Maintainer.
- **Dev-Preview-Images (`:dev`):** PR-Vorschau-Images in `docker-publish-dev` nutzen klassisches `docker load`/`docker push` ohne OCI-Attestierungen; die SBOM-Gültigkeit auf PRs wird stattdessen im lesenden Job `docker-test` per OCI-Export geprüft.
- **Kryptografische Signatur (Cosign / GitHub Artifact Attestations):** BuildKit-OCI-SBOMs sind über SHA-256-Digests im OCI-Image-Index gebunden, aber nicht zusätzlich per OIDC/Sigstore signiert. Eine kryptografische Signierung (z. B. `actions/attest-sbom` mit `id-token: write` und `attestations: write`) bleibt eine bewusste spätere Ausbaustufe, um die bestehenden minimalen Workflow-Berechtigungen nicht auszuweiten.
