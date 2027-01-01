"""Check planned write scopes before parallel agents start work."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from .errors import InputError
from .jsonutil import DuplicateJSONKeyError, reject_duplicate_keys

_MAX_MANIFEST_BYTES = 1_048_576
_MAX_WORKERS = 128
_MAX_PATHS_PER_WORKER = 256
_MAX_TOTAL_PATHS = 8_192
_MAX_TOTAL_DEPENDENCIES = 8_192
_MAX_PATH_LENGTH = 1_024
_MAX_PATH_SEGMENTS = 64
_MAX_WORKER_ID_LENGTH = 128
_MAX_OVERLAP_EXAMPLES_PER_PAIR = 100


def validate_planned_path(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise InputError(f"{where} must be a non-empty, trimmed repo-relative path")
    if "\\" in value or "\x00" in value:
        raise InputError(f"{where} must use forward slashes and contain no NUL bytes")
    if len(value) > _MAX_PATH_LENGTH:
        raise InputError(f"{where} exceeds the {_MAX_PATH_LENGTH}-character path limit")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise InputError(f"{where} must not contain control characters")
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise InputError(f"{where} must be repo-relative, not absolute")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise InputError(f"{where} must not contain empty, '.' or '..' path segments")
    if len(parts) > _MAX_PATH_SEGMENTS:
        raise InputError(f"{where} exceeds the {_MAX_PATH_SEGMENTS}-segment path limit")
    if any(char in value for char in "*?[]"):
        raise InputError(
            f"{where} must be a literal path; glob patterns are not supported"
        )
    if posix.as_posix() != value:
        raise InputError(f"{where} must use a normalized repo-relative path")
    return value


def validate_planned_paths(value: Any, where: str) -> list[str]:
    """Validate and sort one worker's literal write-scope paths."""
    if not isinstance(value, list) or not value:
        raise InputError(f"{where} must be a non-empty array")
    if len(value) > _MAX_PATHS_PER_WORKER:
        raise InputError(
            f"{where} cannot contain more than {_MAX_PATHS_PER_WORKER} paths"
        )
    paths = [
        validate_planned_path(item, f"{where}[{path_index}]")
        for path_index, item in enumerate(value)
    ]
    if len(paths) != len(set(paths)):
        raise InputError(f"{where} must not contain duplicate paths")
    return sorted(paths)


