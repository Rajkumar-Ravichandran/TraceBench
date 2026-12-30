from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.skill_audit_freshness import (
    check_skill_audit_freshness,
    skill_directory_digest,
)


def _make_skill(root: Path, path: str = "sample-skill") -> Path:
    skill = root / path
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: sample\n---\n", encoding="utf-8")
    (skill / "check.py").write_text("print('ok')\n", encoding="utf-8")
    return skill


def _manifest_for(skill: Path, root: Path, *, verdict: str = "pass") -> dict:
    digest = skill_directory_digest(skill)
    return {
        "schema_version": 1,
        "skills": [
            {
                "id": "sample-skill",
                "path": skill.relative_to(root).as_posix(),
                "content_sha256": digest["sha256"],
                "audit": {
                    "tool": "local-example-scanner",
                    "version": "1.2.0",
                    "verdict": verdict,
                    "audited_at": "2026-12-29T10:00:00Z",
                },
            }
        ],
    }


def _write_manifest(path: Path, manifest: dict) -> None:
    path.write_text(json.dumps(manifest), encoding="utf-8")


def _trust_policy(*, max_age_days: int = 30) -> dict:
    return {
        "schema_version": 1,
        "max_age_days": max_age_days,
        "allowed_auditors": [{"tool": "local-example-scanner", "versions": ["1.2.0"]}],
    }


def test_skill_directory_digest_is_stable_and_covers_names_and_bytes(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first = _make_skill(first_root)
    second = second_root / "sample-skill"
    second.mkdir(parents=True)
    (second / "check.py").write_text("print('ok')\n", encoding="utf-8")
    (second / "SKILL.md").write_text("---\nname: sample\n---\n", encoding="utf-8")

    first_digest = skill_directory_digest(first)
    second_digest = skill_directory_digest(second)

    assert first_digest == second_digest
    (second / "extra.txt").write_text("new file\n", encoding="utf-8")
    assert skill_directory_digest(second)["sha256"] != first_digest["sha256"]


def test_check_passes_when_the_recorded_audit_matches_current_content(
    tmp_path: Path,
) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))

    report = check_skill_audit_freshness(manifest_path, root)

    assert report["status"] == "pass"
    assert report["summary"] == {
        "skill_count": 1,
        "fresh_count": 1,
        "stale_count": 0,
        "not_evaluable_count": 0,
        "nonpassing_audit_count": 0,
    }
    assert report["skills"][0]["freshness"] == "fresh"
    assert any("No signature was checked" in item for item in report["limitations"])


def test_changed_or_added_skill_content_holds_the_gate(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))
    (skill / "SKILL.md").write_text("updated instructions\n", encoding="utf-8")

    report = check_skill_audit_freshness(manifest_path, root)

    assert report["status"] == "hold"
    assert report["summary"]["stale_count"] == 1
    assert report["skills"][0]["freshness"] == "stale"
    assert (
        report["skills"][0]["current_sha256"] != report["skills"][0]["recorded_sha256"]
    )


def test_renaming_a_file_changes_the_digest(tmp_path: Path) -> None:
    first = _make_skill(tmp_path / "first")
    second = _make_skill(tmp_path / "second")
    (first / "data.txt").write_text("same bytes\n", encoding="utf-8")
    (second / "renamed.txt").write_text("same bytes\n", encoding="utf-8")

    assert (
        skill_directory_digest(first)["sha256"]
        != skill_directory_digest(second)["sha256"]
    )


@pytest.mark.parametrize("missing_path", ["missing-skill", "group/missing-skill"])
def test_missing_skill_is_not_evaluable(tmp_path: Path, missing_path: str) -> None:
    root = tmp_path / "skills"
    root.mkdir()
    manifest_path = tmp_path / "audits.json"
    manifest = _manifest_for(_make_skill(root), root)
    manifest["skills"][0]["path"] = missing_path
    _write_manifest(manifest_path, manifest)

    report = check_skill_audit_freshness(manifest_path, root)

    assert report["status"] == "hold"
    assert report["summary"]["not_evaluable_count"] == 1


