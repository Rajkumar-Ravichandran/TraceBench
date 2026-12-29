"""Compare local snapshots of MLflow GenAI issues without an MLflow dependency."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES

_SCHEMA_VERSION = 1
_MAX_ISSUES = 100_000
_RFC3339 = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
_STATUSES = {"pending", "resolved", "rejected"}
_SEVERITIES = {"not_an_issue", "low", "medium", "high"}


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where} must be a non-empty string")
    return value.strip()


def _timestamp(value: Any, where: str) -> dt.datetime:
    text = _text(value, where)
    if not _RFC3339.fullmatch(text):
        raise InputError(f"{where} must be an RFC 3339 timestamp with a timezone")
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError as exc:
        raise InputError(
            f"{where} must be an RFC 3339 timestamp with a timezone"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InputError(f"{where} must be an RFC 3339 timestamp with a timezone")
    return parsed


def _snapshot(path: str | Path, label: str) -> dict[str, Any]:
    source = Path(path)
    try:
        with source.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(f"{label} exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=_reject_non_json_constant,
        )
    except InputError:
        raise
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        JSONNestingError,
        ValueError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read {label} {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError(f"{label} must be a JSON object")
    schema_version = value.get("schema_version")
    if (
        not isinstance(schema_version, int)
        or isinstance(schema_version, bool)
        or schema_version != _SCHEMA_VERSION
    ):
        raise InputError(f"{label} schema_version must be {_SCHEMA_VERSION}")
    experiment_id = _text(value.get("experiment_id"), f"{label}.experiment_id")
    scope = _text(value.get("scope"), f"{label}.scope")
    captured = _timestamp(value.get("captured_at"), f"{label}.captured_at")
    issues = value.get("issues")
    if not isinstance(issues, list):
        raise InputError(f"{label}.issues must be an array")
    if len(issues) > _MAX_ISSUES:
        raise InputError(f"{label}.issues exceeds the {_MAX_ISSUES}-issue limit")

    by_id: dict[str, dict[str, Any]] = {}
    for index, issue in enumerate(issues):
        where = f"{label}.issues[{index}]"
        if not isinstance(issue, dict):
            raise InputError(f"{where} must be an object")
        issue_id = _text(issue.get("issue_id"), f"{where}.issue_id")
        if issue_id in by_id:
            raise InputError(f"{label} contains duplicate issue_id {issue_id!r}")
        if issue.get("experiment_id") != experiment_id:
            raise InputError(f"{where}.experiment_id does not match the snapshot")
        _text(issue.get("name"), f"{where}.name")
        status = _text(issue.get("status"), f"{where}.status").lower()
        if status not in _STATUSES:
            raise InputError(
                f"{where}.status must be one of {', '.join(sorted(_STATUSES))}"
            )
        severity = issue.get("severity")
        if severity is not None:
            severity = _text(severity, f"{where}.severity").lower()
            if severity not in _SEVERITIES:
                raise InputError(
                    f"{where}.severity must be one of {', '.join(sorted(_SEVERITIES))}"
                )
        categories = issue.get("categories")
        if categories is not None and (
            not isinstance(categories, list)
            or any(not isinstance(item, str) or not item.strip() for item in categories)
        ):
            raise InputError(
                f"{where}.categories must be an array of non-empty strings"
            )
        trace_count = issue.get("trace_count")
        if trace_count is not None and (
            not isinstance(trace_count, int)
            or isinstance(trace_count, bool)
            or trace_count < 0
        ):
            raise InputError(f"{where}.trace_count must be a non-negative integer")
        description = issue.get("description")
        if description is not None and not isinstance(description, str):
            raise InputError(f"{where}.description must be a string when present")
        root_causes = issue.get("root_causes")
        if root_causes is not None and (
            not isinstance(root_causes, list)
            or any(not isinstance(item, str) for item in root_causes)
        ):
            raise InputError(f"{where}.root_causes must be an array of strings")
        normalized = dict(issue)
        normalized["status"] = status
        normalized["severity"] = severity
        normalized["categories"] = sorted(set(categories or []))
        by_id[issue_id] = normalized
    return {
        "experiment_id": experiment_id,
        "scope": scope,
        "captured_at": captured,
        "issues": by_id,
    }


def _reject_non_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON numeric constant: {value}")


def diff_mlflow_issue_snapshots(
    baseline_path: str | Path,
    candidate_path: str | Path,
    *,
    include_text: bool = False,
) -> dict[str, Any]:
    """Compare issue lifecycle snapshots; never infer resolution from absence."""
    if not isinstance(include_text, bool):
        raise InputError("include_text must be a boolean")
    baseline = _snapshot(baseline_path, "baseline snapshot")
    candidate = _snapshot(candidate_path, "candidate snapshot")
    if baseline["experiment_id"] != candidate["experiment_id"]:
        raise InputError("issue snapshots must use the same experiment_id")
    if baseline["scope"] != candidate["scope"]:
        raise InputError("issue snapshots must use the same scope")
    if candidate["captured_at"] <= baseline["captured_at"]:
        raise InputError("candidate snapshot captured_at must be later than baseline")

    before = baseline["issues"]
    after = candidate["issues"]
    new_ids = sorted(after.keys() - before.keys())
    absent_ids = sorted(before.keys() - after.keys())
    status_changes: list[dict[str, Any]] = []
    field_changes: list[dict[str, Any]] = []
    text_fields = ("name", "description", "root_causes")
    unchanged = 0
    for issue_id in sorted(before.keys() & after.keys()):
        old = before[issue_id]
        new = after[issue_id]
        changes = {
            key: {"before": old.get(key), "after": new.get(key)}
            for key in ("status", "severity", "categories", "trace_count")
            if old.get(key) != new.get(key)
        }
        changed_text_fields = [
            key for key in text_fields if old.get(key) != new.get(key)
        ]
        if not changes and not changed_text_fields:
            unchanged += 1
            continue
        item: dict[str, Any] = {
            "issue_id": issue_id,
            "changed_fields": sorted([*changes, *changed_text_fields]),
        }
        if old.get("status") != new.get("status"):
            item["status"] = {
                "from": old.get("status"),
                "to": new.get("status"),
            }
            status_changes.append(
                {
                    "issue_id": issue_id,
                    "from": old.get("status"),
                    "to": new.get("status"),
                }
            )
        if include_text:
            item["changes"] = changes
            for key in text_fields:
                if old.get(key) != new.get(key):
                    item.setdefault("text_changes", {})[key] = {
                        "before": old.get(key),
                        "after": new.get(key),
                    }
        field_changes.append(item)

    result: dict[str, Any] = {
        "schema_version": 1,
        "report": "tracebench.mlflow_issue_snapshot_diff/v1",
        "experiment_id": baseline["experiment_id"],
        "scope": baseline["scope"],
        "baseline_captured_at": baseline["captured_at"].isoformat(),
        "candidate_captured_at": candidate["captured_at"].isoformat(),
        "counts": {
            "baseline": len(before),
            "candidate": len(after),
            "new": len(new_ids),
            "absent_from_candidate": len(absent_ids),
            "status_changed": len(status_changes),
            "other_fields_changed": sum(
                any(key not in {"status"} for key in item["changed_fields"])
                for item in field_changes
            ),
            "unchanged": unchanged,
        },
        "new_issue_ids": new_ids,
        "absent_from_candidate_issue_ids": absent_ids,
        "status_changes": status_changes,
        "field_changes": field_changes,
        "interpretation_limits": [
            "An issue absent from the candidate snapshot is not necessarily resolved or deleted; check that both exports contain the same complete search scope.",
            "Issue status and trace counts describe MLflow records. They do not prove that an application defect is fixed.",
        ],
    }
    if include_text:
        result["text_included"] = True
    else:
        result["text_included"] = False
    return result