def audit_worktree_plan(manifest_path: Path) -> dict[str, Any]:
    """Report exact and parent/child overlaps in user-supplied worker scopes."""
    path = Path(manifest_path)
    try:
        with path.open("rb") as source:
            raw_bytes = source.read(_MAX_MANIFEST_BYTES + 1)
        if len(raw_bytes) > _MAX_MANIFEST_BYTES:
            raise InputError("worktree plan manifest exceeds the 1 MiB size limit")
        raw = json.loads(
            raw_bytes.decode("utf-8"),
            object_pairs_hook=reject_duplicate_keys,
        )
    except InputError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
        raise InputError(f"cannot read worktree plan manifest {path}: {exc}") from exc

    if (
        not isinstance(raw, dict)
        or type(raw.get("schema_version")) is not int
        or raw["schema_version"] != 1
    ):
        raise InputError(
            "worktree plan manifest must be an object with schema_version 1"
        )
    workers = raw.get("workers")
    if not isinstance(workers, list) or not workers:
        raise InputError("worktree plan workers must be a non-empty array")
    if len(workers) > _MAX_WORKERS:
        raise InputError(
            f"worktree plan cannot contain more than {_MAX_WORKERS} workers"
        )

    ids: set[str] = set()
    normalized_workers: list[dict[str, Any]] = []
    total_paths = 0
    total_dependencies = 0
    for index, worker in enumerate(workers):
        where = f"workers[{index}]"
        if not isinstance(worker, dict):
            raise InputError(f"{where} must be an object")
        worker_id = worker.get("id")
        if (
            not isinstance(worker_id, str)
            or not worker_id.strip()
            or worker_id != worker_id.strip()
        ):
            raise InputError(f"{where}.id must be a non-empty, trimmed string")
        if len(worker_id) > _MAX_WORKER_ID_LENGTH:
            raise InputError(
                f"{where}.id exceeds the {_MAX_WORKER_ID_LENGTH}-character limit"
            )
        if worker_id in ids:
            raise InputError(f"duplicate worker id: {worker_id}")
        ids.add(worker_id)
        paths = validate_planned_paths(
            worker.get("planned_paths"), f"{where}.planned_paths"
        )
        total_paths += len(paths)
        if total_paths > _MAX_TOTAL_PATHS:
            raise InputError(
                f"worktree plan cannot contain more than {_MAX_TOTAL_PATHS} paths"
            )
        dependencies = worker.get("depends_on", [])
        if not isinstance(dependencies, list):
            raise InputError(f"{where}.depends_on must be an array of worker IDs")
        if len(dependencies) > _MAX_WORKERS:
            raise InputError(
                f"{where}.depends_on cannot contain more than {_MAX_WORKERS} worker IDs"
            )
        if any(
            not isinstance(dependency, str)
            or not dependency
            or dependency != dependency.strip()
            for dependency in dependencies
        ):
            raise InputError(
                f"{where}.depends_on must contain non-empty, trimmed worker IDs"
            )
        if len(dependencies) != len(set(dependencies)):
            raise InputError(
                f"{where}.depends_on must not contain duplicate worker IDs"
            )
        if worker_id in dependencies:
            raise InputError(f"{where}.depends_on must not include its own worker ID")
        total_dependencies += len(dependencies)
        if total_dependencies > _MAX_TOTAL_DEPENDENCIES:
            raise InputError(
                "worktree plan cannot contain more than "
                f"{_MAX_TOTAL_DEPENDENCIES} dependencies"
            )
        normalized_workers.append(
            {
                "id": worker_id,
                "planned_paths": sorted(paths),
                "depends_on": sorted(dependencies),
            }
        )

    for worker in normalized_workers:
        for dependency in worker["depends_on"]:
            if dependency not in ids:
                raise InputError(
                    f"worker {worker['id']!r} depends on unknown worker {dependency!r}"
                )

    # Store each prior path under all of its ancestors. This detects exact matches
    # and file/directory prefix overlaps without comparing every pair of paths.
    exact_owners: dict[str, list[tuple[str, str]]] = {}
    descendant_owners: dict[str, list[tuple[str, str]]] = {}
    overlap_counts: dict[tuple[str, str], int] = {}
    overlap_examples: dict[tuple[str, str], set[tuple[str, str]]] = {}

    def record_overlap(pair: tuple[str, str], left: str, right: str) -> None:
        overlap_counts[pair] = overlap_counts.get(pair, 0) + 1
        examples = overlap_examples.setdefault(pair, set())
        if len(examples) < _MAX_OVERLAP_EXAMPLES_PER_PAIR:
            examples.add((left, right))

    for worker in normalized_workers:
        worker_id = worker["id"]
        for planned in worker["planned_paths"]:
            parts = planned.split("/")
            prefixes = ["/".join(parts[:end]) for end in range(1, len(parts) + 1)]
            for prefix in prefixes:
                for previous_id, previous_path in exact_owners.get(prefix, []):
                    if previous_id != worker_id:
                        pair = (previous_id, worker_id)
                        record_overlap(pair, previous_path, planned)
            for previous_id, previous_path in descendant_owners.get(planned, []):
                if previous_id != worker_id:
                    pair = (previous_id, worker_id)
                    record_overlap(pair, previous_path, planned)
            exact_owners.setdefault(planned, []).append((worker_id, planned))
            for prefix in prefixes[:-1]:
                descendant_owners.setdefault(prefix, []).append((worker_id, planned))

    risks = [
        {
            "status": "review",
            "workers": [left_id, right_id],
            "overlap_count": overlap_counts[(left_id, right_id)],
            "overlapping_paths": [
                {"left": left_path, "right": right_path}
                for left_path, right_path in sorted(
                    overlap_examples[(left_id, right_id)]
                )
            ],
            "truncated": overlap_counts[(left_id, right_id)]
            > len(overlap_examples[(left_id, right_id)]),
            "reason": (
                "Planned scopes contain the same path or a parent/child path; "
                "review ownership before starting these workers."
            ),
        }
        for left_id, right_id in overlap_counts
    ]
    execution_waves = _execution_waves(
        normalized_workers,
        {frozenset(pair) for pair in overlap_counts},
    )
    return {
        "schema_version": 1,
        "status": "pass",
        "review_required": bool(risks),
        "workers": normalized_workers,
        "planned_scope_risks": risks,
        "execution_waves": execution_waves,
        "schedule_limit": (
            "Waves respect declared dependencies and serialize detected literal path overlaps. "
            "The deterministic greedy schedule does not infer semantic dependencies or enforce "
            "process isolation."
        ),
        "path_match_limit": (
            "Checks literal repo-relative paths for exact or parent/child overlap. "
            "It does not expand globs or infer undeclared dependencies."
        ),
        "evidence_limit": (
            "The plan is supplied by the user. This report does not prove that an agent "
            "will follow its planned paths or that disjoint paths have no semantic dependency."
        ),
    }


def _execution_waves(
    workers: list[dict[str, Any]], conflicts: set[frozenset[str]]
) -> list[list[str]]:
    """Build deterministic parallel waves from declared dependencies and path conflicts."""
    dependencies = {worker["id"]: set(worker["depends_on"]) for worker in workers}
    pending = set(dependencies)
    completed: set[str] = set()
    waves: list[list[str]] = []

    while pending:
        ready = sorted(
            worker_id for worker_id in pending if dependencies[worker_id] <= completed
        )
        if not ready:
            cycle_members = ", ".join(sorted(pending))
            raise InputError(
                f"worktree plan dependencies contain a cycle among workers: {cycle_members}"
            )

        wave: list[str] = []
        for worker_id in ready:
            if all(
                frozenset((worker_id, selected)) not in conflicts for selected in wave
            ):
                wave.append(worker_id)
        waves.append(wave)
        completed.update(wave)
        pending.difference_update(wave)

    return waves
