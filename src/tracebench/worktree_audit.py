"""Compare a worker manifest with Git's registered worktree state."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .errors import InputError
from .jsonutil import DuplicateJSONKeyError, reject_duplicate_keys
from .worktree_plan import validate_planned_paths

_OID = re.compile(r"^[0-9a-fA-F]{40,64}$")
_MAX_TOTAL_PLANNED_PATHS = 8_192
_MAX_SCOPE_PATH_EXAMPLES = 100


def _git(repo: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise InputError(f"cannot run git: {exc}") from exc
    if result.returncode:
        detail = result.stderr.strip() or "Git command failed"
        raise InputError(f"cannot inspect repository {repo}: {detail}")
    return result.stdout


def _worktrees(repo: Path) -> list[dict[str, str | bool]]:
    output = _git(repo, "worktree", "list", "--porcelain")
    records: list[dict[str, str | bool]] = []
    record: dict[str, str | bool] = {}
    for line in (*output.splitlines(), ""):
        if not line:
            if record:
                records.append(record)
                record = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            record["path"] = value
        elif key == "HEAD":
            record["head"] = value
        elif key == "branch":
            record["branch"] = value.removeprefix("refs/heads/")
        elif key in {"detached", "bare", "locked", "prunable"}:
            record[key] = True
    return records


def _resolved(path: Path, *, base: Path) -> Path:
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def _changed_paths(repo: Path, base_commit: str, head_commit: str) -> set[str]:
    output = _git(
        repo, "diff", "--name-only", "--no-renames", "-z", base_commit, head_commit, "--"
    )
    return {path for path in output.split("\0") if path}


def _path_is_planned(path: str, planned_paths: list[str]) -> bool:
    return any(path == planned or path.startswith(f"{planned}/") for planned in planned_paths)


def _planned_scope_report(actual_paths: set[str], planned_paths: list[str]) -> dict:
    changed = sorted(actual_paths)
    out_of_scope = [path for path in changed if not _path_is_planned(path, planned_paths)]
    return {
        "status": "fail" if out_of_scope else "pass",
        "planned_paths": planned_paths,
        "changed_path_count": len(changed),
        "changed_paths": changed[:_MAX_SCOPE_PATH_EXAMPLES],
        "out_of_scope_count": len(out_of_scope),
        "out_of_scope_paths": out_of_scope[:_MAX_SCOPE_PATH_EXAMPLES],
        "truncated": len(changed) > _MAX_SCOPE_PATH_EXAMPLES
        or len(out_of_scope) > _MAX_SCOPE_PATH_EXAMPLES,
        "path_match_limit": (
            "A planned path covers the exact path and paths below it. Matching is literal and "
            "case-sensitive; it does not expand globs or infer dependencies."
        ),
    }


def _working_tree_changes(path: Path) -> dict[str, object]:
    """Return staged/unstaged paths and metadata changes for one worktree."""
    try:
        result = subprocess.run(
            [
                "git", "-C", str(path), "status", "--porcelain=v2", "-z",
                "--untracked-files=all", "--ignored=no",
            ],
            check=False,
            capture_output=True,
        )
    except OSError as exc:
        raise InputError(f"cannot inspect worktree status in {path}: {exc}") from exc
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip() or "Git status failed"
        raise InputError(f"cannot inspect worktree status in {path}: {detail}")

    staged: set[str] = set()
    unstaged: set[str] = set()
    untracked: set[str] = set()
    unmerged: set[str] = set()
    change_details: list[dict[str, object]] = []
    records = result.stdout.split(b"\0")
    index = 0
    while index < len(records) and records[index]:
        record = records[index]
        index += 1
        if record.startswith(b"? "):
            untracked.add(os.fsdecode(record[2:]))
            continue
        kind = record[:1]
        if kind == b"1":
            fields = record.split(b" ", 8)
            expected_fields = 9
        elif kind == b"2":
            fields = record.split(b" ", 9)
            expected_fields = 10
        elif kind == b"u":
            fields = record.split(b" ", 10)
            expected_fields = 11
        else:
            raise InputError(f"cannot parse Git status in {path}")
        if len(fields) != expected_fields or len(fields[1]) != 2:
            raise InputError(f"cannot parse Git status in {path}")
        x, y = fields[1][:1], fields[1][1:]
        changed_path = os.fsdecode(fields[-1])
        previous_path = None
        if kind == b"2":
            if index >= len(records) or not records[index]:
                raise InputError(f"cannot parse renamed Git path in {path}")
            previous_path = os.fsdecode(records[index])
            index += 1
        if x != b".":
            staged.add(changed_path)
        if y != b".":
            unstaged.add(changed_path)
        if previous_path is not None:
            if x != b".":
                staged.add(previous_path)
            if y != b".":
                unstaged.add(previous_path)
        if kind == b"u":
            unmerged.add(changed_path)
            stage_modes = [os.fsdecode(value) for value in fields[3:7]]
            change_details.append(
                {
                    "kind": "unmerged_conflict",
                    "path": changed_path,
                    "status": os.fsdecode(fields[1]),
                    "stage_modes": {
                        "stage_1": stage_modes[0],
                        "stage_2": stage_modes[1],
                        "stage_3": stage_modes[2],
                        "worktree": stage_modes[3],
                    },
                }
            )
            continue

        head_mode, index_mode, worktree_mode = (
            os.fsdecode(value) for value in fields[3:6]
        )
        staged_mode_change = (
            {"from": head_mode, "to": index_mode}
            if x != b"." and head_mode != index_mode
            else None
        )
        unstaged_mode_change = (
            {"from": index_mode, "to": worktree_mode}
            if y != b"." and index_mode != worktree_mode
            else None
        )
        if previous_path is None and staged_mode_change is None and unstaged_mode_change is None:
            continue
        file_type_changed = any(
            change["from"][:3] != change["to"][:3]
            for change in (staged_mode_change, unstaged_mode_change)
            if change is not None
        )
        operation = fields[8][:1] if kind == b"2" else b""
        detail: dict[str, object] = {
            "kind": (
                "rename" if operation == b"R"
                else "copy" if operation == b"C"
                else "file_type_change" if file_type_changed
                else "mode_change"
            ),
            "path": changed_path,
        }
        if previous_path is not None:
            detail["previous_path"] = previous_path
        if staged_mode_change is not None:
            detail["staged_mode_change"] = staged_mode_change
        if unstaged_mode_change is not None:
            detail["unstaged_mode_change"] = unstaged_mode_change
        change_details.append(detail)
    return {
        "staged": sorted(staged),
        "unstaged": sorted(unstaged),
        "untracked": sorted(untracked),
        "unmerged": sorted(unmerged),
        "change_details": sorted(change_details, key=lambda item: (item["path"], item["kind"])),
    }


def _working_tree_paths(changes: dict[str, object]) -> set[str]:
    return set().union(
        *(set(changes[name]) for name in ("staged", "unstaged", "untracked", "unmerged"))
    )


def _merge_status(repo: Path, left_head: str, right_head: str) -> str:
    """Classify whether Git can merge two recorded heads without conflicts."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "merge-tree", "--write-tree", "--quiet", left_head, right_head],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise InputError(f"cannot run git merge-tree: {exc}") from exc
    if result.returncode == 0:
        return "clean"
    if result.returncode == 1:
        return "conflict"
    detail = result.stderr.strip() or "Git merge-tree failed"
    raise InputError(f"cannot simulate worktree integration in {repo}: {detail}")


