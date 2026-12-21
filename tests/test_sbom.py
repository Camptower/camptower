"""Tests for container SBOM generation, OCI/registry verification, and CI contracts."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import pytest
import yaml

ROOT = Path(__file__).parents[1]
DOCKER_WORKFLOW = ROOT / ".github" / "workflows" / "docker.yml"
RELEASE_WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
SBOM_SCRIPT = ROOT / "scripts" / "sbom.py"
SBOM_DOC = ROOT / "docs" / "sbom.md"

DEFAULT_VERSION = "812"
DEFAULT_REVISION = "a" * 40
DEFAULT_CREATED = "2026-12-21T18:00:00Z"


def _load_yaml(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def _sha256_bytes(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def _sample_spdx(
    *,
    target: str,
    platform: str = "linux/amd64",
    spdx_version: str = "SPDX-2.3",
    extra_packages: list[dict] | None = None,
    drop_names: set[str] | None = None,
    null_version_for: str | None = None,
    version_overrides: dict[str, str] | None = None,
) -> dict:
    """Build a realistic BuildKit/Syft-style SPDX 2.3 JSON document for a platform."""
    drop = {name.lower() for name in (drop_names or set())}
    overrides = {name.lower(): ver for name, ver in (version_overrides or {}).items()}
    is_arm64 = platform == "linux/arm64"

    if target == "app":
        deb_arch = "arm64" if is_arm64 else "amd64"
        base_packages = [
            ("Django", "6.1.4", "pkg:pypi/Django@6.1.4"),
            ("cryptography", "51.0.1", "pkg:pypi/cryptography@51.0.1"),
            ("dj-database-url", "3.1.2", "pkg:pypi/dj-database-url@3.1.2"),
            ("gunicorn", "27.0.1", "pkg:pypi/gunicorn@27.0.1"),
            ("openpyxl", "3.1.5", "pkg:pypi/openpyxl@3.1.5"),
            ("Pillow", "13.0.0", "pkg:pypi/Pillow@13.0.0"),
            ("psycopg", "3.3.10", "pkg:pypi/psycopg@3.3.10"),
            ("psycopg-binary", "3.3.10", "pkg:pypi/psycopg-binary@3.3.10"),
            ("pypdf", "7.4.0", "pkg:pypi/pypdf@7.4.0"),
            ("pywebpush", "2.5.0", "pkg:pypi/pywebpush@2.5.0"),
            ("reportlab", "5.1.3", "pkg:pypi/reportlab@5.1.3"),
            ("webauthn", "3.0.1", "pkg:pypi/webauthn@3.0.1"),
            ("whitenoise", "6.12.0", "pkg:pypi/whitenoise@6.12.0"),
            ("asgiref", "3.11.0", "pkg:pypi/asgiref@3.11.0"),
            ("openssl", "3.0.15-1~deb12u1", f"pkg:deb/debian/openssl@3.0.15-1~deb12u1?arch={deb_arch}"),
            ("libc6", "2.36-9+deb12u9", f"pkg:deb/debian/libc6@2.36-9+deb12u9?arch={deb_arch}"),
        ]
        if is_arm64:
            base_packages.append(
                ("libffi8", "3.4.4-1", "pkg:deb/debian/libffi8@3.4.4-1?arch=arm64"),
            )
    else:
        apk_arch = "aarch64" if is_arm64 else "x86_64"
        base_packages = [
            ("cryptography", "51.0.1", "pkg:pypi/cryptography@51.0.1"),
            ("cffi", "1.17.1", "pkg:pypi/cffi@1.17.1"),
            ("postgresql17-client", "17.4-r0", f"pkg:apk/alpine/postgresql17-client@17.4-r0?arch={apk_arch}"),
            ("musl", "1.2.5-r9", f"pkg:apk/alpine/musl@1.2.5-r9?arch={apk_arch}"),
        ]
        if is_arm64:
            base_packages.append(
                ("ca-certificates", "20241121-r1", "pkg:apk/alpine/ca-certificates@20241121-r1?arch=aarch64"),
            )

    packages: list[dict] = []
    for index, (name, default_version, purl) in enumerate(base_packages, start=1):
        if name.lower() in drop:
            continue
        version = overrides.get(name.lower(), default_version)
        if version != default_version and "@" in purl:
            prefix, rest = purl.split("@", 1)
            suffix = f"?{rest.split('?', 1)[1]}" if "?" in rest else ""
            purl = f"{prefix}@{version}{suffix}"
        pkg: dict = {
            "SPDXID": f"SPDXRef-Package-{index}",
            "name": name,
            "downloadLocation": "NOASSERTION",
            "externalRefs": [
                {
                    "referenceCategory": "PACKAGE-MANAGER",
                    "referenceType": "purl",
                    "referenceLocator": purl,
                }
            ],
        }
        if null_version_for is None or name.lower() != null_version_for.lower():
            pkg["versionInfo"] = version
        packages.append(pkg)

    if extra_packages:
        packages.extend(extra_packages)

    safe_platform = platform.replace("/", "-")
    return {
        "SPDXID": "SPDXRef-DOCUMENT",
        "spdxVersion": spdx_version,
        "dataLicense": "CC0-1.0",
        "name": f"camptower-{target}-{safe_platform}",
        "documentNamespace": f"https://github.com/Camptower/camptower/spdx/{target}/{safe_platform}",
        "creationInfo": {
            "created": DEFAULT_CREATED,
            "creators": ["Tool: syft-1.20.0", "Organization: CampTower"],
        },
        "packages": packages,
        "relationships": [
            {
                "spdxElementId": "SPDXRef-DOCUMENT",
                "relationshipType": "DESCRIBES",
                "relatedSpdxElement": "SPDXRef-Package-1",
            }
        ],
    }


@dataclass(frozen=True)
class OciBundle:
    """In-memory multi-arch OCI index, manifests, configs, layers, and SPDX attestations."""

    repository: str
    index_digest: str
    platform_digests: dict[str, str]
    attestation_digests: dict[str, str]
    config_labels: dict[str, dict[str, str]]
    raw_manifests: dict[str, dict]
    blobs: dict[str, bytes]
    outer_index_bytes: bytes


def _build_oci_bundle(
    *,
    target: str,
    repository: str,
    platforms: tuple[str, ...] = ("linux/amd64", "linux/arm64"),
    version: str = DEFAULT_VERSION,
    revision: str = DEFAULT_REVISION,
    created: str = DEFAULT_CREATED,
    spdx_by_platform: dict[str, dict] | None = None,
    label_overrides: dict[str, dict[str, str | None]] | None = None,
    subject_mode: str | dict[str, str] = "whole-image-purl",
    drop_attestation_for: set[str] | None = None,
    tamper_reference_digest_for: set[str] | None = None,
    tamper_spdx_blob_for: set[str] | None = None,
    tamper_config_blob_for: set[str] | None = None,
    duplicate_platform_for: set[str] | None = None,
    duplicate_attestation_for: set[str] | None = None,
    extra_spdx_layer_for: set[str] | None = None,
) -> OciBundle:
    """Construct a realistic multi-arch BuildKit OCI bundle for tar and HTTP registry tests."""
    blobs: dict[str, bytes] = {}
    raw_manifests: dict[str, dict] = {}
    index_manifests: list[dict] = []
    platform_digests: dict[str, str] = {}
    attestation_digests: dict[str, str] = {}
    config_labels_by_platform: dict[str, dict[str, str]] = {}

    drop_att = drop_attestation_for or set()
    tamper_ref = tamper_reference_digest_for or set()
    tamper_spdx = tamper_spdx_blob_for or set()
    tamper_cfg = tamper_config_blob_for or set()
    dup_platform = duplicate_platform_for or set()
    dup_att = duplicate_attestation_for or set()
    extra_spdx = extra_spdx_layer_for or set()

    platform_meta: dict[str, tuple[str, str, str]] = {}

    # First pass: create per-platform configs, layers, and image manifests so cross-platform
    # swap tests (e.g. putting AMD64 digest into ARM64 subject) can reference real digests.
    for platform in platforms:
        os_name, arch = platform.split("/", 1)
        labels: dict[str, str] = {
            "org.opencontainers.image.title": "CampTower" if target == "app" else "CampTower Updater",
            "org.opencontainers.image.source": "https://github.com/Camptower/camptower",
            "org.opencontainers.image.revision": revision,
            "org.opencontainers.image.created": created,
        }
        if target == "app":
            labels["org.opencontainers.image.version"] = version
        for key, value in (label_overrides or {}).get(platform, {}).items():
            if value is None:
                labels.pop(key, None)
            else:
                labels[key] = value
        config_labels_by_platform[platform] = dict(labels)

        config_doc = {
            "architecture": arch,
            "os": os_name,
            "config": {"Labels": labels},
        }
        config_bytes = json.dumps(config_doc, sort_keys=True).encode("utf-8")
        config_digest = _sha256_bytes(config_bytes)
        blobs[config_digest] = b'{"corrupted": true}' if platform in tamper_cfg else config_bytes

        layer_bytes = f"synthetic-rootfs-layer-{target}-{platform}-{revision}".encode()
        layer_digest = _sha256_bytes(layer_bytes)
        blobs[layer_digest] = layer_bytes

        image_manifest = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": {
                "mediaType": "application/vnd.oci.image.config.v1+json",
                "digest": config_digest,
                "size": len(config_bytes),
            },
            "layers": [
                {
                    "mediaType": "application/vnd.oci.image.layer.v1.tar+gzip",
                    "digest": layer_digest,
                    "size": len(layer_bytes),
                }
            ],
        }
        image_manifest_bytes = json.dumps(image_manifest, sort_keys=True).encode("utf-8")
        image_digest = _sha256_bytes(image_manifest_bytes)
        blobs[image_digest] = image_manifest_bytes
        raw_manifests[f"{repository}@{image_digest}"] = image_manifest
        platform_digests[platform] = image_digest
        platform_meta[platform] = (image_digest, config_digest, layer_digest)

        index_manifests.append(
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": image_digest,
                "size": len(image_manifest_bytes),
                "platform": {"os": os_name, "architecture": arch},
            }
        )

        if platform in dup_platform:
            dup_layer_bytes = f"duplicate-layer-{target}-{platform}".encode()
            dup_layer_digest = _sha256_bytes(dup_layer_bytes)
            blobs[dup_layer_digest] = dup_layer_bytes
            dup_manifest = {
                **image_manifest,
                "layers": [
                    {
                        "mediaType": "application/vnd.oci.image.layer.v1.tar+gzip",
                        "digest": dup_layer_digest,
                        "size": len(dup_layer_bytes),
                    }
                ],
            }
            dup_manifest_bytes = json.dumps(dup_manifest, sort_keys=True).encode("utf-8")
            dup_digest = _sha256_bytes(dup_manifest_bytes)
            blobs[dup_digest] = dup_manifest_bytes
            raw_manifests[f"{repository}@{dup_digest}"] = dup_manifest
            index_manifests.append(
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": dup_digest,
                    "size": len(dup_manifest_bytes),
                    "platform": {"os": os_name, "architecture": arch},
                }
            )

    # Second pass: create per-platform attestation manifests and SPDX in-toto statements.
    for platform in platforms:
        if platform in drop_att:
            continue
        image_digest, config_digest, layer_digest = platform_meta[platform]
        image_hex = image_digest.split(":", 1)[1]
        config_hex = config_digest.split(":", 1)[1]
        layer_hex = layer_digest.split(":", 1)[1]

        spdx_doc = (
            spdx_by_platform[platform]
            if spdx_by_platform is not None and platform in spdx_by_platform
            else _sample_spdx(target=target, platform=platform)
        )

        mode = subject_mode[platform] if isinstance(subject_mode, dict) else subject_mode
        statement: dict = {
            "_type": "https://in-toto.io/Statement/v0.1",
            "predicateType": "https://spdx.dev/Document",
            "predicate": spdx_doc,
        }
        encoded_platform = quote(platform, safe="")
        if mode == "whole-image-purl":
            statement["subject"] = [
                {"name": f"pkg:docker/{repository}?platform={encoded_platform}", "digest": {"sha256": image_hex}}
            ]
        elif mode == "whole-image-purl-tagged":
            statement["subject"] = [
                {
                    "name": f"pkg:docker/{repository}@sbom-probe?platform={encoded_platform}",
                    "digest": {"sha256": image_hex},
                }
            ]
        elif mode == "whole-image-underscore":
            statement["subject"] = [{"name": "_", "digest": {"sha256": image_hex}}]
        elif mode == "config-object":
            statement["subject"] = [{"name": "image-config.json", "digest": {"sha256": config_hex}}]
        elif mode == "layer-object":
            statement["subject"] = [{"name": "opt/venv/lib/python3.13/site-packages", "digest": {"sha256": layer_hex}}]
        elif mode == "empty":
            statement["subject"] = []
        elif mode == "null":
            statement["subject"] = None
        elif mode == "missing":
            pass
        elif mode == "wrong-whole-image-digest":
            other_digest = next(
                (d for p, d in platform_digests.items() if p != platform),
                "sha256:" + ("e" * 64),
            )
            statement["subject"] = [
                {
                    "name": f"pkg:docker/{repository}?platform={encoded_platform}",
                    "digest": {"sha256": other_digest.split(":", 1)[1]},
                }
            ]
        elif mode == "wrong-whole-image-platform":
            wrong_platform = "linux/arm64" if platform == "linux/amd64" else "linux/amd64"
            statement["subject"] = [
                {
                    "name": f"pkg:docker/{repository}?platform={quote(wrong_platform, safe='')}",
                    "digest": {"sha256": image_hex},
                }
            ]
        elif mode == "unknown-object":
            statement["subject"] = [{"name": "usr/bin/python3", "digest": {"sha256": "0" * 64}}]
        else:
            raise ValueError(f"Unsupported subject_mode: {mode!r}")

        in_toto_bytes = json.dumps(statement, sort_keys=True).encode("utf-8")
        in_toto_digest = _sha256_bytes(in_toto_bytes)
        blobs[in_toto_digest] = b"corrupted" if platform in tamper_spdx else in_toto_bytes

        att_config_bytes = b"{}"
        att_config_digest = _sha256_bytes(att_config_bytes)
        blobs[att_config_digest] = att_config_bytes

        att_layers = [
            {
                "mediaType": "application/vnd.in-toto+json",
                "digest": in_toto_digest,
                "size": len(in_toto_bytes),
                "annotations": {"in-toto.io/predicate-type": "https://spdx.dev/Document"},
            }
        ]
        if platform in extra_spdx:
            second_statement = {
                **statement,
                "predicate": {**spdx_doc, "name": f"{spdx_doc['name']}-duplicate"},
            }
            second_bytes = json.dumps(second_statement, sort_keys=True).encode("utf-8")
            second_digest = _sha256_bytes(second_bytes)
            blobs[second_digest] = second_bytes
            att_layers.append(
                {
                    "mediaType": "application/vnd.in-toto+json",
                    "digest": second_digest,
                    "size": len(second_bytes),
                    "annotations": {"in-toto.io/predicate-type": "https://spdx.dev/Document"},
                }
            )

        att_manifest = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": {
                "mediaType": "application/vnd.oci.image.config.v1+json",
                "digest": att_config_digest,
                "size": len(att_config_bytes),
            },
            "layers": att_layers,
        }
        att_manifest_bytes = json.dumps(att_manifest, sort_keys=True).encode("utf-8")
        att_digest = _sha256_bytes(att_manifest_bytes)
        blobs[att_digest] = att_manifest_bytes
        raw_manifests[f"{repository}@{att_digest}"] = att_manifest
        attestation_digests[platform] = att_digest

        ref_digest = "sha256:" + ("f" * 64) if platform in tamper_ref else image_digest
        index_manifests.append(
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": att_digest,
                "size": len(att_manifest_bytes),
                "platform": {"os": "unknown", "architecture": "unknown"},
                "annotations": {
                    "vnd.docker.reference.type": "attestation-manifest",
                    "vnd.docker.reference.digest": ref_digest,
                },
            }
        )

        if platform in dup_att:
            dup_stmt = {**statement, "predicate": {**spdx_doc, "name": f"{spdx_doc['name']}-second-att"}}
            dup_stmt_bytes = json.dumps(dup_stmt, sort_keys=True).encode("utf-8")
            dup_stmt_digest = _sha256_bytes(dup_stmt_bytes)
            blobs[dup_stmt_digest] = dup_stmt_bytes
            dup_att_manifest = {
                "schemaVersion": 2,
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": {
                    "mediaType": "application/vnd.oci.image.config.v1+json",
                    "digest": att_config_digest,
                    "size": len(att_config_bytes),
                },
                "layers": [
                    {
                        "mediaType": "application/vnd.in-toto+json",
                        "digest": dup_stmt_digest,
                        "size": len(dup_stmt_bytes),
                        "annotations": {"in-toto.io/predicate-type": "https://spdx.dev/Document"},
                    }
                ],
            }
            dup_att_bytes = json.dumps(dup_att_manifest, sort_keys=True).encode("utf-8")
            dup_att_digest = _sha256_bytes(dup_att_bytes)
            blobs[dup_att_digest] = dup_att_bytes
            raw_manifests[f"{repository}@{dup_att_digest}"] = dup_att_manifest
            index_manifests.append(
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": dup_att_digest,
                    "size": len(dup_att_bytes),
                    "platform": {"os": "unknown", "architecture": "unknown"},
                    "annotations": {
                        "vnd.docker.reference.type": "attestation-manifest",
                        "vnd.docker.reference.digest": ref_digest,
                    },
                }
            )

    inner_index = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": index_manifests,
    }
    inner_index_bytes = json.dumps(inner_index, sort_keys=True).encode("utf-8")
    inner_index_digest = _sha256_bytes(inner_index_bytes)
    blobs[inner_index_digest] = inner_index_bytes
    raw_manifests[f"{repository}@{inner_index_digest}"] = inner_index

    outer_index_bytes = json.dumps(
        {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": [
                {
                    "mediaType": "application/vnd.oci.image.index.v1+json",
                    "digest": inner_index_digest,
                    "size": len(inner_index_bytes),
                }
            ],
        },
        sort_keys=True,
    ).encode("utf-8")

    return OciBundle(
        repository=repository,
        index_digest=inner_index_digest,
        platform_digests=platform_digests,
        attestation_digests=attestation_digests,
        config_labels=config_labels_by_platform,
        raw_manifests=raw_manifests,
        blobs=blobs,
        outer_index_bytes=outer_index_bytes,
    )


def _write_oci_tar(path: Path, bundle: OciBundle) -> None:
    """Serialize an OciBundle into an OCI Image Layout tar archive."""
    with tarfile.open(path, "w") as archive:
        for name, data in (
            ("oci-layout", b'{"imageLayoutVersion":"1.0.0"}'),
            ("index.json", bundle.outer_index_bytes),
        ):
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        for digest, data in bundle.blobs.items():
            hex_digest = digest.split(":", 1)[1]
            info = tarfile.TarInfo(name=f"blobs/sha256/{hex_digest}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


@dataclass
class LoopbackRegistry:
    """In-process loopback OCI Distribution v2 blob server for verify-registry tests."""

    host_port: str
    blobs_by_repo_path: dict[str, dict[str, bytes]]
    requests: list[str]

    def register(self, bundle: OciBundle) -> None:
        _, repo_path = bundle.repository.split("/", 1)
        self.blobs_by_repo_path.setdefault(repo_path, {}).update(bundle.blobs)


@contextmanager
def _loopback_registry() -> Iterator[LoopbackRegistry]:
    """Start a local HTTP server on 127.0.0.1 serving /v2/<repo>/blobs/<digest>."""
    blobs_by_repo_path: dict[str, dict[str, bytes]] = {}
    requests: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            requests.append(self.path)
            if self.path.startswith("/v2/") and "/blobs/" in self.path:
                remainder = self.path[len("/v2/") :]
                repo_path, digest = remainder.split("/blobs/", 1)
                blob = blobs_by_repo_path.get(repo_path, {}).get(digest)
                if blob is not None:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(blob)))
                    self.end_headers()
                    self.wfile.write(blob)
                    return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield LoopbackRegistry(
            host_port=f"127.0.0.1:{port}",
            blobs_by_repo_path=blobs_by_repo_path,
            requests=requests,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _write_fake_registry_docker(
    tmp_path: Path,
    *,
    bundles: list[OciBundle],
    tags: dict[str, str] | None = None,
) -> Path:
    """Create a fake docker CLI that serves raw OCI manifests and forbids --format .SBOM."""
    raw: dict[str, dict] = {}
    labels_by_ref: dict[str, dict[str, str]] = {}
    for bundle in bundles:
        raw.update(bundle.raw_manifests)
        amd64_labels = bundle.config_labels.get("linux/amd64", {})
        labels_by_ref[f"{bundle.repository}@{bundle.index_digest}"] = amd64_labels
        for platform, digest in bundle.platform_digests.items():
            labels_by_ref[f"{bundle.repository}@{digest}"] = bundle.config_labels.get(platform, {})

    fixture_path = tmp_path / "registry-fixture.json"
    fixture_path.write_text(
        json.dumps({"raw": raw, "tags": tags or {}, "labels": labels_by_ref}),
        encoding="utf-8",
    )

    fake_docker = tmp_path / "docker"
    fake_docker.write_text(
        f"#!{sys.executable}\n"
        + """
