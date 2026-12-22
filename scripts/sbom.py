"""Extract, verify, and summarize BuildKit SPDX 2.3 container SBOMs.

Supports three verified modes using the Python standard library only:
- ``verify-oci``: reads OCI Image Layout tar archives produced by
  ``docker buildx build --sbom=true --output type=oci,dest=...`` and verifies
  the full digest chain (index -> platform manifest -> config & layers, plus
  index -> attestation manifest -> single SPDX layer -> SHA-256 verified blob
  -> in-toto statement & subject -> OCI Image Config labels -> SPDX 2.3).
- ``verify-registry``: inspects published OCI Image Indexes in a registry via
  ``docker buildx imagetools inspect --raw`` and fetches raw config and SPDX
  in-toto blobs directly via the OCI Distribution v2 blob API with SHA-256
  verification.
- ``validate-file``: validates an individual SPDX 2.3 JSON file against the
  repository's production PEP-440 constraints and dev-only exclusion manifests.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PEP503_RE = re.compile(r"[-_.]+")
REQ_LINE_RE = re.compile(r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)(?:\[([A-Za-z0-9._,\s-]+)\])?\s*(.*)$")
SPEC_CLAUSE_RE = re.compile(r"^(==|!=|>=|<=|>|<|~=)\s*([^\s,]+)$")
PEP440_VERSION_RE = re.compile(
    r"^v?"
    r"(?:(?P<epoch>[0-9]+)!)?"
    r"(?P<release>[0-9]+(?:\.[0-9]+)*)"
    r"(?P<pre>[-_.]?(?P<pre_l>alpha|a|beta|b|preview|pre|c|rc)[-_.]?(?P<pre_n>[0-9]+)?)?"
    r"(?P<post>(?:-(?P<post_n1>[0-9]+))|(?:[-_.]?(?P<post_l>post|rev|r)[-_.]?(?P<post_n2>[0-9]+)?))?"
    r"(?P<dev>[-_.]?(?P<dev_l>dev)[-_.]?(?P<dev_n>[0-9]+)?)?"
    r"(?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?$",
    re.IGNORECASE,
)
WWW_AUTH_PARAM_RE = re.compile(r'([A-Za-z0-9_-]+)=(?:"([^"]*)"|([^,\s]*))')

SPDX_VERSION_REQUIRED = "SPDX-2.3"
SPDX_PREDICATE_TYPE = "https://spdx.dev/Document"
IN_TOTO_STATEMENT_TYPES = {
    "https://in-toto.io/Statement/v0.1",
    "https://in-toto.io/Statement/v1",
}
OCI_INDEX_MEDIA_TYPES = {
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
}
INVALID_VERSIONS = {"", "noassertion", "none", "unknown"}
INVALID_BUILD_VERSIONS = {"", "unknown", "development"}
INVALID_CREATED_VALUES = {"", "unknown"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost"}
PRE_LABEL_MAP = {
    "a": "a",
    "alpha": "a",
    "b": "b",
    "beta": "b",
    "c": "rc",
    "pre": "rc",
    "preview": "rc",
    "rc": "rc",
}


class SbomValidationError(ValueError):
    """Raised when an OCI attestation, digest binding, label, or SPDX SBOM is invalid."""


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


@dataclass(frozen=True)
class Pep440Version:
    """Parsed PEP 440 version supporting canonical ordering and specifier evaluation."""

    raw: str
    epoch: int
    release: tuple[int, ...]
    release_trimmed: tuple[int, ...]
    pre: tuple[str, int] | None
    post: int | None
    dev: int | None
    local: tuple[tuple[int, int | str], ...] | None

    @property
    def is_prerelease(self) -> bool:
        return self.pre is not None or self.dev is not None

    @property
    def is_postrelease(self) -> bool:
        return self.post is not None

    @property
    def public_key(
        self,
    ) -> tuple[
        int,
        tuple[int, ...],
        tuple[int, str, int] | tuple[int],
        tuple[int, int] | tuple[int],
        tuple[int, int] | tuple[int],
    ]:
        """Return the PEP 440 public comparison key (excluding local label)."""
        if self.pre is None and self.post is None and self.dev is not None:
            pre_key: tuple[int, str, int] | tuple[int] = (-2,)
        elif self.pre is not None:
            pre_key = (-1, self.pre[0], self.pre[1])
        else:
            pre_key = (0,)

        post_key: tuple[int, int] | tuple[int] = (1, self.post) if self.post is not None else (0,)
        dev_key: tuple[int, int] | tuple[int] = (-1, self.dev) if self.dev is not None else (0,)
        return (self.epoch, self.release_trimmed, pre_key, post_key, dev_key)

    @property
    def full_key(self) -> tuple[Any, ...]:
        """Return the full PEP 440 comparison key including local segments."""
        return (*self.public_key, self.local or ())


@dataclass(frozen=True)
class VersionSpecifier:
    """Single PEP 440 specifier clause (e.g. ``>=6.1.4``, ``<6.2``, ``==27.0.1``)."""

    operator: str
    raw_version: str
    version: Pep440Version
    prefix_wildcard: bool = False

    def __str__(self) -> str:
        suffix = ".*" if self.prefix_wildcard else ""
        return f"{self.operator}{self.raw_version}{suffix}"


def _trim_release(release: tuple[int, ...]) -> tuple[int, ...]:
    trimmed = list(release)
    while len(trimmed) > 1 and trimmed[-1] == 0:
        trimmed.pop()
    return tuple(trimmed)


def parse_pep440_version(raw: str) -> Pep440Version:
    """Parse a PEP 440 version string or raise :class:`SbomValidationError`."""
    cleaned = raw.strip()
    match = PEP440_VERSION_RE.fullmatch(cleaned)
    if not match:
        raise SbomValidationError(f"Invalid PEP 440 version: {raw!r}")

    epoch = int(match.group("epoch") or "0")
    release = tuple(int(part) for part in match.group("release").split("."))
    release_trimmed = _trim_release(release)

    pre: tuple[str, int] | None = None
    if match.group("pre") is not None:
        pre_label = PRE_LABEL_MAP[match.group("pre_l").lower()]
        pre_num = int(match.group("pre_n") or "0")
        pre = (pre_label, pre_num)

    post: int | None = None
    if match.group("post") is not None:
        post_digits = match.group("post_n1") or match.group("post_n2") or "0"
        post = int(post_digits)

    dev: int | None = None
    if match.group("dev") is not None:
        dev = int(match.group("dev_n") or "0")

    local: tuple[tuple[int, int | str], ...] | None = None
    if match.group("local") is not None:
        segments: list[tuple[int, int | str]] = []
        for seg in PEP503_RE.split(match.group("local").lower()):
            if seg.isdigit():
                segments.append((1, int(seg)))
            else:
                segments.append((0, seg))
        local = tuple(segments)

    return Pep440Version(
        raw=cleaned,
        epoch=epoch,
        release=release,
        release_trimmed=release_trimmed,
        pre=pre,
        post=post,
        dev=dev,
        local=local,
    )


def _release_prefix_matches(candidate: Pep440Version, prefix_epoch: int, prefix_release: tuple[int, ...]) -> bool:
    if candidate.epoch != prefix_epoch:
        return False
    padded = candidate.release + (0,) * max(0, len(prefix_release) - len(candidate.release))
    return padded[: len(prefix_release)] == prefix_release


def _parse_version_specifier(clause: str) -> VersionSpecifier:
    match = SPEC_CLAUSE_RE.fullmatch(clause.strip())
    if not match:
        raise SbomValidationError(f"Unsupported or malformed PEP 440 version specifier: {clause!r}")
    operator, version_str = match.group(1), match.group(2)

    prefix_wildcard = False
    if version_str.endswith(".*"):
        if operator not in {"==", "!="}:
            raise SbomValidationError(f"Wildcard specifier is only allowed with '==' or '!=': {clause!r}")
        prefix_wildcard = True
        version_str = version_str[:-2]

    version = parse_pep440_version(version_str)
    if prefix_wildcard and (
        version.pre is not None or version.post is not None or version.dev is not None or version.local is not None
    ):
        raise SbomValidationError(f"Wildcard specifier cannot include pre/post/dev/local segments: {clause!r}")
    if operator in {">=", "<=", ">", "<", "~="} and version.local is not None:
        raise SbomValidationError(f"Ordered/compatible specifier cannot include a local version: {clause!r}")
    if operator == "~=" and len(version.release) < 2:
        raise SbomValidationError(
            f"Compatible release specifier '~=' requires at least two release segments: {clause!r}"
        )

    return VersionSpecifier(
        operator=operator,
        raw_version=version_str,
        version=version,
        prefix_wildcard=prefix_wildcard,
    )


def satisfies_specifier(candidate: Pep440Version, spec: VersionSpecifier) -> bool:
    """Evaluate whether ``candidate`` satisfies a single PEP 440 ``spec``."""
    op = spec.operator
    target = spec.version

    if op == "==":
        if spec.prefix_wildcard:
            return _release_prefix_matches(candidate, target.epoch, target.release)
        if target.local is not None:
            return candidate.full_key == target.full_key
        return candidate.public_key == target.public_key

    if op == "!=":
        if spec.prefix_wildcard:
            return not _release_prefix_matches(candidate, target.epoch, target.release)
        if target.local is not None:
            return candidate.full_key != target.full_key
        return candidate.public_key != target.public_key

    if op == ">=":
        return candidate.public_key >= target.public_key

    if op == "<=":
        return candidate.public_key <= target.public_key

    if op == "<":
        if (
            not target.is_prerelease
            and candidate.is_prerelease
            and candidate.epoch == target.epoch
            and candidate.release_trimmed == target.release_trimmed
        ):
            return False
        return candidate.public_key < target.public_key

    if op == ">":
        if (
            not target.is_postrelease
            and candidate.is_postrelease
            and candidate.epoch == target.epoch
            and candidate.release_trimmed == target.release_trimmed
            and candidate.pre == target.pre
        ):
            return False
        return candidate.public_key > target.public_key

    if op == "~=":
        prefix = target.release[:-1]
        return candidate.public_key >= target.public_key and _release_prefix_matches(candidate, target.epoch, prefix)

    raise SbomValidationError(f"Unsupported PEP 440 operator: {op!r}")


def normalize_pypi_name(name: str) -> str:
    """Normalize a Python distribution name according to PEP 503."""
    return PEP503_RE.sub("-", name.strip()).lower()


def parse_requirement_specs(path: Path) -> dict[str, list[VersionSpecifier]]:
    """Return ``{normalized_name: [VersionSpecifier, ...]}`` from a requirements file.

    Options such as ``-r`` includes and comments are ignored; malformed lines or
    unsupported version specifier syntax fail closed with
    :class:`SbomValidationError`.
    """
    requirements: dict[str, list[VersionSpecifier]] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = REQ_LINE_RE.fullmatch(line)
        if not match:
            raise SbomValidationError(f"Unparseable requirement line in {path}: {raw_line!r}")
        pkg_name = normalize_pypi_name(match.group(1))
        spec_part = match.group(3).strip()
        clauses: list[VersionSpecifier] = []
        if spec_part:
            for raw_clause in spec_part.split(","):
                clause_text = raw_clause.strip()
                if not clause_text:
                    raise SbomValidationError(f"Empty specifier clause in {path}: {raw_line!r}")
                clauses.append(_parse_version_specifier(clause_text))
        requirements.setdefault(pkg_name, []).extend(clauses)
    return requirements


def parse_requirements_file(path: Path) -> set[str]:
    """Return normalized direct package names declared in a requirements file."""
    return set(parse_requirement_specs(path).keys())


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


@dataclass(frozen=True)
class _ParsedPurl:
    """Parsed Package URL (PURL) components per the Package URL specification."""

    purl_type: str
    namespace: str
    name: str
    version: str
    subpath: str


def _normalize_purl_subpath(raw_subpath: str) -> str:
    """Normalize a PURL subpath per spec by discarding empty, ``.``, and ``..`` segments."""
    segments = [
        decoded for seg in raw_subpath.strip("/").split("/") if (decoded := unquote(seg)) not in {"", ".", ".."}
    ]
    return "/".join(segments)


def _parse_purl(purl: str) -> _ParsedPurl:
    """Parse a Package URL into normalized components per the Package URL specification.

    Strips the ``pkg:`` scheme, splits ``#subpath`` first, then ``?qualifiers``,
    then ``type/``, then ``@version``, and finally ``namespace/name`` on the
    last raw ``/`` before percent-decoding so ``%2F`` stays within its segment.
    """
    if not purl.startswith("pkg:"):
        return _ParsedPurl("", "", "", "", "")

    remainder = purl[4:]
    if "#" in remainder:
        remainder, raw_subpath = remainder.rsplit("#", 1)
        subpath = _normalize_purl_subpath(raw_subpath)
    else:
        subpath = ""

    remainder = remainder.rsplit("?", 1)[0]
    remainder = remainder.strip("/")
    if "/" not in remainder:
        return _ParsedPurl("", "", "", "", subpath)

    purl_type, remainder = remainder.split("/", 1)
    remainder = remainder.strip("/")
    if not remainder:
        return _ParsedPurl(purl_type.lower(), "", "", "", subpath)

    if "@" in remainder:
        remainder, raw_version = remainder.rsplit("@", 1)
        version = unquote(raw_version)
    else:
        version = ""

    remainder = remainder.strip("/")
    if "/" in remainder:
        raw_namespace, raw_name = remainder.rsplit("/", 1)
        ns_segments = [unquote(seg).lower() for seg in raw_namespace.split("/") if seg]
        namespace = "/".join(ns_segments)
        name = unquote(raw_name).lower()
    else:
        namespace = ""
        name = unquote(remainder).lower()

    return _ParsedPurl(
        purl_type=purl_type.lower(),
        namespace=namespace,
        name=name,
        version=version,
        subpath=subpath,
    )


def validate_spdx_document(spdx: Any, *, target: str, repo_root: Path = ROOT) -> SpdxStats:
    """Validate an SPDX 2.3 JSON document for structure, constraints, completeness, and prod purity."""
    if not isinstance(spdx, dict):
        raise SbomValidationError("SPDX document must be a JSON object.")

    spdx_version = spdx.get("spdxVersion")
    if spdx_version != SPDX_VERSION_REQUIRED:
        raise SbomValidationError(
            f"Unsupported or missing spdxVersion: {spdx_version!r} (expected {SPDX_VERSION_REQUIRED!r})"
        )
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
    required_specs = parse_requirement_specs(policy.requirements_file)
    required_pypi = set(required_specs.keys())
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
            parsed = _parse_purl(purl)
            if parsed.purl_type == "pypi":
                normalized = normalize_pypi_name(parsed.name or name)
                # Only top-level PyPI distributions (no #subpath or namespace)
                # represent the resolved dependency version; PEP 770 wheel-bundled
                # subcomponents carry their own versions (e.g. vendored C libraries).
                if not parsed.subpath and not parsed.namespace:
                    versions = pypi_versions.setdefault(normalized, set())
                    if has_concrete_version:
                        versions.add(version)
                if normalized in dev_only_pypi:
                    leaked_dev_packages.add(normalized)
            elif parsed.purl_type == policy.expected_os_purl_type:
                os_name = parsed.name or name.lower()
                if has_concrete_version:
                    os_packages.append(os_name)
            elif parsed.purl_type == "npm":
                full_npm_name = f"{parsed.namespace}/{parsed.name}" if parsed.namespace else parsed.name
                if full_npm_name in dev_only_npm or name.lower() in dev_only_npm:
                    leaked_dev_packages.add(full_npm_name if full_npm_name in dev_only_npm else name.lower())

        # Also catch un-PURLed dev leaks by normalized Python or npm package name.
        normalized_name = normalize_pypi_name(name)
        if normalized_name in dev_only_pypi:
            leaked_dev_packages.add(normalized_name)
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

    constraint_violations: list[str] = []
    for dep in sorted(required_specs):
        specs = required_specs[dep]
        if not specs:
            continue
        spec_summary = ",".join(str(spec) for spec in specs)
        for resolved in sorted(pypi_versions[dep]):
            try:
                parsed_ver = parse_pep440_version(resolved)
            except SbomValidationError:
                constraint_violations.append(
                    f"{dep}=={resolved!r} (unparseable PEP 440 version; required {spec_summary})"
                )
                continue
            if not all(satisfies_specifier(parsed_ver, spec) for spec in specs):
                constraint_violations.append(f"{dep}=={resolved} (required {spec_summary})")
    if constraint_violations:
        raise SbomValidationError(
            f"Target {target!r} SBOM violates production dependency version constraints: "
            f"{'; '.join(constraint_violations)}"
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


def _parse_oci_index_bindings(index_doc: Any) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Return ``(platform_to_image_digest, image_digest_to_attestation_digests)`` from an OCI index.

    Rejects duplicate platform entries instead of silently overwriting, and
    collects every attestation manifest referencing each image digest so
    ambiguous or conflicting SPDX attestations are detected downstream.
    """
    if not isinstance(index_doc, dict):
        raise SbomValidationError("OCI image index must be a JSON object.")
    manifests = index_doc.get("manifests")
    if not isinstance(manifests, list) or not manifests:
        raise SbomValidationError("OCI image index contains no manifests.")

    platform_digests: dict[str, str] = {}
    attestations_by_image: dict[str, list[str]] = {}

    for entry in manifests:
        if not isinstance(entry, dict):
            raise SbomValidationError("OCI image index contains a non-object manifest entry.")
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
            attestations_by_image.setdefault(ref_digest, []).append(digest)
            continue
        platform_str = _format_platform(entry.get("platform"))
        if platform_str:
            if platform_str in platform_digests:
                raise SbomValidationError(
                    f"OCI image index contains duplicate manifest entries for platform {platform_str!r}."
                )
            platform_digests[platform_str] = digest

    return platform_digests, attestations_by_image