def audit_worktrees(manifest_path: Path, repo_override: Path | None = None) -> dict:
    """Return deterministic consistency checks for a worktree manifest."""
    try:
        raw = json.loads(
            manifest_path.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicate_keys,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
        raise InputError(f"cannot read worktree manifest {manifest_path}: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise InputError("worktree manifest must be an object with schema_version 1")
    workers = raw.get("workers")
    if not isinstance(workers, list) or not workers:
        raise InputError("worktree manifest workers must be a non-empty array")
    manifest_dir = manifest_path.resolve().parent
    repo_value = raw.get("repository", ".")
    if not isinstance(repo_value, str) or not repo_value.strip():
        raise InputError("manifest repository must be a non-empty path")
    repo = (repo_override or _resolved(Path(repo_value), base=manifest_dir)).resolve()
    root = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    registered = _worktrees(root)
    by_path = {Path(str(item["path"])).resolve(): item for item in registered if "path" in item}

    ids: set[str] = set()
    paths: set[Path] = set()
    branches: set[str] = set()
    results: list[dict] = []
    comparable_workers: list[tuple[str, str, str, set[str]]] = []
    working_trees: list[tuple[str, dict[str, object]]] = []
    total_planned_paths = 0
    for index, worker in enumerate(workers):
        if not isinstance(worker, dict):
            raise InputError(f"workers[{index}] must be an object")
        worker_id = worker.get("id")
        path_value = worker.get("path")
        branch = worker.get("branch")
        head = worker.get("head_commit")
        base_commit = worker.get("base_commit")
        if not isinstance(worker_id, str) or not worker_id.strip():
            raise InputError(f"workers[{index}].id must be a non-empty string")
        if worker_id in ids:
            raise InputError(f"duplicate worker id: {worker_id}")
        ids.add(worker_id)
        if not isinstance(path_value, str) or not path_value.strip():
            raise InputError(f"workers[{index}].path must be a non-empty path")
        if not isinstance(branch, str) or not branch.strip():
            raise InputError(f"workers[{index}].branch must be a non-empty branch")
        if branch in branches:
            raise InputError(f"duplicate worker branch: {branch}")
        branches.add(branch)
        if not isinstance(head, str) or not _OID.fullmatch(head):
            raise InputError(f"workers[{index}].head_commit must be a full Git object ID")
        if base_commit is not None and (
            not isinstance(base_commit, str) or not _OID.fullmatch(base_commit)
        ):
            raise InputError(f"workers[{index}].base_commit must be a full Git object ID")
        planned_paths = None
        if "planned_paths" in worker:
            if base_commit is None:
                raise InputError(
                    f"workers[{index}].base_commit is required when planned_paths are provided"
                )
            planned_paths = validate_planned_paths(
                worker["planned_paths"], f"workers[{index}].planned_paths"
            )
            total_planned_paths += len(planned_paths)
            if total_planned_paths > _MAX_TOTAL_PLANNED_PATHS:
                raise InputError(
                    f"worktree manifest cannot contain more than {_MAX_TOTAL_PLANNED_PATHS} planned paths"
                )
        path = _resolved(Path(path_value), base=manifest_dir)
        if path in paths:
            raise InputError(f"duplicate worker path: {path}")
        paths.add(path)
        actual = by_path.get(path)
        checks = {"registered": actual is not None}
        working_tree = _working_tree_changes(path) if actual is not None else None
        planned_scope = None
        if working_tree is not None:
            working_trees.append((worker_id, working_tree))
        if actual is not None:
            actual_branch = actual.get("branch")
            checks["branch_matches"] = actual_branch == branch
            checks["head_matches"] = actual.get("head", "").lower() == head.lower()
            if base_commit is not None:
                try:
                    _git(root, "merge-base", "--is-ancestor", base_commit, str(actual["head"]))
                    checks["base_is_ancestor"] = True
                except InputError:
                    checks["base_is_ancestor"] = False
                if (
                    checks["base_is_ancestor"] is True
                    and checks["head_matches"] is True
                    and checks["branch_matches"] is True
                ):
                    committed_paths = _changed_paths(root, base_commit, str(actual["head"]))
                    comparable_workers.append(
                        (
                            worker_id,
                            base_commit.lower(),
                            str(actual["head"]),
                            committed_paths,
                        )
                    )
                    if planned_paths is not None and working_tree is not None:
                        observed_paths = committed_paths | _working_tree_paths(working_tree)
                        planned_scope = _planned_scope_report(observed_paths, planned_paths)
            else:
                checks["base_is_ancestor"] = None
        else:
            checks.update(branch_matches=False, head_matches=False, base_is_ancestor=None)
        results.append(
            {
                "id": worker_id,
                "path": str(path),
                "expected_branch": branch,
                "expected_head": head.lower(),
                "checks": checks,
                "working_tree": (
                    {**working_tree, "clean": not _working_tree_paths(working_tree)}
                    if working_tree is not None else None
                ),
                "planned_scope": planned_scope,
                "status": "pass"
                if all(value is True for value in checks.values())
                and not (working_tree and working_tree["unmerged"])
                and (planned_scope is None or planned_scope["status"] == "pass")
                else "fail",
            }
        )
    ok = all(item["status"] == "pass" for item in results)
    integration_risks = []
    for index, (left_id, left_base, left_head, left_paths) in enumerate(comparable_workers):
        for right_id, right_base, right_head, right_paths in comparable_workers[index + 1 :]:
            if left_base != right_base:
                continue
            overlapping_paths = sorted(left_paths & right_paths)
            if overlapping_paths:
                integration_risks.append(
                    {
                        "status": "review",
                        "workers": [left_id, right_id],
                        "base_commit": left_base,
                        "overlapping_paths": overlapping_paths,
                        "merge_status": _merge_status(root, left_head, right_head),
                        "reason": "Both workers changed these paths from the same base; review integration before merge.",
                    }
                )
    uncommitted_risks = []
    for index, (left_id, left_changes) in enumerate(working_trees):
        left_paths = _working_tree_paths(left_changes)
        for right_id, right_changes in working_trees[index + 1 :]:
            right_paths = _working_tree_paths(right_changes)
            overlapping_paths = sorted(left_paths & right_paths)
            if overlapping_paths:
                uncommitted_risks.append(
                    {
                        "status": "review",
                        "workers": [left_id, right_id],
                        "overlapping_paths": overlapping_paths,
                        "changes": {
                            left_id: left_changes,
                            right_id: right_changes,
                        },
                        "reason": "Both worktrees have uncommitted changes to these paths; review before integration.",
                    }
                )
    return {
        "schema_version": 1,
        "status": "pass" if ok else "fail",
        "repository": str(root),
        "workers": results,
        "integration_risks": integration_risks,
        "uncommitted_risks": uncommitted_risks,
        "integration_risk_limit": (
            "Reports committed paths changed by multiple workers from the same base. Git's merge-tree classifies "
            "whether the recorded heads have textual conflicts. A clean merge does not prove semantic "
            "independence, and later commits can change the result."
        ),
        "working_tree_limit": "Reports one Git status snapshot per registered worktree. It excludes ignored files and does not prove that files remain unchanged after the snapshot.",
        "evidence_limit": "Checks Git worktree registration, recorded branch/commit values, and current Git file status. It does not prove process or OS isolation, worker identity, exclusive access, or correct work.",
    }