import json, os, sys
from pathlib import Path
data = json.loads(Path(os.environ["FAKE_SBOM_REGISTRY"]).read_text(encoding="utf-8"))
args = sys.argv[1:]
if args[:3] == ["buildx", "imagetools", "inspect"]:
    ref = args[3]
    if "--raw" in args:
        if ref not in data["raw"]:
            print(f"404 Not Found: {ref}", file=sys.stderr)
            sys.exit(1)
        print(json.dumps(data["raw"][ref]))
    elif "--format" in args:
        fmt = args[args.index("--format") + 1]
        if ".SBOM" in fmt:
            print("ERROR: verify-registry must not rely on --format {{json .SBOM}}", file=sys.stderr)
            sys.exit(2)
        if "Manifest.Digest" in fmt:
            digest = data["tags"].get(ref)
            if digest is None:
                print(f"404 Not Found: {ref}", file=sys.stderr)
                sys.exit(1)
            print(digest)
        else:
            sys.exit(2)
    else:
        sys.exit(2)
elif args[:1] == ["pull"]:
    sys.exit(0)
elif args[:2] == ["image", "inspect"]:
    ref = args[2]
    fmt = args[args.index("--format") + 1]
    labels = data["labels"].get(ref, {})
    for key, value in labels.items():
        if key in fmt:
            print(value)
            sys.exit(0)
    print("")