def _parse_image_manifest_objects(image_manifest: Any, *, image_digest: str) -> tuple[str, set[str]]:
    """Return ``(config_digest, allowed_object_sha256_hexes)`` from an OCI image manifest."""
    if not isinstance(image_manifest, dict):
        raise SbomValidationError(f"OCI image manifest {image_digest} must be a JSON object.")
    config_obj = image_manifest.get("config")
    if not isinstance(config_obj, dict):
        raise SbomValidationError(f"OCI image manifest {image_digest} is missing a config descriptor.")
    config_digest = config_obj.get("digest")
    if not isinstance(config_digest, str) or not SHA256_DIGEST_RE.fullmatch(config_digest):
        raise SbomValidationError(f"OCI image manifest {image_digest} has invalid config digest: {config_digest!r}")

    layers_obj = image_manifest.get("layers")
    if not isinstance(layers_obj, list):
        raise SbomValidationError(f"OCI image manifest {image_digest} is missing layers list.")

    allowed_hexes: set[str] = {config_digest.split(":", 1)[1]}
    for layer in layers_obj:
        if not isinstance(layer, dict):
            raise SbomValidationError(f"OCI image manifest {image_digest} contains a non-object layer descriptor.")
        layer_digest = layer.get("digest")
        if not isinstance(layer_digest, str) or not SHA256_DIGEST_RE.fullmatch(layer_digest):
            raise SbomValidationError(f"OCI image manifest {image_digest} has invalid layer digest: {layer_digest!r}")
        allowed_hexes.add(layer_digest.split(":", 1)[1])

    return config_digest, allowed_hexes