@pytest.mark.skipif(os.name != "posix", reason="symlink behavior is POSIX-specific")
def test_symlinked_skill_path_is_not_evaluable(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    root.mkdir()
    outside = _make_skill(tmp_path / "outside")
    (root / "linked-skill").symlink_to(outside, target_is_directory=True)
    manifest_path = tmp_path / "audits.json"
    manifest = _manifest_for(outside, tmp_path / "outside")
    manifest["skills"][0]["path"] = "linked-skill"
    _write_manifest(manifest_path, manifest)

    report = check_skill_audit_freshness(manifest_path, root)

    assert report["status"] == "hold"
    assert report["skills"][0]["freshness"] == "not_evaluable"
    assert "symlink" in report["skills"][0]["reason"]


@pytest.mark.skipif(os.name != "posix", reason="symlink behavior is POSIX-specific")
def test_symlink_inside_skill_is_not_evaluable(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    outside = tmp_path / "private.txt"
    outside.write_text("not part of the skill", encoding="utf-8")
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))
    (skill / "linked.txt").symlink_to(outside)

    report = check_skill_audit_freshness(manifest_path, root)

    assert report["status"] == "hold"
    assert report["skills"][0]["freshness"] == "not_evaluable"
    assert "symlink" in report["skills"][0]["reason"]


def test_content_freshness_does_not_override_a_failed_audit(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root, verdict="fail"))

    report = check_skill_audit_freshness(manifest_path, root)

    assert report["skills"][0]["freshness"] == "fresh"
    assert report["status"] == "hold"
    assert report["summary"]["nonpassing_audit_count"] == 1


def test_trust_policy_accepts_an_approved_recent_audit(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    policy_path = tmp_path / "policy.json"
    manifest = _manifest_for(skill, root)
    manifest["skills"][0]["audit"]["audited_at"] = (
        datetime.now(UTC) - timedelta(days=2)
    ).isoformat()
    _write_manifest(manifest_path, manifest)
    policy_path.write_text(json.dumps(_trust_policy()), encoding="utf-8")

    report = check_skill_audit_freshness(manifest_path, root, policy_path=policy_path)

    assert report["status"] == "pass"
    assert report["summary"]["policy_rejected_count"] == 0
    assert report["skills"][0]["policy_check"]["status"] == "accepted"
    assert report["trust_policy"]["sha256"]
    assert any(
        "trust policy and audit metadata are unsigned" in item
        for item in report["limitations"]
    )


@pytest.mark.parametrize(
    ("tool", "version", "age_days", "expected_status"),
    [
        ("other-scanner", "1.2.0", 1, "unapproved_tool_version"),
        (
            "local-example-scanner",
            "2.0.0",
            1,
            "unapproved_tool_version",
        ),
        ("local-example-scanner", "1.2.0", 31, "expired"),
        ("local-example-scanner", "1.2.0", -1, "future_timestamp"),
    ],
)
def test_trust_policy_holds_unapproved_or_old_audits(
    tmp_path: Path, tool: str, version: str, age_days: int, expected_status: str
) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest = _manifest_for(skill, root)
    manifest["skills"][0]["audit"].update(
        tool=tool,
        version=version,
        audited_at=(datetime.now(UTC) - timedelta(days=age_days)).isoformat(),
    )
    manifest_path = tmp_path / "audits.json"
    policy_path = tmp_path / "policy.json"
    _write_manifest(manifest_path, manifest)
    policy_path.write_text(json.dumps(_trust_policy()), encoding="utf-8")

    report = check_skill_audit_freshness(manifest_path, root, policy_path=policy_path)

    assert report["status"] == "hold"
    assert report["summary"]["policy_rejected_count"] == 1
    assert report["skills"][0]["policy_check"]["status"] == expected_status


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.update(schema_version=True), "schema_version"),
        (lambda data: data.update(max_age_days=0), "max_age_days"),
        (lambda data: data.update(allowed_auditors=[]), "allowed_auditors"),
        (
            lambda data: data["allowed_auditors"][0].update(versions=[]),
            "versions must be a non-empty array",
        ),
    ],
)
def test_malformed_trust_policy_is_rejected(
    tmp_path: Path, mutate, message: str
) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    policy_path = tmp_path / "policy.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))
    policy = _trust_policy()
    mutate(policy)
    policy_path.write_text(json.dumps(policy), encoding="utf-8")

    with pytest.raises(InputError, match=message):
        check_skill_audit_freshness(manifest_path, root, policy_path=policy_path)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.update(schema_version=True), "schema_version"),
        (lambda data: data.update(skills=[]), "skills must contain"),
        (
            lambda data: data["skills"][0].update(path="../outside"),
            "safe relative POSIX path",
        ),
        (lambda data: data["skills"][0].update(content_sha256="bad"), "content_sha256"),
        (lambda data: data["skills"][0]["audit"].update(verdict=[]), "audit verdict"),
        (
            lambda data: data["skills"][0]["audit"].update(audited_at="2026-12-29"),
            "time zone",
        ),
    ],
)
def test_malformed_manifest_is_rejected(tmp_path: Path, mutate, message: str) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    manifest = _manifest_for(skill, root)
    mutate(manifest)
    _write_manifest(manifest_path, manifest)

    with pytest.raises(InputError, match=message):
        check_skill_audit_freshness(manifest_path, root)