else:
    sys.exit(2)
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)
    return fixture_path


def test_docker_publish_enables_buildkit_sbom_and_gates_latest_promotion() -> None:
    workflow = _load_yaml(DOCKER_WORKFLOW)
    publish = workflow["jobs"]["docker-publish"]
    steps = publish["steps"]

    assert publish["permissions"] == {"contents": "read", "packages": "write"}
    app_build_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Publish application image")
    updater_build_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Publish updater image")
    verify_idx = next(
        i for i, step in enumerate(steps) if step.get("name") == "Extract and verify published container SBOMs"
    )
    upload_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Upload published container SBOMs")
    immutable_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Publish immutable revision tags")
    promote_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Promote latest image pair")

    assert steps[app_build_idx]["with"]["sbom"] == "true"
    assert steps[updater_build_idx]["with"]["sbom"] == "true"
    assert app_build_idx < updater_build_idx < verify_idx < upload_idx < immutable_idx < promote_idx

    verify_step = steps[verify_idx]
    assert verify_step["env"]["APP_DIGEST"] == "${{ steps.app-build.outputs.digest }}"
    assert verify_step["env"]["UPDATER_DIGEST"] == "${{ steps.updater-build.outputs.digest }}"
    assert "python scripts/sbom.py verify-registry" in verify_step["run"]
    assert "--platforms linux/amd64,linux/arm64" in verify_step["run"]
    assert "ghcr.io/camptower/camptower@$APP_DIGEST" in verify_step["run"]
    assert "ghcr.io/camptower/camptower-updater@$UPDATER_DIGEST" in verify_step["run"]

    upload_step = steps[upload_idx]
    assert upload_step["uses"].startswith("actions/upload-artifact@")
    assert upload_step["with"]["if-no-files-found"] == "error"
    assert int(upload_step["with"]["retention-days"]) >= 30

    promote_step = steps[promote_idx]
    assert promote_step["env"]["VERIFIED_APP_DIGEST"] == "${{ steps.app-build.outputs.digest }}"
    assert promote_step["env"]["VERIFIED_UPDATER_DIGEST"] == "${{ steps.updater-build.outputs.digest }}"


def test_docker_test_runs_oci_sbom_probe_without_write_permissions() -> None:
    workflow = _load_yaml(DOCKER_WORKFLOW)
    test_job = workflow["jobs"]["docker-test"]
    steps = test_job["steps"]

    assert test_job["permissions"] == {"contents": "read"}
    assert "secrets" not in str(test_job)

    probe = next(step for step in steps if step.get("name") == "Generate and verify container SBOMs")
    assert "--sbom=true" in probe["run"]
    assert "type=oci,dest=" in probe["run"]
    assert "--tag ghcr.io/camptower/camptower:sbom-probe" in probe["run"]
    assert "--tag ghcr.io/camptower/camptower-updater:sbom-probe" in probe["run"]
    assert "python scripts/sbom.py verify-oci" in probe["run"]
    for build_arg in (
        "APP_VERSION=$APP_VERSION",
        "APP_REVISION=$APP_REVISION",
        "APP_BUILD_DATE=$APP_BUILD_DATE",
        "APP_CHANGE=$APP_CHANGE",
        "APP_CHANGELOG=$APP_CHANGELOG",
        "MIGRATION_MANIFEST=$MIGRATION_MANIFEST",
    ):
        assert build_arg in probe["run"]

    upload = next(step for step in steps if step.get("name") == "Upload container SBOM probe")
    assert upload["uses"].startswith("actions/upload-artifact@")
    assert upload["with"]["if-no-files-found"] == "error"