def _extract_single_spdx_layer(
    attestation_manifests: list[tuple[str, Any]],
    *,
    target: str,
    platform: str,
) -> tuple[str, str]:
    """Return ``(attestation_digest, spdx_layer_digest)`` enforcing exactly one SPDX layer."""
    matches: list[tuple[str, str]] = []
    for att_digest, att_manifest in attestation_manifests:
        if not isinstance(att_manifest, dict):
            raise SbomValidationError(f"Attestation manifest {att_digest} must be a JSON object.")
        layers = att_manifest.get("layers")
        if not isinstance(layers, list):
            raise SbomValidationError(f"Attestation manifest {att_digest} has no layers.")
        manifest_spdx_layers: list[str] = []
        for layer in layers:
            if (
                isinstance(layer, dict)
                and layer.get("mediaType") == "application/vnd.in-toto+json"
                and isinstance(layer.get("annotations"), dict)
                and layer["annotations"].get("in-toto.io/predicate-type") == SPDX_PREDICATE_TYPE
            ):
                layer_digest = layer.get("digest")
                if not isinstance(layer_digest, str) or not SHA256_DIGEST_RE.fullmatch(layer_digest):
                    raise SbomValidationError(
                        f"Attestation manifest {att_digest} SPDX layer has invalid digest: {layer_digest!r}"
                    )
                manifest_spdx_layers.append(layer_digest)
        if len(manifest_spdx_layers) > 1:
            raise SbomValidationError(
                f"Attestation manifest {att_digest} for {target!r} ({platform}) contains multiple SPDX layers "
                f"({len(manifest_spdx_layers)}); expected exactly 1."
            )
        for layer_digest in manifest_spdx_layers:
            matches.append((att_digest, layer_digest))

    if not matches:
        raise SbomValidationError(f"Attestation manifest(s) for {target!r} ({platform}) contain no SPDX layer.")
    if len(matches) > 1:
        raise SbomValidationError(
            f"Conflicting/duplicate SPDX attestation manifests for {target!r} ({platform}): "
            f"found {len(matches)} SPDX layers across attestation manifests."
        )
    return matches[0]


