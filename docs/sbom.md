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
2. **Vollständige Verifikationskette (`scripts/sbom.py`):**
   - **OCI-Digest-Kette:** `verify-oci` und `verify-registry` prüfen ausgehend vom OCI-Image-Index jede geforderte Plattform (`linux/amd64`, `linux/arm64`) eindeutig (keine doppelten Plattform- oder konkurrierenden SPDX-Attestierungsmanifeste, genau ein SPDX-in-toto-Layer pro Plattform). In `verify-registry` werden rohe OCI-Manifeste über `docker buildx imagetools inspect --raw` gelesen und die zugehörigen Config- und SPDX-Blobs direkt über die OCI-Distribution-v2-Blob-API (`GET /v2/<repo>/blobs/<digest>`) abgerufen sowie per SHA-256 gegen ihren Manifest-Digest geprüft.
   - **in-toto-Statement & Subject-Prüfung:** Geprüft werden `_type` (`Statement/v0.1` oder `v1`), `predicateType == https://spdx.dev/Document` und eine nicht-leere `subject`-Liste. Whole-Image-Subjects (`_`, `pkg:docker/...`, Repository-Name) müssen exakt zum Plattform-Image-Digest (und bei `?platform=...` zur Zielplattform) passen; BuildKit-Objekt-Subjects sind ausschließlich für reale Objekte (`config.digest` oder `layers[].digest`) desselben Plattform-Image-Manifests zulässig.
   - **Plattform-Config-Labels:** Für jede geprüfte Plattform wird der SHA-256-verifizierte OCI-Image-Config-Blob ausgelesen. `org.opencontainers.image.revision` (40-stelliger Git-SHA) und `org.opencontainers.image.created` müssen auf **jeder** Plattform für `app` und `updater` exakt mit den erwarteten Build-Metadaten übereinstimmen; `org.opencontainers.image.version` muss auf jeder Plattform von `app` (und falls vorhanden auch auf `updater`) übereinstimmen. Platzhalterwerte wie `unknown` oder `development` werden zurückgewiesen.
   - **SPDX-2.3-Inhalt, Dev-Ausschluss und PEP-440-Constraints:** Akzeptiert wird ausschließlich `spdxVersion == "SPDX-2.3"`. Alle direkten Produktionsabhängigkeiten aus `requirements.txt` bzw. `requirements-updater.txt` müssen mit konkreter `versionInfo` vorhanden sein **und** ihre deklarierten PEP-440-Versionsbedingungen erfüllen (z. B. exakte Pins wie `gunicorn==27.0.1` und Bereiche wie `Django>=6.1.4,<6.2` oder `cryptography>=51.0.1,<52`). Als Top-Level-PyPI-Distributionen zählen ausschließlich `pkg:pypi`-PURLs ohne `#subpath` und ohne Namespace (Qualifier wie `?file_name=...` von `auditwheel` bleiben zulässig); über PEP 770 eingebettete Wheel-Subkomponenten mit `#subpath` oder Namespace (z. B. gevendorisierte C-Bibliotheken wie `raqm` oder `fribidi-shim` in `pillow`) überschreiben die Top-Level-Versionsprüfung nicht. Entwicklungsabhängigkeiten aus `requirements-dev.txt` und `package.json` (`devDependencies`) werden dennoch für **jede** Komponente (inklusive Subkomponenten-PURLs und PEP-503-normalisierter Paketnamen ohne PURL) abgewiesen; zusätzlich werden versionierte OS-Pakete (`deb` bzw. `apk` inkl. `postgresql`) erzwungen.
