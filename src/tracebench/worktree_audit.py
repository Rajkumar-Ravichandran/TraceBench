"""Compare a worker manifest with Git's registered worktree state."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .errors import InputError
from .jsonutil import DuplicateJSONKeyError, reject_duplicate_keys

_OID = re.compile(r"^[0-9a-fA-F]{40,64}$")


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
    output = _git(repo, "diff", "--name-only", "-z", base_commit, head_commit, "--")
    return {path for path in output.split("\0") if path}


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
        path = _resolved(Path(path_value), base=manifest_dir)
        if path in paths:
            raise InputError(f"duplicate worker path: {path}")
        paths.add(path)
        actual = by_path.get(path)
        checks = {"registered": actual is not None}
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
                    comparable_workers.append(
                        (
                            worker_id,
                            base_commit.lower(),
                            str(actual["head"]),
                            _changed_paths(root, base_commit, str(actual["head"])),
                        )
                    )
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
                "status": "pass" if all(value is True for value in checks.values()) else "fail",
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
    return {
        "schema_version": 1,
        "status": "pass" if ok else "fail",
        "repository": str(root),
        "workers": results,
        "integration_risks": integration_risks,
        "integration_risk_limit": (
            "Reports paths changed by multiple workers from the same base. Git's merge-tree classifies "
            "whether the recorded heads have textual conflicts. A clean merge does not prove semantic "
            "independence, and later commits can change the result."
        ),
        "evidence_limit": "Checks Git worktree registration and recorded branch/commit values only. It does not prove process or OS isolation, worker identity, exclusive access, or correct work.",
    }