def _is_whole_image_subject(subject_name: str, repository: str) -> bool:
    if subject_name == "_" or subject_name.startswith("pkg:docker/"):
        return True
    repo_path = repository.split("/", 1)[1] if "/" in repository else repository
    for candidate in (repository, repo_path):
        if (
            subject_name == candidate
            or subject_name.startswith(f"{candidate}@")
            or subject_name.startswith(f"{candidate}:")
        ):
            return True
    return False


def _validate_in_toto_statement(
    statement: Any,
    *,
    target: str,
    repository: str,
    platform: str,
    image_digest: str,
    allowed_object_digests: set[str],
    layer_digest: str,
) -> dict[str, Any]:
    """Validate an in-toto SPDX statement envelope and all subjects against the platform image."""
    if not isinstance(statement, dict):
        raise SbomValidationError(f"In-toto statement {layer_digest} must be a JSON object.")

    stmt_type = statement.get("_type")
    if stmt_type not in IN_TOTO_STATEMENT_TYPES:
        raise SbomValidationError(f"Unsupported in-toto statement _type in {layer_digest}: {stmt_type!r}")
    if statement.get("predicateType") != SPDX_PREDICATE_TYPE:
        raise SbomValidationError(
            f"Unexpected in-toto predicateType in {layer_digest}: {statement.get('predicateType')!r}"
        )

    subjects = statement.get("subject")
    if not isinstance(subjects, list) or not subjects:
        raise SbomValidationError(
            f"In-toto SPDX statement {layer_digest} for {target!r} ({platform}) is missing a non-empty subject list."
        )

    image_hex = image_digest.split(":", 1)[1]
    for subj in subjects:
        if not isinstance(subj, dict):
            raise SbomValidationError(f"In-toto subject entry in {layer_digest} must be a JSON object.")
        subj_name = subj.get("name")
        if not isinstance(subj_name, str) or not subj_name.strip():
            raise SbomValidationError(f"In-toto subject entry in {layer_digest} is missing a non-empty name.")
        digest_map = subj.get("digest")
        if not isinstance(digest_map, dict):
            raise SbomValidationError(f"In-toto subject {subj_name!r} in {layer_digest} is missing a digest object.")
        sha256_hex = digest_map.get("sha256")
        if not isinstance(sha256_hex, str) or not SHA256_HEX_RE.fullmatch(sha256_hex):
            raise SbomValidationError(
                f"In-toto subject {subj_name!r} in {layer_digest} has invalid sha256 digest: {sha256_hex!r}"
            )

        if _is_whole_image_subject(subj_name, repository):
            if sha256_hex != image_hex:
                raise SbomValidationError(
                    f"In-toto whole-image subject {subj_name!r} digest mismatch for {target!r} ({platform}): "
                    f"expected {image_hex}, got {sha256_hex}."
                )
            if subj_name.startswith("pkg:docker/"):
                query = urlsplit(subj_name).query
                params = parse_qs(query, keep_blank_values=True)
                if "platform" in params and params["platform"] != [platform]:
                    raise SbomValidationError(
                        f"In-toto subject {subj_name!r} platform mismatch for {target!r}: "
                        f"expected {platform!r}, got {params['platform']!r}."
                    )
        else:
            if sha256_hex not in allowed_object_digests:
                raise SbomValidationError(
                    f"In-toto object subject {subj_name!r} for {target!r} ({platform}) references unknown digest "
                    f"sha256:{sha256_hex} not present in platform image manifest."
                )

    predicate = statement.get("predicate")
    if not isinstance(predicate, dict):
        raise SbomValidationError(f"In-toto statement {layer_digest} predicate must be a JSON object.")
    return predicate


