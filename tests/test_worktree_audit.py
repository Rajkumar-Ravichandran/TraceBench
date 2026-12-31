from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.worktree_audit import audit_worktrees


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def _fixture(tmp_path: Path) -> tuple[Path, Path, str, str]:
    repo = tmp_path / "repository with spaces"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "TraceBench test")
    _git(repo, "config", "user.email", "tracebench@example.invalid")
    (repo / "file.txt").write_text("base first\nbase second\nbase third\nbase fourth\n", encoding="utf-8")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-m", "base")
    base = _git(repo, "rev-parse", "HEAD")
    worker_path = tmp_path / "worker space"
    _git(repo, "worktree", "add", "-b", "worker-a", str(worker_path))
    (worker_path / "file.txt").write_text("worker first\nbase second\nbase third\nbase fourth\n", encoding="utf-8")
    _git(worker_path, "commit", "-am", "worker update")
    head = _git(worker_path, "rev-parse", "HEAD")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "schema_version": 1,
        "repository": str(repo),
        "workers": [{
            "id": "worker-a", "path": str(worker_path), "branch": "worker-a",
            "base_commit": base, "head_commit": head,
        }],
    }), encoding="utf-8")
    return repo, manifest, base, head


def test_matches_registered_worktree_and_checks_base_ancestry(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    result = audit_worktrees(manifest)
    assert result["status"] == "pass"
    assert result["workers"][0]["checks"] == {
        "registered": True, "branch_matches": True, "head_matches": True,
        "base_is_ancestor": True,
    }
    assert result["integration_risks"] == []
    assert "does not prove process or OS isolation" in result["evidence_limit"]


def test_planned_scope_accepts_committed_and_untracked_paths_inside_scope(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    (worker_path / "docs").mkdir()
    (worker_path / "docs" / "notes.md").write_text("draft\n", encoding="utf-8")
    (worker_path / "staged.txt").write_text("staged\n", encoding="utf-8")
    _git(worker_path, "add", "staged.txt")
    (worker_path / "unstaged.txt").write_text("unstaged\n", encoding="utf-8")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["planned_paths"] = [
        "docs", "file.txt", "staged.txt", "unstaged.txt"
    ]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_worktrees(manifest)

    worker = result["workers"][0]
    assert worker["planned_scope"]["status"] == "pass"
    assert worker["planned_scope"]["changed_paths"] == [
        "docs/notes.md", "file.txt", "staged.txt", "unstaged.txt"
    ]
    assert worker["planned_scope"]["out_of_scope_count"] == 0
    assert worker["status"] == "pass"


def test_out_of_scope_committed_change_fails_worker_and_report(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    (worker_path / "outside.txt").write_text("outside planned scope\n", encoding="utf-8")
    _git(worker_path, "add", "outside.txt")
    _git(worker_path, "commit", "-m", "add an out-of-scope file")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["head_commit"] = _git(worker_path, "rev-parse", "HEAD")
    payload["workers"][0]["planned_paths"] = ["file.txt"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_worktrees(manifest)

    worker = result["workers"][0]
    assert result["status"] == "fail"
    assert worker["planned_scope"]["status"] == "fail"
    assert worker["planned_scope"]["out_of_scope_paths"] == ["outside.txt"]
    assert worker["status"] == "fail"


def test_scope_matching_does_not_accept_a_sibling_prefix(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    (worker_path / "src" / "metrics-extra").mkdir(parents=True)
    (worker_path / "src" / "metrics-extra" / "report.py").write_text("pass\n", encoding="utf-8")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["planned_paths"] = ["file.txt", "src/metrics"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    worker = audit_worktrees(manifest)["workers"][0]

    assert worker["planned_scope"]["out_of_scope_paths"] == ["src/metrics-extra/report.py"]


@pytest.mark.parametrize("planned_paths", [["src/../outside.py"], ["src/file.py", "src/file.py"]])
def test_scope_manifest_rejects_unsafe_or_duplicate_paths(
    tmp_path: Path, planned_paths: list[str]
) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["planned_paths"] = planned_paths
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(InputError):
        audit_worktrees(manifest)


def test_planned_scope_requires_a_recorded_base_commit(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0].pop("base_commit")
    payload["workers"][0]["planned_paths"] = ["file.txt"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(InputError, match="base_commit is required"):
        audit_worktrees(manifest)


def test_scope_report_caps_examples_and_keeps_total_count(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    for index in range(101):
        (worker_path / f"outside-{index:03}.txt").write_text("draft\n", encoding="utf-8")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["planned_paths"] = ["file.txt"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    scope = audit_worktrees(manifest)["workers"][0]["planned_scope"]

    assert scope["out_of_scope_count"] == 101
    assert len(scope["out_of_scope_paths"]) == 100
    assert scope["truncated"] is True


def test_cli_returns_failure_for_out_of_scope_work(tmp_path: Path, capsys) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    (worker_path / "outside.txt").write_text("draft\n", encoding="utf-8")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["planned_paths"] = ["file.txt"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    assert main(["worktree-audit", str(manifest)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["workers"][0]["planned_scope"]["out_of_scope_paths"] == ["outside.txt"]


def test_reports_staged_unstaged_and_untracked_changes(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    (worker_path / "file.txt").write_text("staged content\n", encoding="utf-8")
    _git(worker_path, "add", "file.txt")
    (worker_path / "file.txt").write_text("unstaged content\n", encoding="utf-8")
    nested = worker_path / "new folder"
    nested.mkdir()
    (nested / "notes.txt").write_text("draft\n", encoding="utf-8")

    worker = audit_worktrees(manifest)["workers"][0]

    assert worker["working_tree"] == {
        "staged": ["file.txt"],
        "unstaged": ["file.txt"],
        "untracked": ["new folder/notes.txt"],
        "unmerged": [],
        "change_details": [],
        "clean": False,
    }


def test_reports_uncommitted_overlap_between_registered_worktrees(tmp_path: Path) -> None:
    repo, manifest, base, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker-b"
    _git(repo, "worktree", "add", "-b", "worker-b", str(worker_path), base)
    worker_head = _git(worker_path, "rev-parse", "HEAD")
    (tmp_path / "worker space" / "shared draft.txt").write_text("draft a\n", encoding="utf-8")
    (worker_path / "shared draft.txt").write_text("draft b\n", encoding="utf-8")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"].append({
        "id": "worker-b", "path": str(worker_path), "branch": "worker-b",
        "base_commit": base, "head_commit": worker_head,
    })
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_worktrees(manifest)

    assert result["uncommitted_risks"] == [{
        "status": "review",
        "workers": ["worker-a", "worker-b"],
        "overlapping_paths": ["shared draft.txt"],
        "changes": {
            "worker-a": {"staged": [], "unstaged": [], "untracked": ["shared draft.txt"], "unmerged": [], "change_details": []},
            "worker-b": {"staged": [], "unstaged": [], "untracked": ["shared draft.txt"], "unmerged": [], "change_details": []},
        },
        "reason": "Both worktrees have uncommitted changes to these paths; review before integration.",
    }]


def test_worktree_status_ignores_ignored_files(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    ignore_file = tmp_path / "global-ignore"
    ignore_file.write_text("ignored.tmp\n", encoding="utf-8")
    _git(worker_path, "config", "core.excludesfile", str(ignore_file))
    (worker_path / "ignored.tmp").write_text("local cache\n", encoding="utf-8")

    worker = audit_worktrees(manifest)["workers"][0]

    assert worker["working_tree"]["clean"] is True
    assert worker["working_tree"]["untracked"] == []


def test_reports_both_paths_for_a_staged_rename(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    _git(worker_path, "mv", "file.txt", "renamed file.txt")

    worker = audit_worktrees(manifest)["workers"][0]

    assert worker["working_tree"]["staged"] == ["file.txt", "renamed file.txt"]
    assert worker["working_tree"]["change_details"] == [
        {
            "kind": "rename",
            "path": "renamed file.txt",
            "previous_path": "file.txt",
        }
    ]


def test_reports_staged_and_unstaged_file_mode_changes(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    _git(worker_path, "config", "core.filemode", "true")
    source = worker_path / "file.txt"
    source.chmod(0o755)
    _git(worker_path, "add", "file.txt")
    source.chmod(0o644)

    worker = audit_worktrees(manifest)["workers"][0]

    assert worker["working_tree"]["change_details"] == [
        {
            "kind": "mode_change",
            "path": "file.txt",
            "staged_mode_change": {"from": "100644", "to": "100755"},
            "unstaged_mode_change": {"from": "100755", "to": "100644"},
        }
    ]


def test_reports_regular_file_replaced_by_symlink(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker space"
    source = worker_path / "file.txt"
    source.unlink()
    try:
        source.symlink_to("target.txt")
    except OSError as error:
        pytest.skip(f"symlinks are not available: {error}")
    _git(worker_path, "add", "file.txt")

    worker = audit_worktrees(manifest)["workers"][0]

    assert worker["working_tree"]["change_details"] == [
        {
            "kind": "file_type_change",
            "path": "file.txt",
            "staged_mode_change": {"from": "100644", "to": "120000"},
        }
    ]


def test_reports_unresolved_merge_conflict_and_fails_worker(tmp_path: Path) -> None:
    repo, manifest, _, _ = _fixture(tmp_path)
    competing_path = repo / "file.txt"
    competing_path.write_text("competing first\nbase second\nbase third\nbase fourth\n", encoding="utf-8")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-m", "competing change")
    _git(repo, "branch", "competing", "HEAD")
    merge = subprocess.run(
        ["git", "-C", str(tmp_path / "worker space"), "merge", "competing"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert merge.returncode != 0

    result = audit_worktrees(manifest)
    worker = result["workers"][0]

    assert result["status"] == "fail"
    assert worker["status"] == "fail"
    assert worker["working_tree"]["unmerged"] == ["file.txt"]
    assert worker["working_tree"]["change_details"] == [
        {
            "kind": "unmerged_conflict",
            "path": "file.txt",
            "status": "UU",
            "stage_modes": {
                "stage_1": "100644",
                "stage_2": "100644",
                "stage_3": "100644",
                "worktree": "100644",
            },
        }
    ]


def test_reports_overlapping_worker_paths_from_the_same_base(tmp_path: Path) -> None:
    repo, manifest, base, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker-b"
    _git(repo, "worktree", "add", "-b", "worker-b", str(worker_path), base)
    (worker_path / "file.txt").write_text("second worker\n", encoding="utf-8")
    _git(worker_path, "commit", "-am", "worker b update")
    worker_head = _git(worker_path, "rev-parse", "HEAD")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"].append({
        "id": "worker-b", "path": str(worker_path), "branch": "worker-b",
        "base_commit": base, "head_commit": worker_head,
    })
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_worktrees(manifest)

    assert result["status"] == "pass"
    assert result["integration_risks"] == [{
        "status": "review",
        "workers": ["worker-a", "worker-b"],
        "base_commit": base,
        "overlapping_paths": ["file.txt"],
        "merge_status": "conflict",
        "reason": "Both workers changed these paths from the same base; review integration before merge.",
    }]
    assert "does not prove semantic" in result["integration_risk_limit"]


def test_distinguishes_clean_merge_for_overlapping_worker_paths(tmp_path: Path) -> None:
    repo, manifest, base, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker-b"
    _git(repo, "worktree", "add", "-b", "worker-b", str(worker_path), base)
    (worker_path / "file.txt").write_text("base first\nbase second\nbase third\nworker fourth\n", encoding="utf-8")
    _git(worker_path, "commit", "-am", "worker b adds a line")
    worker_head = _git(worker_path, "rev-parse", "HEAD")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"].append({
        "id": "worker-b", "path": str(worker_path), "branch": "worker-b",
        "base_commit": base, "head_commit": worker_head,
    })
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_worktrees(manifest)

    assert result["integration_risks"][0]["overlapping_paths"] == ["file.txt"]
    assert result["integration_risks"][0]["merge_status"] == "clean"


def test_does_not_report_disjoint_worker_paths_as_an_integration_risk(tmp_path: Path) -> None:
    repo, manifest, base, _ = _fixture(tmp_path)
    worker_path = tmp_path / "worker-b"
    _git(repo, "worktree", "add", "-b", "worker-b", str(worker_path), base)
    (worker_path / "new-file.txt").write_text("second worker\n", encoding="utf-8")
    _git(worker_path, "add", "new-file.txt")
    _git(worker_path, "commit", "-m", "worker b adds a file")
    worker_head = _git(worker_path, "rev-parse", "HEAD")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"].append({
        "id": "worker-b", "path": str(worker_path), "branch": "worker-b",
        "base_commit": base, "head_commit": worker_head,
    })
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_worktrees(manifest)

    assert result["status"] == "pass"
    assert result["integration_risks"] == []


def test_cli_writes_report_and_returns_failure_for_wrong_head(tmp_path: Path, capsys) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["head_commit"] = "0" * 40
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    report_path = tmp_path / "out.json"
    assert main(["worktree-audit", str(manifest), "--json-out", str(report_path)]) == 1
    assert json.loads(report_path.read_text(encoding="utf-8"))["status"] == "fail"
    assert json.loads(capsys.readouterr().out)["workers"][0]["checks"]["head_matches"] is False


@pytest.mark.parametrize("change", ["duplicate_id", "duplicate_path", "duplicate_branch", "short_oid"])
def test_rejects_invalid_or_ambiguous_manifest(tmp_path: Path, change: str) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    if change == "short_oid":
        payload["workers"][0]["head_commit"] = "abc1234"
    else:
        duplicate = dict(payload["workers"][0])
        duplicate["id"] = "worker-b" if change != "duplicate_id" else "worker-a"
        if change == "duplicate_branch":
            duplicate["branch"] = payload["workers"][0]["branch"]
        if change == "duplicate_path":
            duplicate["path"] = payload["workers"][0]["path"]
            duplicate["branch"] = "worker-b"
        payload["workers"].append(duplicate)
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(InputError):
        audit_worktrees(manifest)


def test_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    manifest = tmp_path / "bad.json"
    manifest.write_text('{"schema_version":1,"schema_version":1,"workers":[]}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate"):
        audit_worktrees(manifest)


def test_unregistered_worktree_is_reported_as_failure(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["path"] = str(tmp_path / "missing")
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = audit_worktrees(manifest)
    assert result["status"] == "fail"
    assert result["workers"][0]["checks"]["registered"] is False


def test_reports_branch_and_base_mismatches(tmp_path: Path) -> None:
    _, manifest, _, _ = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["workers"][0]["branch"] = "unexpected-branch"
    payload["workers"][0]["base_commit"] = "0" * 40
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    worker = audit_worktrees(manifest)["workers"][0]
    assert worker["status"] == "fail"
    assert worker["checks"]["branch_matches"] is False
    assert worker["checks"]["base_is_ancestor"] is False
