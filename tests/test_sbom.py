"""Tests for container SBOM generation, OCI/registry verification, and CI contracts."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
DOCKER_WORKFLOW = ROOT / ".github" / "workflows" / "docker.yml"
RELEASE_WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
SBOM_SCRIPT = ROOT / "scripts" / "sbom.py"


def _load_yaml(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def _sample_spdx(
    *,
    target: str,
    extra_packages: list[dict] | None = None,
    drop_names: set[str] | None = None,
    null_version_for: str | None = None,
) -> dict:
    """Build a synthetic BuildKit/Syft-style SPDX 2.3 JSON document."""
    drop = {name.lower() for name in (drop_names or set())}
    if target == "app":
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
            ("openssl", "3.0.15-1~deb12u1", "pkg:deb/debian/openssl@3.0.15-1~deb12u1?arch=amd64"),
            ("libc6", "2.36-9+deb12u9", "pkg:deb/debian/libc6@2.36-9+deb12u9?arch=amd64"),
        ]
    else:
        base_packages = [
            ("cryptography", "51.0.1", "pkg:pypi/cryptography@51.0.1"),
            ("cffi", "1.17.1", "pkg:pypi/cffi@1.17.1"),
            ("postgresql17-client", "17.4-r0", "pkg:apk/alpine/postgresql17-client@17.4-r0?arch=x86_64"),
            ("musl", "1.2.5-r9", "pkg:apk/alpine/musl@1.2.5-r9?arch=x86_64"),
        ]

    packages: list[dict] = []
    for index, (name, version, purl) in enumerate(base_packages, start=1):
        if name.lower() in drop:
            continue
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

    return {
        "SPDXID": "SPDXRef-DOCUMENT",
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "name": f"camptower-{target}",
        "documentNamespace": f"https://github.com/Camptower/camptower/spdx/{target}",
        "creationInfo": {
            "created": "2026-12-21T18:00:00Z",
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


def _sha256_bytes(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def _build_oci_tar(
    path: Path,
    *,
    spdx_by_platform: dict[str, dict],
    include_attestation: bool = True,
    tamper_reference_digest: bool = False,
    tamper_blob: bool = False,
) -> tuple[str, dict[str, str]]:
    """Create a realistic BuildKit OCI image layout tar archive."""
    blobs: dict[str, bytes] = {}
    index_manifests: list[dict] = []
    platform_digests: dict[str, str] = {}

    for platform, spdx_doc in spdx_by_platform.items():
        os_name, arch = platform.split("/", 1)
        image_manifest_bytes = json.dumps(
            {
                "schemaVersion": 2,
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": {
                    "mediaType": "application/vnd.oci.image.config.v1+json",
                    "digest": _sha256_bytes(b"{}"),
                    "size": 2,
                },
                "layers": [],
            },
            sort_keys=True,
        ).encode("utf-8")
        image_digest = _sha256_bytes(image_manifest_bytes)
        blobs[image_digest] = image_manifest_bytes
        platform_digests[platform] = image_digest
        index_manifests.append(
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": image_digest,
                "size": len(image_manifest_bytes),
                "platform": {"os": os_name, "architecture": arch},
            }
        )

        if include_attestation:
            in_toto_bytes = json.dumps(
                {
                    "_type": "https://in-toto.io/Statement/v0.1",
                    "predicateType": "https://spdx.dev/Document",
                    "subject": [{"name": "usr/bin/python3", "digest": {"sha256": "0" * 64}}],
                    "predicate": spdx_doc,
                },
                sort_keys=True,
            ).encode("utf-8")
            in_toto_digest = _sha256_bytes(in_toto_bytes)
            blobs[in_toto_digest] = b"corrupted" if tamper_blob else in_toto_bytes

            att_manifest_bytes = json.dumps(
                {
                    "schemaVersion": 2,
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "config": {
                        "mediaType": "application/vnd.oci.image.config.v1+json",
                        "digest": _sha256_bytes(b"{}"),
                        "size": 2,
                    },
                    "layers": [
                        {
                            "mediaType": "application/vnd.in-toto+json",
                            "digest": in_toto_digest,
                            "size": len(in_toto_bytes),
                            "annotations": {"in-toto.io/predicate-type": "https://spdx.dev/Document"},
                        }
                    ],
                },
                sort_keys=True,
            ).encode("utf-8")
            att_digest = _sha256_bytes(att_manifest_bytes)
            blobs[att_digest] = att_manifest_bytes
            ref_digest = "sha256:" + ("f" * 64) if tamper_reference_digest else image_digest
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

    inner_index_bytes = json.dumps(
        {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": index_manifests,
        },
        sort_keys=True,
    ).encode("utf-8")
    inner_index_digest = _sha256_bytes(inner_index_bytes)
    blobs[inner_index_digest] = inner_index_bytes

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

    with tarfile.open(path, "w") as archive:
        for name, data in (
            ("oci-layout", b'{"imageLayoutVersion":"1.0.0"}'),
            ("index.json", outer_index_bytes),
        ):
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        for digest, data in blobs.items():
            hex_digest = digest.split(":", 1)[1]
            info = tarfile.TarInfo(name=f"blobs/sha256/{hex_digest}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))

    return inner_index_digest, platform_digests


def test_docker_publish_enables_buildkit_sbom_and_gates_latest_promotion() -> None:
    workflow = _load_yaml(DOCKER_WORKFLOW)
    publish = workflow["jobs"]["docker-publish"]
    steps = publish["steps"]

    assert publish["permissions"] == {"contents": "read", "packages": "write"}
    app_build = next(step for step in steps if step.get("name") == "Publish application image")
    updater_build = next(step for step in steps if step.get("name") == "Publish updater image")
    assert app_build["with"]["sbom"] == "true"
    assert updater_build["with"]["sbom"] == "true"

    immutable_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Publish immutable revision tags")
    verify_idx = next(
        i for i, step in enumerate(steps) if step.get("name") == "Extract and verify published container SBOMs"
    )
    upload_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Upload published container SBOMs")
    promote_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Promote latest image pair")
    assert immutable_idx < verify_idx < upload_idx < promote_idx

    verify_step = steps[verify_idx]
    assert "python scripts/sbom.py verify-registry" in verify_step["run"]
    assert "--platforms linux/amd64,linux/arm64" in verify_step["run"]
    assert "ghcr.io/camptower/camptower@$APP_DIGEST" in verify_step["run"]
    assert "ghcr.io/camptower/camptower-updater@$UPDATER_DIGEST" in verify_step["run"]

    upload_step = steps[upload_idx]
    assert upload_step["uses"].startswith("actions/upload-artifact@")
    assert upload_step["with"]["if-no-files-found"] == "error"
    assert int(upload_step["with"]["retention-days"]) >= 30


def test_docker_test_runs_oci_sbom_probe_without_write_permissions() -> None:
    workflow = _load_yaml(DOCKER_WORKFLOW)
    test_job = workflow["jobs"]["docker-test"]
    steps = test_job["steps"]

    assert test_job["permissions"] == {"contents": "read"}
    assert "secrets" not in str(test_job)

    probe = next(step for step in steps if step.get("name") == "Generate and verify container SBOMs")
    assert "--sbom=true" in probe["run"]
    assert "type=oci,dest=" in probe["run"]
    assert "python scripts/sbom.py verify-oci" in probe["run"]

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
    promote_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Promote production image pair")
    upload_idx = next(i for i, step in enumerate(steps) if step.get("name") == "Upload production container SBOMs")
    assert verify_idx < promote_idx < upload_idx
    assert "scripts/sbom.py verify-registry" in steps[verify_idx]["run"]
    assert "--platforms linux/amd64,linux/arm64" in steps[verify_idx]["run"]
    assert steps[upload_idx]["uses"].startswith("actions/upload-artifact@")


def test_sbom_verify_oci_extracts_valid_spdx_and_binds_digests(tmp_path: Path) -> None:
    app_tar = tmp_path / "app.oci.tar"
    updater_tar = tmp_path / "updater.oci.tar"
    app_index, app_platforms = _build_oci_tar(app_tar, spdx_by_platform={"linux/amd64": _sample_spdx(target="app")})
    updater_index, updater_platforms = _build_oci_tar(
        updater_tar, spdx_by_platform={"linux/amd64": _sample_spdx(target="updater")}
    )

    out_dir = tmp_path / "sboms"
    summary_file = tmp_path / "summary.md"
    result = subprocess.run(
        [
            sys.executable,
            str(SBOM_SCRIPT),
            "verify-oci",
            "--version",
            "812",
            "--revision",
            "a" * 40,
            "--created",
            "2026-12-21T18:00:00Z",
            "--oci",
            f"app=ghcr.io/camptower/camptower={app_tar}",
            "--oci",
            f"updater=ghcr.io/camptower/camptower-updater={updater_tar}",
            "--platforms",
            "linux/amd64",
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
    assert manifest["version"] == "812"
    assert manifest["revision"] == "a" * 40
    assert len(manifest["images"]) == 2

    app_entry = next(img for img in manifest["images"] if img["target"] == "app")
    assert app_entry["repository"] == "ghcr.io/camptower/camptower"
    assert app_entry["index_digest"] == app_index
    app_amd64 = app_entry["platforms"][0]
    assert app_amd64["platform"] == "linux/amd64"
    assert app_amd64["image_digest"] == app_platforms["linux/amd64"]
    spdx_file = out_dir / app_amd64["spdx_file"]
    assert spdx_file.is_file()
    assert app_amd64["spdx_sha256"] == hashlib.sha256(spdx_file.read_bytes()).hexdigest()
    assert app_amd64["pypi_package_count"] >= 12
    assert app_amd64["os_package_count"] >= 2

    updater_entry = next(img for img in manifest["images"] if img["target"] == "updater")
    assert updater_entry["index_digest"] == updater_index
    assert updater_entry["platforms"][0]["image_digest"] == updater_platforms["linux/amd64"]

    summary_text = summary_file.read_text(encoding="utf-8")
    assert "ghcr.io/camptower/camptower" in summary_text
    assert app_index in summary_text
    assert "812" in summary_text


@pytest.mark.parametrize(
    ("scenario", "expected_error"),
    [
        ("missing_attestation", "attestation"),
        ("mismatched_reference_digest", "attestation"),
        ("corrupted_blob", "digest mismatch"),
        ("missing_required_dep", "django"),
        ("null_version", "django"),
        ("dev_package_leak", "pytest"),
        ("npm_dev_leak", "@playwright/test"),
        ("missing_os_packages", "OS packages"),
    ],
)
def test_sbom_verify_oci_rejects_incomplete_tampered_or_dev_polluted_sboms(
    tmp_path: Path, scenario: str, expected_error: str
) -> None:
    kwargs: dict = {"target": "app"}
    tar_kwargs: dict = {}
    if scenario == "missing_attestation":
        tar_kwargs["include_attestation"] = False
    elif scenario == "mismatched_reference_digest":
        tar_kwargs["tamper_reference_digest"] = True
    elif scenario == "corrupted_blob":
        tar_kwargs["tamper_blob"] = True
    elif scenario == "missing_required_dep":
        kwargs["drop_names"] = {"Django"}
    elif scenario == "null_version":
        kwargs["null_version_for"] = "Django"
    elif scenario == "dev_package_leak":
        kwargs["extra_packages"] = [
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
        kwargs["extra_packages"] = [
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
        kwargs["drop_names"] = {"openssl", "libc6"}

    app_tar = tmp_path / "app.oci.tar"
    _build_oci_tar(app_tar, spdx_by_platform={"linux/amd64": _sample_spdx(**kwargs)}, **tar_kwargs)

    result = subprocess.run(
        [
            sys.executable,
            str(SBOM_SCRIPT),
            "verify-oci",
            "--version",
            "812",
            "--revision",
            "a" * 40,
            "--created",
            "2026-12-21T18:00:00Z",
            "--oci",
            f"app=ghcr.io/camptower/camptower={app_tar}",
            "--platforms",
            "linux/amd64",
            "--output-dir",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert expected_error.lower() in result.stderr.lower()


@pytest.mark.parametrize("failure", ["", "missing_arm64_sbom", "missing_attestation_in_index", "bad_digest"])
def test_sbom_verify_registry_uses_imagetools_and_enforces_multiarch_digests(tmp_path: Path, failure: str) -> None:
    app_index = "sha256:" + "1" * 64
    updater_index = "sha256:" + "2" * 64
    app_amd64 = "sha256:" + "3" * 64
    app_arm64 = "sha256:" + "4" * 64
    upd_amd64 = "sha256:" + "5" * 64
    upd_arm64 = "sha256:" + "6" * 64

    def _raw_index(amd64_digest: str, arm64_digest: str, *, drop_arm64_att: bool = False) -> dict:
        manifests = [
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": amd64_digest,
                "platform": {"os": "linux", "architecture": "amd64"},
            },
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": arm64_digest,
                "platform": {"os": "linux", "architecture": "arm64"},
            },
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": "sha256:" + "a" * 64,
                "platform": {"os": "unknown", "architecture": "unknown"},
                "annotations": {
                    "vnd.docker.reference.type": "attestation-manifest",
                    "vnd.docker.reference.digest": amd64_digest,
                },
            },
        ]
        if not drop_arm64_att:
            manifests.append(
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": "sha256:" + "b" * 64,
                    "platform": {"os": "unknown", "architecture": "unknown"},
                    "annotations": {
                        "vnd.docker.reference.type": "attestation-manifest",
                        "vnd.docker.reference.digest": arm64_digest,
                    },
                }
            )
        return {"schemaVersion": 2, "manifests": manifests}

    fixture_path = tmp_path / "registry.json"
    app_sboms = {
        "linux/amd64": {"SPDX": _sample_spdx(target="app")},
        "linux/arm64": {"SPDX": _sample_spdx(target="app")},
    }
    if failure == "missing_arm64_sbom":
        del app_sboms["linux/arm64"]

    fixture = {
        f"ghcr.io/camptower/camptower@{app_index}": {
            "raw": _raw_index(app_amd64, app_arm64, drop_arm64_att=(failure == "missing_attestation_in_index")),
            "sbom": app_sboms,
        },
        f"ghcr.io/camptower/camptower-updater@{updater_index}": {
            "raw": _raw_index(upd_amd64, upd_arm64),
            "sbom": {
                "linux/amd64": {"SPDX": _sample_spdx(target="updater")},
                "linux/arm64": {"SPDX": _sample_spdx(target="updater")},
            },
        },
    }
    fixture_path.write_text(json.dumps(fixture), encoding="utf-8")

    fake_docker = tmp_path / "docker"
    fake_docker.write_text(
        f"#!{sys.executable}\n"
        + """