def _validate_image_config_labels(
    config_doc: Any,
    *,
    target: str,
    platform: str,
    expected_version: str,
    expected_revision: str,
    expected_created: str,
) -> None:
    """Verify required OCI Image Config labels on an individual platform image."""
    if not isinstance(config_doc, dict):
        raise SbomValidationError(f"OCI image config for {target!r} ({platform}) must be a JSON object.")
    inner_config = config_doc.get("config")
    if not isinstance(inner_config, dict):
        raise SbomValidationError(f"OCI image config for {target!r} ({platform}) is missing 'config' object.")
    raw_labels = inner_config.get("Labels")
    labels: dict[str, Any] = raw_labels if isinstance(raw_labels, dict) else {}

    actual_revision = labels.get("org.opencontainers.image.revision")
    if (
        not isinstance(actual_revision, str)
        or not COMMIT_SHA_RE.fullmatch(actual_revision)
        or actual_revision != expected_revision
    ):
        raise SbomValidationError(
            f"OCI image config label org.opencontainers.image.revision mismatch for {target!r} ({platform}): "
            f"expected {expected_revision!r}, got {actual_revision!r}."
        )

    actual_created = labels.get("org.opencontainers.image.created")
    if (
        not isinstance(actual_created, str)
        or actual_created.strip().lower() in INVALID_CREATED_VALUES
        or actual_created != expected_created
    ):
        raise SbomValidationError(
            f"OCI image config label org.opencontainers.image.created mismatch for {target!r} ({platform}): "
            f"expected {expected_created!r}, got {actual_created!r}."
        )

    actual_version = labels.get("org.opencontainers.image.version")
    if target == "app" or actual_version is not None:
        if (
            not isinstance(actual_version, str)
            or actual_version.strip().lower() in INVALID_BUILD_VERSIONS
            or actual_version != expected_version
        ):
            raise SbomValidationError(
                f"OCI image config label org.opencontainers.image.version mismatch for {target!r} ({platform}): "
                f"expected {expected_version!r}, got {actual_version!r}."
            )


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