def test_release_workflow_verifies_sboms_before_prod_promotion() -> None:
    workflow = _load_yaml(RELEASE_WORKFLOW)
    job = workflow["jobs"]["promote-prod"]
    steps = job["steps"]

    assert job["permissions"] == {"contents": "read", "packages": "write"}
    verify_idx = next(
        i for i, step in enumerate(steps) if step.get("name") == "Verify container SBOM attestations before promotion"
    )
    upload_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Upload production container SBOMs")
    promote_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Promote production image pair")
    assert verify_idx < upload_idx < promote_idx

    verify_step = steps[verify_idx]
    assert verify_step.get("id") == "sbom-gate"
    assert "scripts/sbom.py verify-registry" in verify_step["run"]
    assert "--platforms linux/amd64,linux/arm64" in verify_step["run"]
    assert "app_digest=" in verify_step["run"]
    assert "updater_digest=" in verify_step["run"]
    assert "UPDATER_REVISION" in verify_step["run"]

    upload_step = steps[upload_idx]
    assert upload_step["uses"].startswith("actions/upload-artifact@")
    assert upload_step["with"]["if-no-files-found"] == "error"

    promote_step = steps[promote_idx]
    assert promote_step["env"]["VERIFIED_APP_DIGEST"] == "${{ steps.sbom-gate.outputs.app_digest }}"
    assert promote_step["env"]["VERIFIED_UPDATER_DIGEST"] == "${{ steps.sbom-gate.outputs.updater_digest }}"


@pytest.mark.parametrize(
    "scenario",
    ["", "app_swapped", "updater_swapped", "missing_verified_app", "invalid_verified_updater"],
)
def test_release_promotion_rejects_tag_swap_after_sbom_gate_before_any_write(tmp_path: Path, scenario: str) -> None:
    """Execute the real release.yml promotion script and verify tag drift fails before any write."""
    revision = "a" * 40
    app = "ghcr.io/example/app"
    updater = "ghcr.io/example/updater"
    old_app, old_updater = "sha256:" + "1" * 64, "sha256:" + "2" * 64
    verified_app, verified_updater = "sha256:" + "3" * 64, "sha256:" + "4" * 64
    swapped_app, swapped_updater = "sha256:" + "5" * 64, "sha256:" + "6" * 64

    state = {
        "tags": {
            f"{app}:latest": swapped_app if scenario == "app_swapped" else verified_app,
            f"{updater}:latest": swapped_updater if scenario == "updater_swapped" else verified_updater,
            f"{app}:prod": old_app,
            f"{updater}:prod": old_updater,
        },
        "writes": [],
    }
    state_path = tmp_path / "release-swap-state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    fake_docker = tmp_path / "docker"
    fake_docker.write_text(
        f"#!{sys.executable}\n"
        + f"""
import json, os, sys
from pathlib import Path
path = Path(os.environ["FAKE_REGISTRY"])
state = json.loads(path.read_text(encoding="utf-8"))
args = sys.argv[1:]
if args[:3] == ["buildx", "imagetools", "inspect"]:
    ref = args[3]
    if ref not in state["tags"]:
        print("404 Not Found", file=sys.stderr)
        sys.exit(1)
    print(state["tags"][ref])
elif args[:2] == ["image", "inspect"]:
    # Swapped image still carries the EXACT SAME Git revision!
    print({revision!r})
elif args[:3] == ["buildx", "imagetools", "create"]:
    tag = args[args.index("--tag") + 1]
    digest = args[-1].split("@", 1)[1]
    state["tags"][tag] = digest
    state["writes"].append([tag, digest])
    path.write_text(json.dumps(state), encoding="utf-8")
elif args[:1] == ["pull"]:
    sys.exit(0)
else:
    sys.exit(2)
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    steps = _load_yaml(RELEASE_WORKFLOW)["jobs"]["promote-prod"]["steps"]
    script = next(step["run"] for step in steps if step.get("name") == "Promote production image pair")
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "FAKE_REGISTRY": str(state_path),
        "REGISTRY": "ghcr.io/example",
        "APP": "app",
        "UPDATER": "updater",
        "VERIFIED_APP_DIGEST": "" if scenario == "missing_verified_app" else verified_app,
        "VERIFIED_UPDATER_DIGEST": "not-a-digest" if scenario == "invalid_verified_updater" else verified_updater,
    }
    result = subprocess.run(
        ["bash"],
        input=f"git() {{ printf '%s' '{revision}'; }}\n" + script,
        text=True,
        capture_output=True,
        timeout=15,
        env=env,
    )
    final = json.loads(state_path.read_text(encoding="utf-8"))
    if scenario == "":
        assert result.returncode == 0, result.stderr
        assert final["tags"][f"{app}:prod-{revision}"] == verified_app
        assert final["tags"][f"{updater}:prod-{revision}"] == verified_updater
        assert final["tags"][f"{app}:prod"] == verified_app
        assert final["tags"][f"{updater}:prod"] == verified_updater
    else:
        assert result.returncode != 0
        assert final["writes"] == []
        assert final["tags"][f"{app}:prod"] == old_app
        assert final["tags"][f"{updater}:prod"] == old_updater


@pytest.mark.parametrize(
    "scenario",
    ["", "app_swapped", "updater_swapped", "missing_verified_app", "invalid_verified_updater"],
)
def test_docker_latest_promotion_rejects_tag_swap_before_any_write(tmp_path: Path, scenario: str) -> None:
    """Execute the real docker.yml latest promotion script and verify tag drift fails before any write."""
    tested_sha = "b" * 40
    app = "ghcr.io/camptower/camptower"
    updater = "ghcr.io/camptower/camptower-updater"
    old_app, old_updater = "sha256:" + "1" * 64, "sha256:" + "2" * 64
    verified_app, verified_updater = "sha256:" + "3" * 64, "sha256:" + "4" * 64
    swapped_app, swapped_updater = "sha256:" + "5" * 64, "sha256:" + "6" * 64

    state = {
        "tags": {
            f"{app}:{tested_sha}": swapped_app if scenario == "app_swapped" else verified_app,
            f"{updater}:{tested_sha}": swapped_updater if scenario == "updater_swapped" else verified_updater,
            f"{app}:latest": old_app,
            f"{updater}:latest": old_updater,
        },
        "writes": [],
    }
    state_path = tmp_path / "latest-swap-state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    fake_docker = tmp_path / "docker"
    fake_docker.write_text(
        f"#!{sys.executable}\n"
        + """
import json, os, sys
from pathlib import Path
path = Path(os.environ["FAKE_REGISTRY"])
state = json.loads(path.read_text(encoding="utf-8"))
args = sys.argv[1:]
if args[:3] == ["buildx", "imagetools", "inspect"]:
    ref = args[3]
    digest = ref.split("@", 1)[1] if "@" in ref else state["tags"].get(ref)
    if digest is None:
        print("404 Not Found", file=sys.stderr)
        sys.exit(1)
    print(digest)
elif args[:3] == ["buildx", "imagetools", "create"]:
    tag = args[args.index("--tag") + 1]
    digest = args[-1].split("@", 1)[1]
    state["tags"][tag] = digest
    state["writes"].append([tag, digest])
    path.write_text(json.dumps(state), encoding="utf-8")
else:
    sys.exit(2)
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    fake_git = tmp_path / "git"
    fake_git.write_text(
        f"#!{sys.executable}\nprint({(tested_sha + chr(9) + 'refs/heads/main')!r})\n",
        encoding="utf-8",
    )
    fake_git.chmod(0o755)

    steps = _load_yaml(DOCKER_WORKFLOW)["jobs"]["docker-publish"]["steps"]
    script = next(step["run"] for step in steps if step.get("name") == "Promote latest image pair")
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "FAKE_REGISTRY": str(state_path),
        "TESTED_SHA": tested_sha,
        "VERIFIED_APP_DIGEST": "" if scenario == "missing_verified_app" else verified_app,
        "VERIFIED_UPDATER_DIGEST": "not-a-digest" if scenario == "invalid_verified_updater" else verified_updater,
    }
    result = subprocess.run(
        ["bash"],
        input=script,
        text=True,
        capture_output=True,
        timeout=15,
        env=env,
    )
    final = json.loads(state_path.read_text(encoding="utf-8"))
    if scenario == "":
        assert result.returncode == 0, result.stderr
        assert final["tags"][f"{app}:latest"] == verified_app
        assert final["tags"][f"{updater}:latest"] == verified_updater
    else:
        assert result.returncode != 0
        assert final["writes"] == []
        assert final["tags"][f"{app}:latest"] == old_app
        assert final["tags"][f"{updater}:latest"] == old_updater