3. **In GitHub Actions (CI-Artefakte & Job-Summary):**
   - `docker-test` (PRs und `main`): erzeugt eine lokale `linux/amd64`-OCI-Probe (`--sbom=true --output type=oci`), prüft Digest-Kette, Labels, Struktur, PEP-440-Constraints und Abwesenheit von Dev-Paketen über `scripts/sbom.py verify-oci` und legt `container-sbom-probe` für 7 Tage ab.
   - `docker-publish` (`main` nach erfolgreichem `Tests`-Lauf): prüft die temporär gebauten Multi-Architektur-Images (`linux/amd64,linux/arm64`) über `scripts/sbom.py verify-registry` und archiviert `container-sboms-<sha>` (90 Tage) **vor** der Veröffentlichung der finalen Tags (`<sha>`, `staging-<sha>`) und der Digest-gepinnten `:latest`-Promotion.
   - `release.yml` (manuelle Produktions-Promotion): prüft die Revisionen und SBOM-Attestierungen für `linux/amd64` und `linux/arm64`, archiviert `production-sboms-<sha>` (90 Tage) **vor** dem Umschalten von `prod-<sha>`/`:prod` und bricht vor jedem Tag-Write ab, falls `:latest` vom verifizierten Digest abgewichen ist.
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
APP_VERSION="$(git rev-list --first-parent --count HEAD)"
APP_REVISION="$(git rev-parse HEAD)"
APP_BUILD_DATE="$(git show -s --format=%cI HEAD)"
APP_CHANGE="$(git log -1 --pretty=%s)"
APP_CHANGELOG="$(python3 scripts/build_changelog_manifest.py --max-bytes 60000)"
MIGRATION_MANIFEST="$(python3 scripts/build_migration_manifest.py | tr -d '\n')"

docker buildx build \
  --sbom=true \
  --provenance=false \
  --platform linux/amd64 \
  --tag ghcr.io/camptower/camptower:sbom-probe \
  --output type=oci,dest=/tmp/app.oci.tar \
  --build-arg "APP_VERSION=$APP_VERSION" \
  --build-arg "APP_REVISION=$APP_REVISION" \
  --build-arg "APP_BUILD_DATE=$APP_BUILD_DATE" \
  --build-arg "APP_CHANGE=$APP_CHANGE" \
  --build-arg "APP_CHANGELOG=$APP_CHANGELOG" \
  --build-arg "MIGRATION_MANIFEST=$MIGRATION_MANIFEST" \
  .

docker buildx build \
  --sbom=true \
  --provenance=false \
  --platform linux/amd64 \
  --tag ghcr.io/camptower/camptower-updater:sbom-probe \
  --output type=oci,dest=/tmp/updater.oci.tar \
  --build-arg "APP_REVISION=$APP_REVISION" \
  --build-arg "APP_BUILD_DATE=$APP_BUILD_DATE" \
  --build-arg "MIGRATION_MANIFEST=$MIGRATION_MANIFEST" \
  --file Dockerfile.updater \
  .

python3 scripts/sbom.py verify-oci \
  --version "$APP_VERSION" \
  --revision "$APP_REVISION" \
  --created "$APP_BUILD_DATE" \
  --oci "app=ghcr.io/camptower/camptower=/tmp/app.oci.tar" \
  --oci "updater=ghcr.io/camptower/camptower-updater=/tmp/updater.oci.tar" \
  --platforms linux/amd64 \
  --output-dir /tmp/sbom-probe
```

## Grenzen

- **Transitive Abhängigkeiten:** Direkte Python-Produktionsabhängigkeiten werden gegen ihre PEP-440-Constraints in `requirements.txt` bzw. `requirements-updater.txt` geprüft; transitive Python- und OS-Pakete werden in der Container-SBOM vollständig mit konkreten aufgelösten Versionen dokumentiert und gegen Dev-Leaks geprüft, sind aber nicht über eine separate Lockdatei vorgepinnt.
- **Drittanbieter-Datenbankimage:** `postgres:16-alpine` wird unverändert aus dem Upstream-Registry-Image bezogen und nicht von CampTower gebaut; dessen SBOM liegt beim Upstream-Maintainer.
- **Dev-Preview-Images (`:dev`):** PR-Vorschau-Images in `docker-publish-dev` nutzen klassisches `docker load`/`docker push` ohne OCI-Attestierungen; die SBOM-Gültigkeit auf PRs wird stattdessen im lesenden Job `docker-test` per OCI-Export geprüft.
- **Kryptografische Signatur (Cosign / GitHub Artifact Attestations):** BuildKit-OCI-SBOMs sind über SHA-256-Digests im OCI-Image-Index gebunden, aber nicht zusätzlich per OIDC/Sigstore signiert. Eine kryptografische Signierung (z. B. `actions/attest-sbom` mit `id-token: write` und `attestations: write`) bleibt eine bewusste spätere Ausbaustufe, um die bestehenden minimalen Workflow-Berechtigungen nicht auszuweiten.