def _verify_blob_digest(data: bytes, expected_digest: str) -> bytes:
    if not SHA256_DIGEST_RE.fullmatch(expected_digest):
        raise SbomValidationError(f"Invalid OCI blob digest: {expected_digest!r}")
    actual = f"sha256:{hashlib.sha256(data).hexdigest()}"
    if actual != expected_digest:
        raise SbomValidationError(f"OCI blob digest mismatch for {expected_digest}: actual {actual}")
    return data


def _read_verified_blob(archive: tarfile.TarFile, digest: str) -> bytes:
    if not SHA256_DIGEST_RE.fullmatch(digest):
        raise SbomValidationError(f"Invalid OCI blob digest: {digest!r}")
    hex_digest = digest.split(":", 1)[1]
    data = _read_tar_member(archive, f"blobs/sha256/{hex_digest}")
    return _verify_blob_digest(data, digest)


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
    version: str,
    revision: str,
    created: str,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Extract and validate SPDX 2.3 SBOM attestations from a BuildKit OCI tar archive."""
    _validate_metadata(version, revision, created)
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

        if (
            len(outer_manifests) == 1
            and isinstance(outer_manifests[0], dict)
            and outer_manifests[0].get("mediaType") in OCI_INDEX_MEDIA_TYPES
        ):
            index_digest = outer_manifests[0]["digest"]
            index_doc = json.loads(_read_verified_blob(archive, index_digest).decode("utf-8"))
        else:
            index_digest = f"sha256:{hashlib.sha256(outer_index_bytes).hexdigest()}"
            index_doc = outer_index

        platform_digests, attestations_by_image = _parse_oci_index_bindings(index_doc)
        platform_records: list[dict[str, Any]] = []

        for platform in platforms:
            image_digest = platform_digests.get(platform)
            if not image_digest:
                raise SbomValidationError(f"OCI archive for {target!r} is missing platform {platform!r}.")

            image_manifest = json.loads(_read_verified_blob(archive, image_digest).decode("utf-8"))
            config_digest, allowed_object_digests = _parse_image_manifest_objects(
                image_manifest, image_digest=image_digest
            )
            config_doc = json.loads(_read_verified_blob(archive, config_digest).decode("utf-8"))
            _validate_image_config_labels(
                config_doc,
                target=target,
                platform=platform,
                expected_version=version,
                expected_revision=revision,
                expected_created=created,
            )

            att_digests = attestations_by_image.get(image_digest, [])
            if not att_digests:
                raise SbomValidationError(
                    f"OCI archive for {target!r} ({platform}) is missing an attestation manifest "
                    f"referencing image digest {image_digest}."
                )

            att_manifests = [
                (att_digest, json.loads(_read_verified_blob(archive, att_digest).decode("utf-8")))
                for att_digest in att_digests
            ]
            attestation_digest, spdx_layer_digest = _extract_single_spdx_layer(
                att_manifests, target=target, platform=platform
            )

            statement = json.loads(_read_verified_blob(archive, spdx_layer_digest).decode("utf-8"))
            spdx = _validate_in_toto_statement(
                statement,
                target=target,
                repository=repository,
                platform=platform,
                image_digest=image_digest,
                allowed_object_digests=allowed_object_digests,
                layer_digest=spdx_layer_digest,
            )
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


def _split_registry_repository(repository: str) -> tuple[str, str]:
    if "/" not in repository:
        raise SbomValidationError(f"Invalid OCI repository (missing registry/path): {repository!r}")
    first, rest = repository.split("/", 1)
    if not first or not rest:
        raise SbomValidationError(f"Invalid OCI repository: {repository!r}")
    if "." in first or ":" in first or first == "localhost":
        return first, rest
    return "registry-1.docker.io", repository


def _is_loopback_host(host_port: str) -> bool:
    parsed = urlsplit(f"http://{host_port}")
    return (parsed.hostname or "").lower() in LOOPBACK_HOSTS


def _registry_scheme(registry_host: str) -> str:
    return "http" if _is_loopback_host(registry_host) else "https"


def _load_docker_basic_auth(registry_host: str) -> str | None:
    """Look up a Base64 Basic credential for ``registry_host`` from Docker config without logging it."""
    docker_config_env = os.environ.get("DOCKER_CONFIG", "").strip()
    config_path = (
        Path(docker_config_env) / "config.json" if docker_config_env else Path.home() / ".docker" / "config.json"
    )
    if not config_path.is_file():
        return None
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(config, dict):
        return None

    target_netloc = registry_host.lower()
    auths = config.get("auths")
    if isinstance(auths, dict):
        for key, entry in auths.items():
            if not isinstance(key, str) or not isinstance(entry, dict):
                continue
            key_netloc = urlsplit(key if "://" in key else f"https://{key}").netloc.lower()
            if key.lower() == target_netloc or key_netloc == target_netloc:
                raw_auth = entry.get("auth")
                if isinstance(raw_auth, str) and raw_auth.strip():
                    return raw_auth.strip()

    helper_name: str | None = None
    cred_helpers = config.get("credHelpers")
    if isinstance(cred_helpers, dict):
        for key, value in cred_helpers.items():
            if isinstance(key, str) and isinstance(value, str) and key.lower() == target_netloc and value.strip():
                helper_name = value.strip()
                break
    if helper_name is None:
        creds_store = config.get("credsStore")
        if isinstance(creds_store, str) and creds_store.strip():
            helper_name = creds_store.strip()
    if helper_name is None:
        return None

    try:
        proc = subprocess.run(
            [f"docker-credential-{helper_name}", "get"],
            input=registry_host,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return None
        payload = json.loads(proc.stdout)
        username = payload.get("Username", "")
        secret = payload.get("Secret", "")
        if isinstance(username, str) and isinstance(secret, str) and secret:
            return base64.b64encode(f"{username}:{secret}".encode()).decode("ascii")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError):
        return None
    return None


class _SafeSameOriginRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Strip Authorization headers on cross-origin redirects and block non-HTTPS non-loopback redirects."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is None:
            return None
        old_parts = urlsplit(req.full_url)
        new_parts = urlsplit(redirected.full_url)
        new_scheme = new_parts.scheme.lower()
        new_host = (new_parts.hostname or "").lower()
        if new_scheme != "https" and not (new_scheme == "http" and new_host in LOOPBACK_HOSTS):
            raise SbomValidationError(
                f"Refusing insecure redirect to {new_scheme}://{new_parts.netloc} while fetching OCI blob."
            )
        if (old_parts.scheme.lower(), old_parts.netloc.lower()) != (new_scheme, new_parts.netloc.lower()):
            for header_name in list(redirected.headers):
                if header_name.lower() == "authorization":
                    del redirected.headers[header_name]
            for header_name in list(redirected.unredirected_hdrs):
                if header_name.lower() == "authorization":
                    del redirected.unredirected_hdrs[header_name]
        return redirected


def _build_url_opener(*, bypass_proxy: bool) -> urllib.request.OpenerDirector:
    handlers: list[urllib.request.BaseHandler] = [_SafeSameOriginRedirectHandler()]
    if bypass_proxy:
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _parse_www_authenticate(header_value: str) -> tuple[str, dict[str, str]]:
    scheme, _, rest = header_value.strip().partition(" ")
    params: dict[str, str] = {}
    for match in WWW_AUTH_PARAM_RE.finditer(rest):
        key = match.group(1).lower()
        value = match.group(2) if match.group(2) is not None else match.group(3)
        params[key] = value
    return scheme.lower(), params


def _fetch_bearer_token(
    challenge_params: dict[str, str],
    *,
    registry_host: str,
    basic_auth: str | None,
) -> str:
    realm = challenge_params.get("realm", "").strip()
    if not realm:
        raise SbomValidationError(f"OCI registry {registry_host} returned Bearer challenge without realm.")
    parsed_realm = urlsplit(realm)
    realm_scheme = parsed_realm.scheme.lower()
    realm_host = (parsed_realm.hostname or "").lower()
    if realm_scheme != "https" and not (realm_scheme == "http" and realm_host in LOOPBACK_HOSTS):
        raise SbomValidationError(f"Refusing insecure OCI token realm URL scheme for {registry_host}.")

    existing_query = parse_qs(parsed_realm.query, keep_blank_values=True)
    query_pairs: list[tuple[str, str]] = [(key, value) for key, values in existing_query.items() for value in values]
    for param_name in ("service", "scope"):
        if param_name in challenge_params and param_name not in existing_query:
            query_pairs.append((param_name, challenge_params[param_name]))
    token_url = urlunsplit((parsed_realm.scheme, parsed_realm.netloc, parsed_realm.path, urlencode(query_pairs), ""))

    headers = {"Accept": "application/json"}
    if basic_auth is not None:
        headers["Authorization"] = f"Basic {basic_auth}"
    opener = _build_url_opener(bypass_proxy=(realm_host in LOOPBACK_HOSTS))
    request = urllib.request.Request(token_url, headers=headers, method="GET")
    try:
        with opener.open(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
        raise SbomValidationError(f"Failed to acquire OCI Bearer token for {registry_host}: {exc}") from None

    token = payload.get("token") or payload.get("access_token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise SbomValidationError(f"OCI token endpoint for {registry_host} returned no bearer token.")
    return token.strip()


def _fetch_registry_blob(
    repository: str,
    digest: str,
    *,
    auth_cache: dict[tuple[str, str], str] | None = None,
) -> bytes:
    """Fetch a raw OCI blob via Distribution v2 HTTP API and verify its SHA-256 digest."""
    if not SHA256_DIGEST_RE.fullmatch(digest):
        raise SbomValidationError(f"Invalid OCI blob digest: {digest!r}")

    registry_host, repo_path = _split_registry_repository(repository)
    scheme = _registry_scheme(registry_host)
    blob_url = f"{scheme}://{registry_host}/v2/{repo_path}/blobs/{digest}"
    opener = _build_url_opener(bypass_proxy=(scheme == "http"))
    cache_key = (registry_host, repo_path)

    def _download(auth_header: str | None) -> bytes:
        headers: dict[str, str] = {}
        if auth_header is not None:
            headers["Authorization"] = auth_header
        req = urllib.request.Request(blob_url, headers=headers, method="GET")
        with opener.open(req, timeout=30) as response:
            return response.read()

    cached_auth = auth_cache.get(cache_key) if auth_cache is not None else None
    try:
        data = _download(cached_auth)
    except urllib.error.HTTPError as exc:
        if exc.code != 401:
            raise SbomValidationError(f"Failed to fetch OCI blob {digest} from {repository}: HTTP {exc.code}") from None
        www_auth = exc.headers.get("WWW-Authenticate", "") if exc.headers is not None else ""
        auth_scheme, params = _parse_www_authenticate(www_auth)
        basic_auth = _load_docker_basic_auth(registry_host)
        if auth_scheme == "bearer":
            bearer_token = _fetch_bearer_token(params, registry_host=registry_host, basic_auth=basic_auth)
            retry_auth = f"Bearer {bearer_token}"
        elif auth_scheme == "basic" and basic_auth is not None:
            retry_auth = f"Basic {basic_auth}"
        else:
            raise SbomValidationError(
                f"OCI registry {registry_host} rejected unauthenticated blob fetch for {digest} (HTTP 401)."
            ) from None
        try:
            data = _download(retry_auth)
        except urllib.error.HTTPError as retry_exc:
            raise SbomValidationError(
                f"Failed to fetch OCI blob {digest} from {repository} after authentication: HTTP {retry_exc.code}"
            ) from None
        except (urllib.error.URLError, OSError) as retry_exc:
            raise SbomValidationError(
                f"Failed to fetch OCI blob {digest} from {repository} after authentication: {retry_exc}"
            ) from None
        if auth_cache is not None:
            auth_cache[cache_key] = retry_auth
    except (urllib.error.URLError, OSError) as exc:
        raise SbomValidationError(f"Failed to fetch OCI blob {digest} from {repository}: {exc}") from None

    return _verify_blob_digest(data, digest)


def verify_registry_image(
    *,
    target: str,
    reference: str,
    platforms: list[str],
    output_dir: Path,
    version: str,
    revision: str,
    created: str,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Verify and extract SPDX 2.3 SBOM attestations from a digest-pinned OCI registry reference."""
    _validate_metadata(version, revision, created)
    if "@" not in reference:
        raise SbomValidationError(f"Registry reference must be digest-pinned (<repo>@sha256:...): {reference!r}")
    repository, index_digest = reference.rsplit("@", 1)
    if not repository or not SHA256_DIGEST_RE.fullmatch(index_digest):
        raise SbomValidationError(f"Registry reference has an invalid sha256 digest: {reference!r}")

    raw_index = _run_imagetools_inspect(reference, ["--raw"])
    platform_digests, attestations_by_image = _parse_oci_index_bindings(raw_index)

    auth_cache: dict[tuple[str, str], str] = {}
    platform_records: list[dict[str, Any]] = []
    for platform in platforms:
        image_digest = platform_digests.get(platform)
        if not image_digest:
            raise SbomValidationError(f"Published image index {reference} is missing platform {platform!r}.")

        image_manifest = _run_imagetools_inspect(f"{repository}@{image_digest}", ["--raw"])
        config_digest, allowed_object_digests = _parse_image_manifest_objects(image_manifest, image_digest=image_digest)
        config_doc = json.loads(_fetch_registry_blob(repository, config_digest, auth_cache=auth_cache).decode("utf-8"))
        _validate_image_config_labels(
            config_doc,
            target=target,
            platform=platform,
            expected_version=version,
            expected_revision=revision,
            expected_created=created,
        )

        att_digests = attestations_by_image.get(image_digest, [])
        if not att_digests:
            raise SbomValidationError(
                f"Published image index {reference} ({platform}) is missing an attestation manifest "
                f"referencing image digest {image_digest}."
            )

        att_manifests = [
            (att_digest, _run_imagetools_inspect(f"{repository}@{att_digest}", ["--raw"])) for att_digest in att_digests
        ]
        attestation_digest, spdx_layer_digest = _extract_single_spdx_layer(
            att_manifests, target=target, platform=platform
        )

        statement = json.loads(
            _fetch_registry_blob(repository, spdx_layer_digest, auth_cache=auth_cache).decode("utf-8")
        )
        spdx = _validate_in_toto_statement(
            statement,
            target=target,
            repository=repository,
            platform=platform,
            image_digest=image_digest,
            allowed_object_digests=allowed_object_digests,
            layer_digest=spdx_layer_digest,
        )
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
    if version.strip().lower() in INVALID_BUILD_VERSIONS:
        raise SbomValidationError(f"Invalid build version: {version!r}")
    if not COMMIT_SHA_RE.fullmatch(revision):
        raise SbomValidationError(f"Revision must be a 40-character lowercase Git SHA: {revision!r}")
    if created.strip().lower() in INVALID_CREATED_VALUES:
        raise SbomValidationError(f"Invalid created timestamp: {created!r}")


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
                    version=args.version,
                    revision=args.revision,
                    created=args.created,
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
                    version=args.version,
                    revision=args.revision,
                    created=args.created,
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
