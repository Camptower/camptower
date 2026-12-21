"""Extract, verify, and summarize BuildKit SPDX 2.3 container SBOMs.

Supports two verified sources using the Python standard library only:
- ``verify-oci``: reads OCI Image Layout tar archives produced by
  ``docker buildx build --sbom=true --output type=oci,dest=...``.
- ``verify-registry``: inspects published OCI Image Indexes in GHCR via
  ``docker buildx imagetools inspect``.
- ``validate-file``: validates an individual SPDX 2.3 JSON file against the
  repository's production and dev dependency manifests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PEP503_RE = re.compile(r"[-_.]+")
REQ_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
SPDX_PREDICATE_TYPE = "https://spdx.dev/Document"
OCI_INDEX_MEDIA_TYPES = {
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
}
INVALID_VERSIONS = {"", "noassertion", "none", "unknown"}


class SbomValidationError(ValueError):
    """Raised when an OCI attestation, digest binding, or SPDX SBOM is invalid."""


@dataclass(frozen=True)
class TargetPolicy:
    """Validation policy for a delivered CampTower container image."""

    target: str
    requirements_file: Path
    expected_os_purl_type: str
    required_os_substring: str | None = None


@dataclass(frozen=True)
class SpdxStats:
    """Summary metrics returned for a validated SPDX document."""

    spdx_version: str
    package_count: int
    pypi_package_count: int
    os_package_count: int
    direct_requirements_verified: list[str]


def normalize_pypi_name(name: str) -> str:
    """Normalize a Python distribution name according to PEP 503."""
    return PEP503_RE.sub("-", name.strip()).lower()


def parse_requirements_file(path: Path) -> set[str]:
    """Return normalized direct package names declared in a requirements file.

    Options such as ``-r`` includes and comments are ignored so callers can
    compare direct requirements per manifest cleanly.
    """
    names: set[str] = set()
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = REQ_NAME_RE.match(line)
        if not match:
            raise SbomValidationError(f"Unparseable requirement line in {path}: {raw_line!r}")
        names.add(normalize_pypi_name(match.group(1)))
    return names


def load_dev_only_packages(repo_root: Path = ROOT) -> tuple[set[str], set[str]]:
    """Return ``(dev_only_pypi, dev_only_npm)`` package sets that must stay out of prod images."""
    prod_pypi = parse_requirements_file(repo_root / "requirements.txt") | parse_requirements_file(
        repo_root / "requirements-updater.txt"
    )
    dev_pypi = parse_requirements_file(repo_root / "requirements-dev.txt") - prod_pypi

    package_json = json.loads((repo_root / "package.json").read_text(encoding="utf-8"))
    prod_npm = set(package_json.get("dependencies", {}) or {})
    dev_npm = {name.lower() for name in (package_json.get("devDependencies", {}) or {}) if name not in prod_npm}
    return dev_pypi, dev_npm


def target_policy(target: str, repo_root: Path = ROOT) -> TargetPolicy:
    """Return the validation policy for ``app`` or ``updater``."""
    policies = {
        "app": TargetPolicy(
            target="app",
            requirements_file=repo_root / "requirements.txt",
            expected_os_purl_type="deb",
        ),
        "updater": TargetPolicy(
            target="updater",
            requirements_file=repo_root / "requirements-updater.txt",
            expected_os_purl_type="apk",
            required_os_substring="postgresql",
        ),
    }
    if target not in policies:
        raise SbomValidationError(f"Unsupported SBOM target {target!r}; expected one of: {', '.join(sorted(policies))}")
    return policies[target]


def _extract_purls(package: dict[str, Any]) -> list[str]:
    refs = package.get("externalRefs")
    if not isinstance(refs, list):
        return []
    purls: list[str] = []
    for ref in refs:
        if isinstance(ref, dict) and ref.get("referenceType") == "purl":
            locator = ref.get("referenceLocator")
            if isinstance(locator, str) and locator.startswith("pkg:"):
                purls.append(locator)
    return purls


def _parse_purl(purl: str) -> tuple[str, str]:
    """Return ``(purl_type, decoded_name)`` for a Package URL."""
    body = purl[4:]
    if "/" not in body:
        return "", ""
    purl_type, remainder = body.split("/", 1)
    remainder = remainder.split("?", 1)[0].split("#", 1)[0]
    name_part = remainder.rsplit("@", 1)[0] if "@" in remainder else remainder
    return purl_type.lower(), unquote(name_part).lower()


def validate_spdx_document(spdx: Any, *, target: str, repo_root: Path = ROOT) -> SpdxStats:
    """Validate an SPDX 2.3 JSON document for structure, completeness, and prod purity."""
    if not isinstance(spdx, dict):
        raise SbomValidationError("SPDX document must be a JSON object.")

    spdx_version = spdx.get("spdxVersion")
    if not isinstance(spdx_version, str) or not spdx_version.startswith("SPDX-2."):
        raise SbomValidationError(f"Unsupported or missing spdxVersion: {spdx_version!r}")
    if spdx.get("dataLicense") != "CC0-1.0":
        raise SbomValidationError(f"Invalid SPDX dataLicense: {spdx.get('dataLicense')!r}")
    if spdx.get("SPDXID") != "SPDXRef-DOCUMENT":
        raise SbomValidationError(f"Invalid SPDX document SPDXID: {spdx.get('SPDXID')!r}")
    for field in ("name", "documentNamespace"):
        value = spdx.get(field)
        if not isinstance(value, str) or not value.strip():
            raise SbomValidationError(f"Missing required SPDX field: {field}")

    creation_info = spdx.get("creationInfo")
    if not isinstance(creation_info, dict):
        raise SbomValidationError("Missing SPDX creationInfo object.")
    created = creation_info.get("created")
    creators = creation_info.get("creators")
    if not isinstance(created, str) or not created.strip():
        raise SbomValidationError("Missing SPDX creationInfo.created timestamp.")
    if not isinstance(creators, list) or not creators or not all(isinstance(c, str) and c.strip() for c in creators):
        raise SbomValidationError("Missing SPDX creationInfo.creators entries.")

    packages = spdx.get("packages")
    if not isinstance(packages, list) or not packages:
        raise SbomValidationError("SPDX document contains no packages.")

    policy = target_policy(target, repo_root=repo_root)
    required_pypi = parse_requirements_file(policy.requirements_file)
    dev_only_pypi, dev_only_npm = load_dev_only_packages(repo_root=repo_root)

    pypi_versions: dict[str, set[str]] = {}
    os_packages: list[str] = []
    leaked_dev_packages: set[str] = set()

    for pkg in packages:
        if not isinstance(pkg, dict):
            raise SbomValidationError("SPDX packages list contains a non-object entry.")
        spdx_id = pkg.get("SPDXID")
        name = pkg.get("name")
        if not isinstance(spdx_id, str) or not spdx_id.strip():
            raise SbomValidationError("SPDX package is missing SPDXID.")
        if not isinstance(name, str) or not name.strip():
            raise SbomValidationError(f"SPDX package {spdx_id} is missing name.")

        raw_version = pkg.get("versionInfo")
        version = raw_version.strip() if isinstance(raw_version, str) else ""
        has_concrete_version = version.lower() not in INVALID_VERSIONS

        purls = _extract_purls(pkg)
        for purl in purls:
            purl_type, purl_name = _parse_purl(purl)
            if purl_type == "pypi":
                normalized = normalize_pypi_name(purl_name.rsplit("/", 1)[-1] or name)
                versions = pypi_versions.setdefault(normalized, set())
                if has_concrete_version:
                    versions.add(version)
                if normalized in dev_only_pypi:
                    leaked_dev_packages.add(normalized)
            elif purl_type == policy.expected_os_purl_type:
                os_name = purl_name.rsplit("/", 1)[-1] or name.lower()
                if has_concrete_version:
                    os_packages.append(os_name)
            elif purl_type == "npm":
                if purl_name in dev_only_npm or name.lower() in dev_only_npm:
                    leaked_dev_packages.add(purl_name if purl_name in dev_only_npm else name.lower())

        # Also catch un-PURLed dev leaks by package name when clearly matching a dev-only npm package.
        if name.lower() in dev_only_npm:
            leaked_dev_packages.add(name.lower())

    missing_deps = sorted(dep for dep in required_pypi if dep not in pypi_versions)
    if missing_deps:
        raise SbomValidationError(
            f"Target {target!r} SBOM is missing required production dependencies: {', '.join(missing_deps)}"
        )

    unversioned_deps = sorted(dep for dep in required_pypi if not pypi_versions.get(dep))
    if unversioned_deps:
        raise SbomValidationError(
            f"Target {target!r} SBOM lacks resolved versionInfo for production dependencies: "
            f"{', '.join(unversioned_deps)}"
        )

    if not os_packages:
        raise SbomValidationError(
            f"Target {target!r} SBOM contains no versioned {policy.expected_os_purl_type!r} OS packages."
        )

    if policy.required_os_substring and not any(policy.required_os_substring in pkg for pkg in os_packages):
        raise SbomValidationError(
            f"Target {target!r} SBOM is missing expected {policy.required_os_substring!r} OS package."
        )

    if leaked_dev_packages:
        raise SbomValidationError(
            f"Target {target!r} SBOM contains non-production dev dependencies: {', '.join(sorted(leaked_dev_packages))}"
        )

    return SpdxStats(
        spdx_version=spdx_version,
        package_count=len(packages),
        pypi_package_count=len(pypi_versions),
        os_package_count=len(os_packages),
        direct_requirements_verified=sorted(required_pypi),
    )


def _format_platform(platform: dict[str, Any] | None) -> str | None:
    if not isinstance(platform, dict):
        return None
    os_name = platform.get("os")
    arch = platform.get("architecture")
    if not isinstance(os_name, str) or not isinstance(arch, str) or os_name == "unknown" or arch == "unknown":
        return None
    variant = platform.get("variant")
    if isinstance(variant, str) and variant:
        return f"{os_name}/{arch}/{variant}"
    return f"{os_name}/{arch}"


def _parse_oci_index_bindings(index_doc: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """Return ``(platform_to_image_digest, image_digest_to_attestation_digest)`` from an OCI index."""
    manifests = index_doc.get("manifests")
    if not isinstance(manifests, list) or not manifests:
        raise SbomValidationError("OCI image index contains no manifests.")

    platform_digests: dict[str, str] = {}
    attestation_by_image: dict[str, str] = {}

    for entry in manifests:
        if not isinstance(entry, dict):
            continue
        digest = entry.get("digest")
        if not isinstance(digest, str) or not SHA256_DIGEST_RE.fullmatch(digest):
            raise SbomValidationError(f"OCI manifest entry has invalid digest: {digest!r}")
        annotations = entry.get("annotations") if isinstance(entry.get("annotations"), dict) else {}
        if annotations.get("vnd.docker.reference.type") == "attestation-manifest":
            ref_digest = annotations.get("vnd.docker.reference.digest")
            if not isinstance(ref_digest, str) or not SHA256_DIGEST_RE.fullmatch(ref_digest):
                raise SbomValidationError(
                    f"Attestation manifest {digest} has invalid vnd.docker.reference.digest: {ref_digest!r}"
                )
            attestation_by_image[ref_digest] = digest
            continue
        platform_str = _format_platform(entry.get("platform"))
        if platform_str:
            platform_digests[platform_str] = digest

    return platform_digests, attestation_by_image


def _read_tar_member(archive: tarfile.TarFile, name: str) -> bytes:
    candidates = [name, f"./{name}"]
    for candidate in candidates:
        try:
            member = archive.getmember(candidate)
        except KeyError:
            continue
        extracted = archive.extractfile(member)
        if extracted is None:
            raise SbomValidationError(f"OCI archive member {name!r} is not a regular file.")
        return extracted.read()
    raise SbomValidationError(f"OCI archive is missing required entry: {name}")


def _read_verified_blob(archive: tarfile.TarFile, digest: str) -> bytes:
    if not SHA256_DIGEST_RE.fullmatch(digest):
        raise SbomValidationError(f"Invalid OCI blob digest: {digest!r}")
    hex_digest = digest.split(":", 1)[1]
    data = _read_tar_member(archive, f"blobs/sha256/{hex_digest}")
    actual = f"sha256:{hashlib.sha256(data).hexdigest()}"
    if actual != digest:
        raise SbomValidationError(f"OCI blob digest mismatch for {digest}: actual {actual}")
    return data


def _write_spdx_artifact(output_dir: Path, *, target: str, platform: str, spdx: dict[str, Any]) -> tuple[str, str]:
    safe_platform = platform.replace("/", "-")
    filename = f"{target}-{safe_platform}.spdx.json"
    rendered = json.dumps(spdx, indent=2, sort_keys=True) + "\n"
    raw = rendered.encode("utf-8")
    (output_dir / filename).write_bytes(raw)
    return filename, hashlib.sha256(raw).hexdigest()


def verify_oci_archive(
    *,
    target: str,
    repository: str,
    archive_path: Path,
    platforms: list[str],
    output_dir: Path,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Extract and validate SPDX 2.3 SBOM attestations from a BuildKit OCI tar archive."""
    if not archive_path.is_file():
        raise SbomValidationError(f"OCI archive does not exist: {archive_path}")

    with tarfile.open(archive_path, "r") as archive:
        layout = json.loads(_read_tar_member(archive, "oci-layout").decode("utf-8"))
        if layout.get("imageLayoutVersion") != "1.0.0":
            raise SbomValidationError(f"Unsupported OCI layout version: {layout!r}")

        outer_index_bytes = _read_tar_member(archive, "index.json")
        outer_index = json.loads(outer_index_bytes.decode("utf-8"))
        outer_manifests = outer_index.get("manifests")
        if not isinstance(outer_manifests, list) or not outer_manifests:
            raise SbomValidationError("OCI index.json contains no manifests.")

        if len(outer_manifests) == 1 and outer_manifests[0].get("mediaType") in OCI_INDEX_MEDIA_TYPES:
            index_digest = outer_manifests[0]["digest"]
            index_doc = json.loads(_read_verified_blob(archive, index_digest).decode("utf-8"))
        else:
            index_digest = f"sha256:{hashlib.sha256(outer_index_bytes).hexdigest()}"
            index_doc = outer_index

        platform_digests, attestation_by_image = _parse_oci_index_bindings(index_doc)
        platform_records: list[dict[str, Any]] = []

        for platform in platforms:
            image_digest = platform_digests.get(platform)
            if not image_digest:
                raise SbomValidationError(f"OCI archive for {target!r} is missing platform {platform!r}.")
            attestation_digest = attestation_by_image.get(image_digest)
            if not attestation_digest:
                raise SbomValidationError(
                    f"OCI archive for {target!r} ({platform}) is missing an attestation manifest "
                    f"referencing image digest {image_digest}."
                )

            att_manifest = json.loads(_read_verified_blob(archive, attestation_digest).decode("utf-8"))
            layers = att_manifest.get("layers")
            if not isinstance(layers, list):
                raise SbomValidationError(f"Attestation manifest {attestation_digest} has no layers.")
            sbom_layer = next(
                (
                    layer
                    for layer in layers
                    if isinstance(layer, dict)
                    and layer.get("mediaType") == "application/vnd.in-toto+json"
                    and isinstance(layer.get("annotations"), dict)
                    and layer["annotations"].get("in-toto.io/predicate-type") == SPDX_PREDICATE_TYPE
                ),
                None,
            )
            if sbom_layer is None:
                raise SbomValidationError(
                    f"Attestation manifest {attestation_digest} for {target!r} ({platform}) has no SPDX layer."
                )

            statement = json.loads(_read_verified_blob(archive, sbom_layer["digest"]).decode("utf-8"))
            if statement.get("predicateType") != SPDX_PREDICATE_TYPE:
                raise SbomValidationError(
                    f"Unexpected in-toto predicateType in {sbom_layer['digest']}: {statement.get('predicateType')!r}"
                )
            spdx = statement.get("predicate")
            stats = validate_spdx_document(spdx, target=target, repo_root=repo_root)
            filename, spdx_sha256 = _write_spdx_artifact(output_dir, target=target, platform=platform, spdx=spdx)
            platform_records.append(
                {
                    "platform": platform,
                    "image_digest": image_digest,
                    "attestation_digest": attestation_digest,
                    "spdx_version": stats.spdx_version,
                    "spdx_file": filename,
                    "spdx_sha256": spdx_sha256,
                    "package_count": stats.package_count,
                    "pypi_package_count": stats.pypi_package_count,
                    "os_package_count": stats.os_package_count,
                    "direct_requirements_verified": stats.direct_requirements_verified,
                }
            )

    return {
        "target": target,
        "repository": repository,
        "index_digest": index_digest,
        "platforms": platform_records,
    }


