from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def test_modern_web_application_alert_is_documented_as_ignored() -> None:
    rules = [
        line.split("\t")
        for line in (REPOSITORY_ROOT / ".zap" / "rules.tsv").read_text().splitlines()
        if line.startswith("10109\t")
    ]

    assert rules == [
        [
            "10109",
            "IGNORE",
            "(The JavaScript-enhanced help page is expected to be detected as a modern "
            + "web application; this informational alert does not identify a security issue)",
        ]
    ]


def test_zap_scans_only_prepared_target_and_keeps_findings_out_of_public_issues() -> None:
    workflow = (REPOSITORY_ROOT / ".github" / "workflows" / "dast.yml").read_text(encoding="utf-8")

    assert workflow.count("scripts/dast-lifecycle.sh prepare") == 2
    assert workflow.count("allow_issue_writing: false") == 2
    assert "issues: write" not in workflow