def test_docs_sbom_local_oci_probe_passes_required_build_args() -> None:
    content = SBOM_DOC.read_text(encoding="utf-8")
    assert "### 4." in content and "## Grenzen" in content
    probe_section = content.split("### 4.", 1)[1].split("## Grenzen", 1)[0]
    for required_arg in (
        "APP_VERSION",
        "APP_REVISION",
        "APP_BUILD_DATE",
        "APP_CHANGE",
        "APP_CHANGELOG",
        "MIGRATION_MANIFEST",
    ):
        assert "--build-arg" in probe_section
        assert f"{required_arg}=" in probe_section
    assert probe_section.count("APP_REVISION=") >= 2
    assert probe_section.count("APP_BUILD_DATE=") >= 2
    assert probe_section.count("MIGRATION_MANIFEST=") >= 2
    assert "--tag ghcr.io/camptower/camptower:sbom-probe" in probe_section
    assert "--tag ghcr.io/camptower/camptower-updater:sbom-probe" in probe_section


@pytest.mark.parametrize(
    "subject_mode",
    ["whole-image-purl", "whole-image-purl-tagged", "whole-image-underscore", "config-object", "layer-object"],
)
def test_sbom_verify_oci_extracts_valid_multiarch_spdx_and_supports_buildkit_subjects(
    tmp_path: Path, subject_mode: str
) -> None:
    app_tar = tmp_path / "app.oci.tar"
    updater_tar = tmp_path / "updater.oci.tar"
    app_bundle = _build_oci_bundle(
        target="app",
        repository="ghcr.io/camptower/camptower",
        platforms=("linux/amd64", "linux/arm64"),
        subject_mode=subject_mode,
    )
    updater_bundle = _build_oci_bundle(
        target="updater",
        repository="ghcr.io/camptower/camptower-updater",
        platforms=("linux/amd64", "linux/arm64"),
        subject_mode=subject_mode,
    )
    _write_oci_tar(app_tar, app_bundle)
    _write_oci_tar(updater_tar, updater_bundle)

    out_dir = tmp_path / "sboms"
    summary_file = tmp_path / "summary.md"
    result = subprocess.run(
        [
            sys.executable,
            str(SBOM_SCRIPT),
            "verify-oci",
            "--version",
            DEFAULT_VERSION,
            "--revision",
            DEFAULT_REVISION,
            "--created",
            DEFAULT_CREATED,
            "--oci",
            f"app=ghcr.io/camptower/camptower={app_tar}",
            "--oci",
            f"updater=ghcr.io/camptower/camptower-updater={updater_tar}",
            "--platforms",
            "linux/amd64,linux/arm64",
            "--output-dir",
            str(out_dir),
            "--summary-file",
            str(summary_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    manifest = json.loads((out_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 1
    assert manifest["format"] == "SPDX-2.3"
    assert manifest["version"] == DEFAULT_VERSION
    assert manifest["revision"] == DEFAULT_REVISION
    assert len(manifest["images"]) == 2

    app_entry = next(img for img in manifest["images"] if img["target"] == "app")
    assert app_entry["repository"] == "ghcr.io/camptower/camptower"
    assert app_entry["index_digest"] == app_bundle.index_digest
    assert [p["platform"] for p in app_entry["platforms"]] == ["linux/amd64", "linux/arm64"]
    app_spdx_hashes = set()
    for plat in app_entry["platforms"]:
        platform_name = plat["platform"]
        assert plat["image_digest"] == app_bundle.platform_digests[platform_name]
        assert plat["attestation_digest"] == app_bundle.attestation_digests[platform_name]
        spdx_file = out_dir / plat["spdx_file"]
        assert spdx_file.is_file()
        assert plat["spdx_sha256"] == hashlib.sha256(spdx_file.read_bytes()).hexdigest()
        app_spdx_hashes.add(plat["spdx_sha256"])
        assert plat["pypi_package_count"] >= 12
        assert plat["os_package_count"] >= 2
    # AMD64 and ARM64 SBOMs are genuinely distinct artifacts.
    assert len(app_spdx_hashes) == 2

    updater_entry = next(img for img in manifest["images"] if img["target"] == "updater")
    assert updater_entry["index_digest"] == updater_bundle.index_digest
    assert [p["platform"] for p in updater_entry["platforms"]] == ["linux/amd64", "linux/arm64"]
    for plat in updater_entry["platforms"]:
        assert plat["image_digest"] == updater_bundle.platform_digests[plat["platform"]]

    summary_text = summary_file.read_text(encoding="utf-8")
    assert "ghcr.io/camptower/camptower" in summary_text
    assert app_bundle.index_digest in summary_text
    assert DEFAULT_VERSION in summary_text


@pytest.mark.parametrize(
    ("scenario", "expected_keywords"),
    [
        ("missing_attestation", ("attestation",)),
        ("mismatched_reference_digest", ("attestation",)),
        ("duplicate_attestation", ("attestation",)),
        ("duplicate_platform", ("platform",)),
        ("multiple_spdx_layers", ("spdx",)),
        ("missing_subject", ("subject",)),
        ("empty_subject", ("subject",)),
        ("null_subject", ("subject",)),
        ("wrong_whole_image_digest", ("subject",)),
        ("wrong_whole_image_platform", ("platform", "subject")),
        ("unknown_object_subject", ("subject",)),
        ("corrupted_blob", ("digest mismatch",)),
        ("corrupted_config_blob", ("digest mismatch",)),
        ("missing_required_dep", ("django",)),
        ("null_version", ("django",)),
        ("dev_package_leak", ("pytest",)),
        ("npm_dev_leak", ("@playwright/test",)),
        ("missing_os_packages", ("os packages",)),
    ],
)
def test_sbom_verify_oci_rejects_incomplete_tampered_or_ambiguous_sboms(
    tmp_path: Path, scenario: str, expected_keywords: tuple[str, ...]
) -> None:
    bundle_kwargs: dict = {
        "target": "app",
        "repository": "ghcr.io/camptower/camptower",
        "platforms": ("linux/amd64", "linux/arm64"),
    }
    spdx_arm64_kwargs: dict = {"target": "app", "platform": "linux/arm64"}

    if scenario == "missing_attestation":
        bundle_kwargs["drop_attestation_for"] = {"linux/arm64"}
    elif scenario == "mismatched_reference_digest":
        bundle_kwargs["tamper_reference_digest_for"] = {"linux/arm64"}
    elif scenario == "duplicate_attestation":
        bundle_kwargs["duplicate_attestation_for"] = {"linux/arm64"}
    elif scenario == "duplicate_platform":
        bundle_kwargs["duplicate_platform_for"] = {"linux/arm64"}
    elif scenario == "multiple_spdx_layers":
        bundle_kwargs["extra_spdx_layer_for"] = {"linux/arm64"}
    elif scenario == "missing_subject":
        bundle_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "missing"}
    elif scenario == "empty_subject":
        bundle_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "empty"}
    elif scenario == "null_subject":
        bundle_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "null"}
    elif scenario == "wrong_whole_image_digest":
        bundle_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "wrong-whole-image-digest"}
    elif scenario == "wrong_whole_image_platform":
        bundle_kwargs["subject_mode"] = {
            "linux/amd64": "whole-image-purl",
            "linux/arm64": "wrong-whole-image-platform",
        }
    elif scenario == "unknown_object_subject":
        bundle_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "unknown-object"}
    elif scenario == "corrupted_blob":
        bundle_kwargs["tamper_spdx_blob_for"] = {"linux/arm64"}
    elif scenario == "corrupted_config_blob":
        bundle_kwargs["tamper_config_blob_for"] = {"linux/arm64"}
    elif scenario == "missing_required_dep":
        spdx_arm64_kwargs["drop_names"] = {"Django"}
    elif scenario == "null_version":
        spdx_arm64_kwargs["null_version_for"] = "Django"
    elif scenario == "dev_package_leak":
        spdx_arm64_kwargs["extra_packages"] = [
            {
                "SPDXID": "SPDXRef-DevLeak",
                "name": "pytest",
                "versionInfo": "9.2.0",
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": "pkg:pypi/pytest@9.2.0",
                    }
                ],
            }
        ]
    elif scenario == "npm_dev_leak":
        spdx_arm64_kwargs["extra_packages"] = [
            {
                "SPDXID": "SPDXRef-NpmLeak",
                "name": "@playwright/test",
                "versionInfo": "1.65.2",
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": "pkg:npm/%40playwright/test@1.65.2",
                    }
                ],
            }
        ]
    elif scenario == "missing_os_packages":
        spdx_arm64_kwargs["drop_names"] = {"openssl", "libc6", "libffi8"}

    bundle_kwargs["spdx_by_platform"] = {
        "linux/amd64": _sample_spdx(target="app", platform="linux/amd64"),
        "linux/arm64": _sample_spdx(**spdx_arm64_kwargs),
    }

    app_tar = tmp_path / "app.oci.tar"
    _write_oci_tar(app_tar, _build_oci_bundle(**bundle_kwargs))

    result = subprocess.run(
        [
            sys.executable,
            str(SBOM_SCRIPT),
            "verify-oci",
            "--version",
            DEFAULT_VERSION,
            "--revision",
            DEFAULT_REVISION,
            "--created",
            DEFAULT_CREATED,
            "--oci",
            f"app=ghcr.io/camptower/camptower={app_tar}",
            "--platforms",
            "linux/amd64,linux/arm64",
            "--output-dir",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    stderr_lower = result.stderr.lower()
    assert any(keyword in stderr_lower for keyword in expected_keywords), result.stderr


@pytest.mark.parametrize(
    ("target", "scenario", "cli_overrides", "label_overrides", "expected_keyword"),
    [
        (
            "app",
            "arm64_revision_mismatch",
            {},
            {"linux/arm64": {"org.opencontainers.image.revision": "b" * 40}},
            "revision",
        ),
        (
            "app",
            "arm64_version_mismatch",
            {},
            {"linux/arm64": {"org.opencontainers.image.version": "999"}},
            "version",
        ),
        (
            "app",
            "arm64_created_mismatch",
            {},
            {"linux/arm64": {"org.opencontainers.image.created": "2026-12-20T00:00:00Z"}},
            "created",
        ),
        (
            "app",
            "version_development",
            {},
            {"linux/amd64": {"org.opencontainers.image.version": "development"}},
            "version",
        ),
        (
            "app",
            "version_unknown",
            {},
            {"linux/amd64": {"org.opencontainers.image.version": "unknown"}},
            "version",
        ),
        (
            "app",
            "revision_unknown",
            {},
            {"linux/amd64": {"org.opencontainers.image.revision": "unknown"}},
            "revision",
        ),
        (
            "app",
            "created_unknown",
            {},
            {"linux/amd64": {"org.opencontainers.image.created": "unknown"}},
            "created",
        ),
        (
            "app",
            "missing_version_label",
            {},
            {"linux/arm64": {"org.opencontainers.image.version": None}},
            "version",
        ),
        (
            "updater",
            "updater_arm64_revision_mismatch",
            {},
            {"linux/arm64": {"org.opencontainers.image.revision": "b" * 40}},
            "revision",
        ),
        (
            "updater",
            "updater_arm64_created_mismatch",
            {},
            {"linux/arm64": {"org.opencontainers.image.created": "2026-12-20T00:00:00Z"}},
            "created",
        ),
        (
            "updater",
            "updater_missing_revision",
            {},
            {"linux/amd64": {"org.opencontainers.image.revision": None}},
            "revision",
        ),
        (
            "app",
            "cli_version_development",
            {"version": "development"},
            {
                "linux/amd64": {"org.opencontainers.image.version": "development"},
                "linux/arm64": {"org.opencontainers.image.version": "development"},
            },
            "version",
        ),
        (
            "app",
            "cli_created_unknown",
            {"created": "unknown"},
            {
                "linux/amd64": {"org.opencontainers.image.created": "unknown"},
                "linux/arm64": {"org.opencontainers.image.created": "unknown"},
            },
            "created",
        ),
    ],
)
def test_sbom_verify_oci_rejects_mismatched_or_default_config_labels(
    tmp_path: Path,
    target: str,
    scenario: str,
    cli_overrides: dict[str, str],
    label_overrides: dict[str, dict[str, str | None]],
    expected_keyword: str,
) -> None:
    repo = "ghcr.io/camptower/camptower" if target == "app" else "ghcr.io/camptower/camptower-updater"
    tar_path = tmp_path / f"{target}-{scenario}.oci.tar"
    bundle = _build_oci_bundle(
        target=target,
        repository=repo,
        platforms=("linux/amd64", "linux/arm64"),
        label_overrides=label_overrides,
    )
    _write_oci_tar(tar_path, bundle)

    result = subprocess.run(
        [
            sys.executable,
            str(SBOM_SCRIPT),
            "verify-oci",
            "--version",
            cli_overrides.get("version", DEFAULT_VERSION),
            "--revision",
            cli_overrides.get("revision", DEFAULT_REVISION),
            "--created",
            cli_overrides.get("created", DEFAULT_CREATED),
            "--oci",
            f"{target}={repo}={tar_path}",
            "--platforms",
            "linux/amd64,linux/arm64",
            "--output-dir",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert expected_keyword in result.stderr.lower(), result.stderr


@pytest.mark.parametrize(
    "subject_mode",
    ["whole-image-purl", "whole-image-underscore", "config-object", "layer-object"],
)
def test_sbom_verify_registry_verifies_full_digest_chain_and_buildkit_subjects(
    tmp_path: Path, subject_mode: str
) -> None:
    with _loopback_registry() as registry:
        app_repo = f"{registry.host_port}/camptower/camptower"
        updater_repo = f"{registry.host_port}/camptower/camptower-updater"
        app_bundle = _build_oci_bundle(
            target="app",
            repository=app_repo,
            platforms=("linux/amd64", "linux/arm64"),
            subject_mode=subject_mode,
        )
        updater_bundle = _build_oci_bundle(
            target="updater",
            repository=updater_repo,
            platforms=("linux/amd64", "linux/arm64"),
            subject_mode=subject_mode,
        )
        registry.register(app_bundle)
        registry.register(updater_bundle)
        fixture_path = _write_fake_registry_docker(tmp_path, bundles=[app_bundle, updater_bundle])

        out_dir = tmp_path / "published"
        result = subprocess.run(
            [
                sys.executable,
                str(SBOM_SCRIPT),
                "verify-registry",
                "--version",
                DEFAULT_VERSION,
                "--revision",
                DEFAULT_REVISION,
                "--created",
                DEFAULT_CREATED,
                "--image",
                f"app={app_repo}@{app_bundle.index_digest}",
                "--image",
                f"updater={updater_repo}@{updater_bundle.index_digest}",
                "--platforms",
                "linux/amd64,linux/arm64",
                "--output-dir",
                str(out_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
            env={
                **os.environ,
                "PATH": f"{tmp_path}:{os.environ['PATH']}",
                "FAKE_SBOM_REGISTRY": str(fixture_path),
            },
        )
        assert result.returncode == 0, result.stderr
        # Verify raw OCI blobs (config + SPDX statements) were actually fetched over HTTP.
        assert len(registry.requests) >= 8

        manifest = json.loads((out_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
        assert manifest["source"] == "oci-registry"
        assert len(manifest["images"]) == 2
        for img in manifest["images"]:
            assert [p["platform"] for p in img["platforms"]] == ["linux/amd64", "linux/arm64"]
            hashes = {p["spdx_sha256"] for p in img["platforms"]}
            assert len(hashes) == 2
            for plat in img["platforms"]:
                assert (out_dir / plat["spdx_file"]).is_file()


@pytest.mark.parametrize(
    ("failure", "expected_keywords"),
    [
        ("bad_digest", ("digest-pinned",)),
        ("missing_attestation_in_index", ("attestation",)),
        ("duplicate_attestation", ("attestation",)),
        ("duplicate_platform", ("platform",)),
        ("multiple_spdx_layers", ("spdx",)),
        ("missing_subject", ("subject",)),
        ("empty_subject", ("subject",)),
        ("wrong_whole_image_digest", ("subject",)),
        ("wrong_whole_image_platform", ("platform", "subject")),
        ("unknown_object_subject", ("subject",)),
        ("corrupted_spdx_blob", ("digest mismatch",)),
        ("corrupted_config_blob", ("digest mismatch",)),
        ("arm64_revision_mismatch", ("revision",)),
        ("arm64_version_mismatch", ("version",)),
        ("arm64_created_mismatch", ("created",)),
        ("updater_arm64_revision_mismatch", ("revision",)),
        ("version_development", ("version",)),
    ],
)
def test_sbom_verify_registry_rejects_invalid_bindings_subjects_and_labels(
    tmp_path: Path, failure: str, expected_keywords: tuple[str, ...]
) -> None:
    with _loopback_registry() as registry:
        app_repo = f"{registry.host_port}/camptower/camptower"
        updater_repo = f"{registry.host_port}/camptower/camptower-updater"
        app_kwargs: dict = {
            "target": "app",
            "repository": app_repo,
            "platforms": ("linux/amd64", "linux/arm64"),
        }
        updater_kwargs: dict = {
            "target": "updater",
            "repository": updater_repo,
            "platforms": ("linux/amd64", "linux/arm64"),
        }

        if failure == "missing_attestation_in_index":
            app_kwargs["drop_attestation_for"] = {"linux/arm64"}
        elif failure == "duplicate_attestation":
            app_kwargs["duplicate_attestation_for"] = {"linux/arm64"}
        elif failure == "duplicate_platform":
            app_kwargs["duplicate_platform_for"] = {"linux/arm64"}
        elif failure == "multiple_spdx_layers":
            app_kwargs["extra_spdx_layer_for"] = {"linux/arm64"}
        elif failure == "missing_subject":
            app_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "missing"}
        elif failure == "empty_subject":
            app_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "empty"}
        elif failure == "wrong_whole_image_digest":
            app_kwargs["subject_mode"] = {
                "linux/amd64": "whole-image-purl",
                "linux/arm64": "wrong-whole-image-digest",
            }
        elif failure == "wrong_whole_image_platform":
            app_kwargs["subject_mode"] = {
                "linux/amd64": "whole-image-purl",
                "linux/arm64": "wrong-whole-image-platform",
            }
        elif failure == "unknown_object_subject":
            app_kwargs["subject_mode"] = {"linux/amd64": "whole-image-purl", "linux/arm64": "unknown-object"}
        elif failure == "corrupted_spdx_blob":
            app_kwargs["tamper_spdx_blob_for"] = {"linux/arm64"}
        elif failure == "corrupted_config_blob":
            app_kwargs["tamper_config_blob_for"] = {"linux/arm64"}
        elif failure == "arm64_revision_mismatch":
            app_kwargs["label_overrides"] = {"linux/arm64": {"org.opencontainers.image.revision": "b" * 40}}
        elif failure == "arm64_version_mismatch":
            app_kwargs["label_overrides"] = {"linux/arm64": {"org.opencontainers.image.version": "999"}}
        elif failure == "arm64_created_mismatch":
            app_kwargs["label_overrides"] = {
                "linux/arm64": {"org.opencontainers.image.created": "2026-12-19T00:00:00Z"}
            }
        elif failure == "updater_arm64_revision_mismatch":
            updater_kwargs["label_overrides"] = {"linux/arm64": {"org.opencontainers.image.revision": "b" * 40}}
        elif failure == "version_development":
            app_kwargs["label_overrides"] = {"linux/amd64": {"org.opencontainers.image.version": "development"}}

        app_bundle = _build_oci_bundle(**app_kwargs)
        updater_bundle = _build_oci_bundle(**updater_kwargs)
        registry.register(app_bundle)
        registry.register(updater_bundle)
        fixture_path = _write_fake_registry_docker(tmp_path, bundles=[app_bundle, updater_bundle])

        app_ref = f"{app_repo}:latest" if failure == "bad_digest" else f"{app_repo}@{app_bundle.index_digest}"
        result = subprocess.run(
            [
                sys.executable,
                str(SBOM_SCRIPT),
                "verify-registry",
                "--version",
                DEFAULT_VERSION,
                "--revision",
                DEFAULT_REVISION,
                "--created",
                DEFAULT_CREATED,
                "--image",
                f"app={app_ref}",
                "--image",
                f"updater={updater_repo}@{updater_bundle.index_digest}",
                "--platforms",
                "linux/amd64,linux/arm64",
                "--output-dir",
                str(tmp_path / "published"),
            ],
            capture_output=True,
            text=True,
            check=False,
            env={
                **os.environ,
                "PATH": f"{tmp_path}:{os.environ['PATH']}",
                "FAKE_SBOM_REGISTRY": str(fixture_path),
            },
        )
        assert result.returncode != 0
        stderr_lower = result.stderr.lower()
        assert any(keyword in stderr_lower for keyword in expected_keywords), result.stderr


def test_sbom_validate_file_handles_document_root_and_updater_policy(tmp_path: Path) -> None:
    app_spdx = _sample_spdx(
        target="app",
        extra_packages=[{"SPDXID": "SPDXRef-DocumentRoot-Image-camptower", "name": "camptower"}],
    )
    app_file = tmp_path / "app.spdx.json"
    app_file.write_text(json.dumps(app_spdx), encoding="utf-8")

    ok = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "app", "--file", str(app_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stderr
    assert "OK app: SPDX-2.3" in ok.stdout

    updater_without_pg = _sample_spdx(target="updater", drop_names={"postgresql17-client"})
    updater_file = tmp_path / "updater-no-pg.spdx.json"
    updater_file.write_text(json.dumps(updater_without_pg), encoding="utf-8")

    missing_pg = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "updater", "--file", str(updater_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing_pg.returncode == 1
    assert "postgresql" in missing_pg.stderr.lower()


@pytest.mark.parametrize(
    ("target", "spdx_kwargs", "expected_keyword"),
    [
        ("app", {"spdx_version": "SPDX-2.2"}, "spdx"),
        ("app", {"spdx_version": "SPDX-2.4"}, "spdx"),
        (
            "app",
            {"extra_packages": [{"SPDXID": "SPDXRef-NoPurlPytest", "name": "pytest", "versionInfo": "9.2.0"}]},
            "pytest",
        ),
        (
            "app",
            {"extra_packages": [{"SPDXID": "SPDXRef-NoPurlFactoryBoy", "name": "factory_boy", "versionInfo": "3.3.3"}]},
            "factory-boy",
        ),
        (
            "app",
            {
                "extra_packages": [
                    {"SPDXID": "SPDXRef-NoPurlFactoryBoyHyphen", "name": "factory-boy", "versionInfo": "3.3.3"}
                ]
            },
            "factory-boy",
        ),
        ("app", {"version_overrides": {"gunicorn": "27.0.0"}}, "gunicorn"),
        ("app", {"version_overrides": {"gunicorn": "27.0.2"}}, "gunicorn"),
        ("app", {"version_overrides": {"Django": "6.1.3"}}, "django"),
        ("app", {"version_overrides": {"Django": "6.2.0"}}, "django"),
        ("app", {"version_overrides": {"cryptography": "50.0.1"}}, "cryptography"),
        ("app", {"version_overrides": {"cryptography": "52.0.0"}}, "cryptography"),
        ("updater", {"version_overrides": {"cryptography": "50.0.1"}}, "cryptography"),
        ("updater", {"version_overrides": {"cryptography": "52.0.0"}}, "cryptography"),
    ],
)
def test_sbom_validate_file_rejects_wrong_spdx_version_purl_less_dev_leaks_and_constraint_violations(
    tmp_path: Path, target: str, spdx_kwargs: dict, expected_keyword: str
) -> None:
    spdx_doc = _sample_spdx(target=target, **spdx_kwargs)
    spdx_file = tmp_path / f"{target}-invalid.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", target, "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert expected_keyword in result.stderr.lower(), result.stderr


@pytest.mark.parametrize(
    ("target", "version_overrides"),
    [
        ("app", {"Django": "6.1.9", "cryptography": "51.2.0", "gunicorn": "27.0.1"}),
        ("updater", {"cryptography": "51.2.0"}),
    ],
)
def test_sbom_validate_file_accepts_valid_in_range_runtime_versions(
    tmp_path: Path, target: str, version_overrides: dict[str, str]
) -> None:
    spdx_doc = _sample_spdx(target=target, version_overrides=version_overrides)
    spdx_file = tmp_path / f"{target}-valid.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", target, "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert f"OK {target}: SPDX-2.3" in result.stdout


def _spdx_package(spdx_id: str, name: str, version: str, purl: str) -> dict:
    """Build a minimal SPDX package entry carrying a single PURL external reference."""
    return {
        "SPDXID": spdx_id,
        "name": name,
        "versionInfo": version,
        "externalRefs": [
            {
                "referenceCategory": "PACKAGE-MANAGER",
                "referenceType": "purl",
                "referenceLocator": purl,
            }
        ],
    }


def test_sbom_validate_file_accepts_pep770_pillow_subcomponents_and_qualifiers(tmp_path: Path) -> None:
    """Ignore PEP 770 #subpath and namespaced PyPI subcomponents while keeping top-level wheel qualifiers."""
    spdx_doc = _sample_spdx(
        target="app",
        drop_names={"Pillow"},
        extra_packages=[
            _spdx_package("SPDXRef-PillowTop", "Pillow", "13.0.0", "pkg:pypi/pillow@13.0.0"),
            _spdx_package(
                "SPDXRef-PillowWheel",
                "Pillow",
                "13.0.0",
                "pkg:pypi/pillow@13.0.0?file_name=pillow-13.0.0-cp313-cp313-manylinux_2_27_x86_64.whl",
            ),
            _spdx_package("SPDXRef-PillowRaqm", "raqm", "0.11.0", "pkg:pypi/pillow@13.0.0#thirdparty/raqm"),
            _spdx_package(
                "SPDXRef-PillowFribidi", "fribidi-shim", "1.x", "pkg:pypi/pillow@13.0.0#thirdparty/fribidi-shim"
            ),
            _spdx_package("SPDXRef-PillowAvif", "PIL._avif", "13.0.0", "pkg:pypi/pillow@13.0.0#c-ext/PIL._avif"),
            _spdx_package("SPDXRef-PillowRaqmNamespaced", "raqm", "0.11.0", "pkg:pypi/pillow/thirdparty/raqm@0.11.0"),
        ],
    )
    spdx_file = tmp_path / "app-pep770-pillow.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "app", "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "OK app: SPDX-2.3" in result.stdout


def test_sbom_validate_file_accepts_generic_pep770_subcomponent_for_other_dep(tmp_path: Path) -> None:
    """Apply subpath filtering generically to any runtime PyPI dependency, not just Pillow."""
    spdx_doc = _sample_spdx(
        target="app",
        extra_packages=[
            _spdx_package(
                "SPDXRef-CryptoShim",
                "openssl-shim",
                "0.9.0",
                "pkg:pypi/cryptography@51.0.1#thirdparty/openssl-shim",
            ),
        ],
    )
    spdx_file = tmp_path / "app-pep770-cryptography.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "app", "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "OK app: SPDX-2.3" in result.stdout


@pytest.mark.parametrize("bad_version", ["0.11.0", "12.0.0"])
def test_sbom_validate_file_rejects_top_level_out_of_range_pillow_alongside_valid(
    tmp_path: Path, bad_version: str
) -> None:
    """Reject out-of-range top-level Pillow versions even when a valid 13.0.0 entry is also present."""
    spdx_doc = _sample_spdx(
        target="app",
        extra_packages=[
            _spdx_package("SPDXRef-PillowBadTop", "Pillow", bad_version, f"pkg:pypi/pillow@{bad_version}"),
        ],
    )
    spdx_file = tmp_path / f"app-bad-pillow-{bad_version}.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "app", "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "pillow" in result.stderr.lower(), result.stderr
    assert bad_version in result.stderr, result.stderr


@pytest.mark.parametrize(
    "scenario",
    ["subpath_only", "namespaced_only"],
)
def test_sbom_validate_file_rejects_pillow_subcomponents_without_top_level_package(
    tmp_path: Path, scenario: str
) -> None:
    """Require a top-level pkg:pypi/pillow distribution; subcomponents alone must not satisfy the dependency."""
    if scenario == "subpath_only":
        subcomponents = [
            _spdx_package("SPDXRef-PillowRaqm", "raqm", "0.11.0", "pkg:pypi/pillow@13.0.0#thirdparty/raqm"),
            _spdx_package(
                "SPDXRef-PillowFribidi", "fribidi-shim", "1.x", "pkg:pypi/pillow@13.0.0#thirdparty/fribidi-shim"
            ),
            _spdx_package("SPDXRef-PillowAvif", "PIL._avif", "13.0.0", "pkg:pypi/pillow@13.0.0#c-ext/PIL._avif"),
        ]
    else:
        subcomponents = [
            _spdx_package("SPDXRef-PillowRaqmNamespaced", "raqm", "0.11.0", "pkg:pypi/pillow/thirdparty/raqm@0.11.0"),
        ]

    spdx_doc = _sample_spdx(target="app", drop_names={"Pillow"}, extra_packages=subcomponents)
    spdx_file = tmp_path / f"app-pillow-{scenario}.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "app", "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "missing required production dependencies" in result.stderr.lower(), result.stderr
    assert "pillow" in result.stderr.lower(), result.stderr


@pytest.mark.parametrize(
    ("pkg_name", "purl"),
    [
        ("pytest", "pkg:pypi/pytest@9.2.0#sub"),
        ("vendored-runner", "pkg:pypi/pytest@9.2.0#sub"),
        ("pytest", "pkg:pypi/pillow@13.0.0#thirdparty/pytest"),
    ],
)
def test_sbom_validate_file_rejects_dev_only_package_inside_subpath_purl(
    tmp_path: Path, pkg_name: str, purl: str
) -> None:
    """Keep dev-only leak detection active on packages carrying #subpath PURLs."""
    spdx_doc = _sample_spdx(
        target="app",
        extra_packages=[
            _spdx_package("SPDXRef-DevSubpath", pkg_name, "9.2.0", purl),
        ],
    )
    spdx_file = tmp_path / "app-dev-subpath.spdx.json"
    spdx_file.write_text(json.dumps(spdx_doc), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SBOM_SCRIPT), "validate-file", "--target", "app", "--file", str(spdx_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "dev dependencies" in result.stderr.lower(), result.stderr
    assert "pytest" in result.stderr.lower(), result.stderr


@pytest.mark.parametrize("updater_revision_mismatch", [False, True])
def test_release_workflow_sbom_gate_shell_executes_cleanly(tmp_path: Path, updater_revision_mismatch: bool) -> None:
    revision = "d" * 40
    with _loopback_registry() as registry:
        app_repo = f"{registry.host_port}/example/app"
        updater_repo = f"{registry.host_port}/example/updater"
        app_bundle = _build_oci_bundle(
            target="app",
            repository=app_repo,
            platforms=("linux/amd64", "linux/arm64"),
            version=DEFAULT_VERSION,
            revision=revision,
            created=DEFAULT_CREATED,
        )
        updater_bundle = _build_oci_bundle(
            target="updater",
            repository=updater_repo,
            platforms=("linux/amd64", "linux/arm64"),
            version=DEFAULT_VERSION,
            revision="e" * 40 if updater_revision_mismatch else revision,
            created=DEFAULT_CREATED,
        )
        registry.register(app_bundle)
        registry.register(updater_bundle)
        fixture_path = _write_fake_registry_docker(
            tmp_path,
            bundles=[app_bundle, updater_bundle],
            tags={
                f"{app_repo}:latest": app_bundle.index_digest,
                f"{updater_repo}:latest": updater_bundle.index_digest,
            },
        )

        steps = _load_yaml(RELEASE_WORKFLOW)["jobs"]["promote-prod"]["steps"]
        script = next(
            step["run"] for step in steps if step.get("name") == "Verify container SBOM attestations before promotion"
        )
        out_dir = tmp_path / "production-sboms"
        summary_file = tmp_path / "step-summary.md"
        github_output = tmp_path / "github-output.txt"
        patched_script = script.replace("/tmp/production-sboms", str(out_dir))
        result = subprocess.run(
            ["bash"],
            input=f"git() {{ printf '%s' '{revision}'; }}\n" + patched_script,
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=15,
            env={
                **os.environ,
                "PATH": f"{tmp_path}:{os.environ['PATH']}",
                "FAKE_SBOM_REGISTRY": str(fixture_path),
                "REGISTRY": f"{registry.host_port}/example",
                "APP": "app",
                "UPDATER": "updater",
                "GITHUB_STEP_SUMMARY": str(summary_file),
                "GITHUB_OUTPUT": str(github_output),
            },
        )
        if updater_revision_mismatch:
            assert result.returncode != 0
            assert "must not rely on --format" not in result.stderr
            assert registry.requests == []
            return

        assert result.returncode == 0, result.stderr
        manifest = json.loads((out_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
        assert manifest["version"] == DEFAULT_VERSION
        assert manifest["revision"] == revision
        assert len(manifest["images"]) == 2
        assert summary_file.is_file()
        outputs = dict(
            line.split("=", 1) for line in github_output.read_text(encoding="utf-8").splitlines() if "=" in line
        )
        assert outputs["app_digest"] == app_bundle.index_digest
        assert outputs["updater_digest"] == updater_bundle.index_digest
        assert outputs["revision"] == revision
        assert outputs["version"] == DEFAULT_VERSION
