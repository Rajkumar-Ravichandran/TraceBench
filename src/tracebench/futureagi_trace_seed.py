"""Create privacy-minimized review seeds from Future AGI trace exports."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import reject_duplicate_keys

_REQUIRED = (
    "trace_id",
    "trace_name",
    "span_name",
    "input",
    "output",
    "status",
    "latency_ms",
    "model",
)
_MAX_ROWS = 10_000


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite number {value} is not valid JSON")


def _digest(value: Any) -> str:
    try:
        encoded = json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise InputError(
            "Future AGI trace content must contain finite JSON values"
        ) from exc
    return hashlib.sha256(encoded).hexdigest()


def _read_rows(path: Path) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read Future AGI trace export {path}: {exc}") from exc
    try:
        value = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except (json.JSONDecodeError, ValueError) as exc:
        value = []
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise InputError(
                f"Future AGI trace export is not valid JSON or JSONL: {exc}"
            ) from exc
        for number, line in enumerate(lines, 1):
            try:
                value.append(
                    json.loads(
                        line,
                        object_pairs_hook=reject_duplicate_keys,
                        parse_constant=_reject_constant,
                    )
                )
            except (json.JSONDecodeError, ValueError) as line_exc:
                raise InputError(
                    f"invalid Future AGI JSONL line {number}: {line_exc}"
                ) from line_exc
    rows = value if isinstance(value, list) else [value]
    if not rows:
        raise InputError("Future AGI trace export must contain at least one row")
    if len(rows) > _MAX_ROWS:
        raise InputError(f"Future AGI trace export exceeds {_MAX_ROWS} rows")
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise InputError(f"Future AGI trace row {index} must be an object")
        missing = [key for key in _REQUIRED if key not in row]
        if missing:
            raise InputError(
                f"Future AGI trace row {index} is missing fields: {', '.join(missing)}"
            )
        for key in ("trace_id", "trace_name", "span_name"):
            if not isinstance(row[key], str) or not row[key].strip():
                raise InputError(
                    f"Future AGI trace row {index}.{key} must be a non-empty string"
                )
        if row["status"] is not None and not isinstance(row["status"], str):
            raise InputError(
                f"Future AGI trace row {index}.status must be a string or null"
            )
        if row["model"] is not None and not isinstance(row["model"], str):
            raise InputError(
                f"Future AGI trace row {index}.model must be a string or null"
            )
        latency = row["latency_ms"]
        if latency is not None and (
            isinstance(latency, bool)
            or not isinstance(latency, (int, float))
            or not math.isfinite(latency)
            or latency < 0
        ):
            raise InputError(
                f"Future AGI trace row {index}.latency_ms must be a non-negative number or null"
            )
    return rows


def futureagi_traces_to_seed(
    path: str | Path, *, include_content: bool = False
) -> dict[str, Any]:
    """Create unapproved, review-only cases from documented flat trace rows."""
    rows = _read_rows(Path(path))
    cases = []
    for index, row in enumerate(rows):
        identity = f"{row['trace_id']}\0{row['span_name']}\0{index}".encode()
        case: dict[str, Any] = {
            "case_id": "fagi-" + hashlib.sha256(identity).hexdigest()[:16],
            "source": {
                "trace_id": row["trace_id"],
                "trace_name": row["trace_name"],
                "span_name": row["span_name"],
                "model": row["model"],
                "status": row["status"],
                "latency_ms": row["latency_ms"],
                "input_sha256": _digest(row["input"]),
                "output_sha256": _digest(row["output"]),
            },
            "review_status": "needs_human_review",
            "oracle_status": "not_approved",
        }
        if include_content:
            case["input"] = row["input"]
            case["candidate_expected_output"] = row["output"]
        cases.append(case)
    return {
        "schema": "tracebench.futureagi_trace_seed",
        "schema_version": 1,
        "source_format": "futureagi_trace_export",
        "trace_count": len(cases),
        "source_content_included": include_content,
        "cases": cases,
    }