def test_nul_in_skill_path_is_a_controlled_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    manifest = _manifest_for(skill, root)
    manifest["skills"][0]["path"] = "bad\0path"
    _write_manifest(manifest_path, manifest)

    with pytest.raises(InputError, match="safe relative POSIX path"):
        check_skill_audit_freshness(manifest_path, root)

    status = main(["skill-audit-check", str(manifest_path), "--skills-root", str(root)])
    assert status == 2
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize("duplicate_field", ["id", "path"])
def test_duplicate_skill_ids_or_paths_are_rejected(
    tmp_path: Path, duplicate_field: str
) -> None:
    root = tmp_path / "skills"
    first = _make_skill(root, "first")
    second = _make_skill(root, "second")
    manifest = _manifest_for(first, root)
    second_record = _manifest_for(second, root)["skills"][0]
    if duplicate_field == "id":
        second_record["id"] = manifest["skills"][0]["id"]
        message = "duplicate skill IDs"
    else:
        second_record["id"] = "second-skill"
        second_record["path"] = manifest["skills"][0]["path"]
        message = "duplicate skill paths"
    manifest["skills"].append(second_record)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, manifest)

    with pytest.raises(InputError, match=message):
        check_skill_audit_freshness(manifest_path, root)


def test_duplicate_json_keys_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))
    raw = manifest_path.read_text(encoding="utf-8")
    duplicate_key = raw.replace(
        '"schema_version": 1', '"schema_version": 1, "schema_version": 1'
    )
    manifest_path.write_text(duplicate_key, encoding="utf-8")

    with pytest.raises(InputError, match="duplicate JSON key"):
        check_skill_audit_freshness(manifest_path, root)


@pytest.mark.skipif(os.name != "posix", reason="symlink behavior is POSIX-specific")
def test_symlink_manifest_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    manifest_path.symlink_to("missing.json")

    with pytest.raises(InputError, match="regular file"):
        check_skill_audit_freshness(manifest_path, root)


def test_cli_hash_and_check_commands_report_pass_and_stale_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))

    assert main(["skill-audit-hash", str(skill)]) == 0
    digest_output = json.loads(capsys.readouterr().out)
    assert digest_output["sha256"] == skill_directory_digest(skill)["sha256"]

    assert (
        main(["skill-audit-check", str(manifest_path), "--skills-root", str(root)]) == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "pass"

    (skill / "check.py").write_text("print('changed')\n", encoding="utf-8")
    assert (
        main(["skill-audit-check", str(manifest_path), "--skills-root", str(root)]) == 1
    )
    assert json.loads(capsys.readouterr().out)["status"] == "hold"


def test_cli_check_accepts_an_optional_trust_policy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest = _manifest_for(skill, root)
    manifest["skills"][0]["audit"]["audited_at"] = datetime.now(UTC).isoformat()
    manifest_path = tmp_path / "audits.json"
    policy_path = tmp_path / "policy.json"
    _write_manifest(manifest_path, manifest)
    policy_path.write_text(json.dumps(_trust_policy()), encoding="utf-8")

    status = main(
        [
            "skill-audit-check",
            str(manifest_path),
            "--skills-root",
            str(root),
            "--policy",
            str(policy_path),
        ]
    )

    assert status == 0
    assert json.loads(capsys.readouterr().out)["trust_policy"]["rejected_count"] == 0


def test_cli_refuses_report_output_inside_skills_root(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    skill = _make_skill(root)
    manifest_path = tmp_path / "audits.json"
    _write_manifest(manifest_path, _manifest_for(skill, root))

    status = main(
        [
            "skill-audit-check",
            str(manifest_path),
            "--skills-root",
            str(root),
            "--json-out",
            str(root / "new" / "nested" / "report.json"),
        ]
    )

    assert status == 2
    assert not (root / "new").exists()