def _run_imagetools_inspect(reference: str, extra_args: list[str]) -> Any:
    result = subprocess.run(
        ["docker", "buildx", "imagetools", "inspect", reference, *extra_args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SbomValidationError(
            f"docker buildx imagetools inspect failed for {reference}: {result.stderr.strip() or result.stdout.strip()}"
        )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SbomValidationError(f"Invalid JSON returned by imagetools inspect for {reference}: {exc}") from None


def _extract_spdx_for_platform(sbom_payload: Any, *, platform: str, single_platform_fallback: bool) -> Any:
    if not isinstance(sbom_payload, dict):
        raise SbomValidationError("Registry SBOM inspection did not return a JSON object.")
    entry = sbom_payload.get(platform)
    if isinstance(entry, dict) and "SPDX" in entry:
        return entry["SPDX"]
    if single_platform_fallback and "SPDX" in sbom_payload:
        return sbom_payload["SPDX"]
    raise SbomValidationError(f"Registry SBOM inspection is missing SPDX payload for platform {platform!r}.")


def verify_registry_image(
    *,
    target: str,
    reference: str,
    platforms: list[str],
    output_dir: Path,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Verify and extract SPDX 2.3 SBOM attestations from a digest-pinned OCI registry reference."""
    if "@" not in reference:
        raise SbomValidationError(f"Registry reference must be digest-pinned (<repo>@sha256:...): {reference!r}")
    repository, index_digest = reference.rsplit("@", 1)
    if not repository or not SHA256_DIGEST_RE.fullmatch(index_digest):
        raise SbomValidationError(f"Registry reference has an invalid sha256 digest: {reference!r}")

    raw_index = _run_imagetools_inspect(reference, ["--raw"])
    platform_digests, attestation_by_image = _parse_oci_index_bindings(raw_index)
    sbom_payload = _run_imagetools_inspect(reference, ["--format", "{{json .SBOM}}"])

    platform_records: list[dict[str, Any]] = []
    single_platform = len(platforms) == 1
    for platform in platforms:
        image_digest = platform_digests.get(platform)
        if not image_digest:
            raise SbomValidationError(f"Published image index {reference} is missing platform {platform!r}.")
        attestation_digest = attestation_by_image.get(image_digest)
        if not attestation_digest:
            raise SbomValidationError(
                f"Published image index {reference} ({platform}) is missing an attestation manifest "
                f"referencing image digest {image_digest}."
            )
        spdx = _extract_spdx_for_platform(sbom_payload, platform=platform, single_platform_fallback=single_platform)
        stats = validate_spdx_document(spdx, target=target, repo_root=repo_root)
        filename, spdx_sha256 = _write_spdx_artifact(output_dir, target=target, platform=platform, spdx=spdx)
        platform_records.append(
            {
                "platform": platform,
                "image_digest": image_digest,
                "attestation_digest": attestation_digest,
                "spdx_version": stats.spdx_version,
                "spdx_file": filename,
                "spdx_sha256": spdx_sha256,
                "package_count": stats.package_count,
                "pypi_package_count": stats.pypi_package_count,
                "os_package_count": stats.os_package_count,
                "direct_requirements_verified": stats.direct_requirements_verified,
            }
        )

    return {
        "target": target,
        "repository": repository,
        "index_digest": index_digest,
        "platforms": platform_records,
    }


def render_markdown_summary(manifest: dict[str, Any]) -> str:
    """Render a compact Markdown audit table suitable for ``GITHUB_STEP_SUMMARY``."""
    lines = [
        "## Container SBOM Verification (SPDX 2.3)",
        "",
        f"- **Version:** `{manifest['version']}`",
        f"- **Revision:** `{manifest['revision']}`",
        f"- **Created:** `{manifest['created']}`",
        f"- **Source:** `{manifest['source']}`",
        "",
        "| Image | Index Digest | Platform | Platform Digest | Packages (PyPI / OS) | File |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for image in manifest["images"]:
        for plat in image["platforms"]:
            lines.append(
                f"| `{image['repository']}` | `{image['index_digest']}` | `{plat['platform']}` "
                f"| `{plat['image_digest']}` | {plat['package_count']} "
                f"({plat['pypi_package_count']} / {plat['os_package_count']}) | `{plat['spdx_file']}` |"
            )
    lines.append("")
    return "\n".join(lines)


def _validate_metadata(version: str, revision: str, created: str) -> None:
    if not version.strip():
        raise SbomValidationError("Build version must not be empty.")
    if not COMMIT_SHA_RE.fullmatch(revision):
        raise SbomValidationError(f"Revision must be a 40-character lowercase Git SHA: {revision!r}")
    if not created.strip():
        raise SbomValidationError("Created timestamp must not be empty.")


def _parse_platforms(raw: str) -> list[str]:
    platforms = [item.strip() for item in raw.split(",") if item.strip()]
    if not platforms:
        raise SbomValidationError("At least one platform must be specified.")
    return platforms


def _parse_oci_spec(spec: str) -> tuple[str, str, Path]:
    parts = spec.split("=", 2)
    if len(parts) != 3 or not all(parts):
        raise SbomValidationError(f"Invalid --oci specification {spec!r}; expected <target>=<repository>=<tar_path>.")
    return parts[0], parts[1], Path(parts[2])


def _parse_image_spec(spec: str) -> tuple[str, str]:
    parts = spec.split("=", 1)
    if len(parts) != 2 or not all(parts):
        raise SbomValidationError(f"Invalid --image specification {spec!r}; expected <target>=<repo>@sha256:....")
    return parts[0], parts[1]


def _write_manifest_and_summary(
    *,
    output_dir: Path,
    source: str,
    version: str,
    revision: str,
    created: str,
    images: list[dict[str, Any]],
    summary_file: Path | None,
) -> dict[str, Any]:
    manifest = {
        "schema_version": 1,
        "format": "SPDX-2.3",
        "source": source,
        "version": version,
        "revision": revision,
        "created": created,
        "images": images,
    }
    (output_dir / "sbom-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if summary_file is not None:
        summary_file.parent.mkdir(parents=True, exist_ok=True)
        with summary_file.open("a", encoding="utf-8") as handle:
            handle.write(render_markdown_summary(manifest))
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract and verify CampTower SPDX 2.3 container SBOMs.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    oci_parser = subparsers.add_parser("verify-oci", help="Extract and validate SBOMs from OCI layout tar archives.")
    oci_parser.add_argument("--version", required=True)
    oci_parser.add_argument("--revision", required=True)
    oci_parser.add_argument("--created", required=True)
    oci_parser.add_argument("--oci", action="append", required=True, help="<target>=<repository>=<tar_path>")
    oci_parser.add_argument("--platforms", required=True, help="Comma-separated platforms, e.g. linux/amd64")
    oci_parser.add_argument("--output-dir", required=True, type=Path)
    oci_parser.add_argument("--summary-file", type=Path)

    reg_parser = subparsers.add_parser("verify-registry", help="Extract and validate SBOMs from GHCR image indexes.")
    reg_parser.add_argument("--version", required=True)
    reg_parser.add_argument("--revision", required=True)
    reg_parser.add_argument("--created", required=True)
    reg_parser.add_argument("--image", action="append", required=True, help="<target>=<repository>@sha256:...")
    reg_parser.add_argument(
        "--platforms", required=True, help="Comma-separated platforms, e.g. linux/amd64,linux/arm64"
    )
    reg_parser.add_argument("--output-dir", required=True, type=Path)
    reg_parser.add_argument("--summary-file", type=Path)

    file_parser = subparsers.add_parser("validate-file", help="Validate a standalone SPDX 2.3 JSON file.")
    file_parser.add_argument("--target", required=True, choices=["app", "updater"])
    file_parser.add_argument("--file", required=True, type=Path)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning 0 on success and 1 on validation failure."""
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "validate-file":
            spdx = json.loads(args.file.read_text(encoding="utf-8"))
            stats = validate_spdx_document(spdx, target=args.target)
            print(
                f"OK {args.target}: {stats.spdx_version}, {stats.package_count} packages "
                f"({stats.pypi_package_count} PyPI, {stats.os_package_count} OS)"
            )
            return 0

        _validate_metadata(args.version, args.revision, args.created)
        platforms = _parse_platforms(args.platforms)
        args.output_dir.mkdir(parents=True, exist_ok=True)

        if args.command == "verify-oci":
            images = [
                verify_oci_archive(
                    target=target,
                    repository=repository,
                    archive_path=archive_path,
                    platforms=platforms,
                    output_dir=args.output_dir,
                )
                for target, repository, archive_path in (_parse_oci_spec(spec) for spec in args.oci)
            ]
            _write_manifest_and_summary(
                output_dir=args.output_dir,
                source="oci-layout",
                version=args.version,
                revision=args.revision,
                created=args.created,
                images=images,
                summary_file=args.summary_file,
            )
            return 0

        if args.command == "verify-registry":
            images = [
                verify_registry_image(
                    target=target,
                    reference=reference,
                    platforms=platforms,
                    output_dir=args.output_dir,
                )
                for target, reference in (_parse_image_spec(spec) for spec in args.image)
            ]
            _write_manifest_and_summary(
                output_dir=args.output_dir,
                source="oci-registry",
                version=args.version,
                revision=args.revision,
                created=args.created,
                images=images,
                summary_file=args.summary_file,
            )
            return 0
    except (SbomValidationError, OSError, json.JSONDecodeError, tarfile.TarError) as exc:
        print(f"SBOM verification failed: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