import json, os, sys
from pathlib import Path
data = json.loads(Path(os.environ["FAKE_SBOM_REGISTRY"]).read_text(encoding="utf-8"))
args = sys.argv[1:]
if args[:3] != ["buildx", "imagetools", "inspect"]:
    sys.exit(2)
ref = args[3]
if ref not in data:
    print("404 Not Found", file=sys.stderr)
    sys.exit(1)
if "--raw" in args:
    print(json.dumps(data[ref]["raw"]))
elif "--format" in args:
    print(json.dumps(data[ref]["sbom"]))
else:
    sys.exit(2)
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    app_ref = (
        "ghcr.io/camptower/camptower:latest" if failure == "bad_digest" else f"ghcr.io/camptower/camptower@{app_index}"
    )
    out_dir = tmp_path / "published"
    result = subprocess.run(
        [
            sys.executable,
            str(SBOM_SCRIPT),
            "verify-registry",
            "--version",
            "812",
            "--revision",
            "c" * 40,
            "--created",
            "2026-12-21T18:00:00Z",
            "--image",
            f"app={app_ref}",
            "--image",
            f"updater=ghcr.io/camptower/camptower-updater@{updater_index}",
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
    if failure == "":
        assert result.returncode == 0, result.stderr
        manifest = json.loads((out_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
        assert manifest["source"] == "oci-registry"
        assert len(manifest["images"]) == 2
        for img in manifest["images"]:
            assert [p["platform"] for p in img["platforms"]] == ["linux/amd64", "linux/arm64"]
            for p in img["platforms"]:
                assert (out_dir / p["spdx_file"]).is_file()
    else:
        assert result.returncode != 0
        expected_fragments = {
            "missing_arm64_sbom": "linux/arm64",
            "missing_attestation_in_index": "attestation manifest",
            "bad_digest": "digest-pinned",
        }
        assert expected_fragments[failure] in result.stderr.lower()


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


def test_release_workflow_sbom_gate_shell_executes_cleanly(tmp_path: Path) -> None:
    revision = "d" * 40
    app_index = "sha256:" + "1" * 64
    updater_index = "sha256:" + "2" * 64
    app_amd64 = "sha256:" + "3" * 64
    app_arm64 = "sha256:" + "4" * 64
    upd_amd64 = "sha256:" + "5" * 64
    upd_arm64 = "sha256:" + "6" * 64

    def _raw(amd64_digest: str, arm64_digest: str) -> dict:
        return {
            "schemaVersion": 2,
            "manifests": [
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": amd64_digest,
                    "platform": {"os": "linux", "architecture": "amd64"},
                },
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": arm64_digest,
                    "platform": {"os": "linux", "architecture": "arm64"},
                },
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": "sha256:" + "a" * 64,
                    "platform": {"os": "unknown", "architecture": "unknown"},
                    "annotations": {
                        "vnd.docker.reference.type": "attestation-manifest",
                        "vnd.docker.reference.digest": amd64_digest,
                    },
                },
                {
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "digest": "sha256:" + "b" * 64,
                    "platform": {"os": "unknown", "architecture": "unknown"},
                    "annotations": {
                        "vnd.docker.reference.type": "attestation-manifest",
                        "vnd.docker.reference.digest": arm64_digest,
                    },
                },
            ],
        }

    fixture = {
        "tags": {
            "ghcr.io/example/app:latest": app_index,
            "ghcr.io/example/updater:latest": updater_index,
        },
        "labels": {
            "org.opencontainers.image.version": "812",
            "org.opencontainers.image.revision": revision,
            "org.opencontainers.image.created": "2026-12-21T18:00:00Z",
        },
        "raw": {
            f"ghcr.io/example/app@{app_index}": _raw(app_amd64, app_arm64),
            f"ghcr.io/example/updater@{updater_index}": _raw(upd_amd64, upd_arm64),
        },
        "sbom": {
            f"ghcr.io/example/app@{app_index}": {
                "linux/amd64": {"SPDX": _sample_spdx(target="app")},
                "linux/arm64": {"SPDX": _sample_spdx(target="app")},
            },
            f"ghcr.io/example/updater@{updater_index}": {
                "linux/amd64": {"SPDX": _sample_spdx(target="updater")},
                "linux/arm64": {"SPDX": _sample_spdx(target="updater")},
            },
        },
    }
    fixture_path = tmp_path / "release-sbom-fixture.json"
    fixture_path.write_text(json.dumps(fixture), encoding="utf-8")

    fake_docker = tmp_path / "docker"
    fake_docker.write_text(
        f"#!{sys.executable}\n"
        + """
import json, os, sys
from pathlib import Path
data = json.loads(Path(os.environ["RELEASE_SBOM_FIXTURE"]).read_text(encoding="utf-8"))
args = sys.argv[1:]
if args[:3] == ["buildx", "imagetools", "inspect"]:
    ref = args[3]
    if "--raw" in args:
        print(json.dumps(data["raw"][ref]))
    elif "--format" in args:
        fmt = args[args.index("--format") + 1]
        if "Manifest.Digest" in fmt:
            print(data["tags"][ref])
        elif ".SBOM" in fmt:
            print(json.dumps(data["sbom"][ref]))
        else:
            sys.exit(2)
    else:
        sys.exit(2)
elif args[:1] == ["pull"]:
    sys.exit(0)
elif args[:2] == ["image", "inspect"]:
    fmt = args[args.index("--format") + 1]
    for key, value in data["labels"].items():
        if key in fmt:
            print(value)
            sys.exit(0)
    sys.exit(2)
else:
    sys.exit(2)
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    steps = _load_yaml(RELEASE_WORKFLOW)["jobs"]["promote-prod"]["steps"]
    script = next(
        step["run"] for step in steps if step.get("name") == "Verify container SBOM attestations before promotion"
    )
    out_dir = tmp_path / "production-sboms"
    summary_file = tmp_path / "step-summary.md"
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
            "RELEASE_SBOM_FIXTURE": str(fixture_path),
            "REGISTRY": "ghcr.io/example",
            "APP": "app",
            "UPDATER": "updater",
            "GITHUB_STEP_SUMMARY": str(summary_file),
        },
    )
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "812"
    assert manifest["revision"] == revision
    assert len(manifest["images"]) == 2
    assert summary_file.is_file()
