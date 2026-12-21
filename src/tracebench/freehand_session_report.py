"""Summarize FreeHand session metadata without exposing session content."""

from __future__ import annotations

import html
import json
import math
import stat
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)

MAX_META_BYTES = 1024 * 1024
MAX_JOURNAL_BYTES = 128 * 1024 * 1024
MAX_JOURNAL_RECORDS = 200_000

_COUNTERS = (
    "model_calls",
    "tool_calls",
    "bash_calls",
    "patches",
    "images",
    "restarts",
    "crashes",
    "transcript_edits",
)
_TOKENS = (
    "input_tokens",
    "cached_tokens",
    "cache_write_tokens",
    "output_tokens",
    "reasoning_tokens",
)
_JOURNAL_KINDS = (
    "model_call",
    "tool_call",
    "tool_result",
    "tool_error",
    "finish",
    "turn_end",
)


def _read_text(path: Path, limit: int) -> str:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise InputError(f"FreeHand input must be a regular file: {path.name}")
        if info.st_size > limit:
            raise InputError(f"FreeHand input {path.name} exceeds {limit} bytes")
        raw = path.read_bytes()
        if len(raw) > limit:
            raise InputError(f"FreeHand input {path.name} exceeds {limit} bytes")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        return text
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"FreeHand input {path.name} contains {exc}") from exc
    except (OSError, UnicodeError, RecursionError) as exc:
        raise InputError(f"cannot read FreeHand input {path.name}: {exc}") from exc


def _require_session_directory(path: Path) -> None:
    for item, label in (
        (path, "session"),
        (path / ".state", "state"),
        (path / "log", "log"),
    ):
        try:
            mode = item.lstat().st_mode
        except OSError as exc:
            raise InputError(
                f"FreeHand {label} directory is unavailable: {exc}"
            ) from exc
        if not stat.S_ISDIR(mode):
            raise InputError(f"FreeHand {label} path must be a real directory")


def _load_meta(path: Path) -> dict[str, Any]:
    text = _read_text(path, MAX_META_BYTES)
    try:
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except (json.JSONDecodeError, DuplicateJSONKeyError, RecursionError) as exc:
        raise InputError(f"invalid FreeHand metadata JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError("FreeHand metadata must be a JSON object")
    return value


def _nonnegative_int(value: Any, field: str, *, optional: bool = False) -> int | None:
    if value is None and optional:
        return None
    if type(value) is not int or value < 0:
        raise InputError(f"FreeHand {field} must be a non-negative integer")
    return value


def _nonnegative_number(
    value: Any, field: str, *, optional: bool = False
) -> float | None:
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InputError(f"FreeHand {field} must be a finite non-negative number")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise InputError(f"FreeHand {field} must be a finite non-negative number")
    return number


def _journal_counts(path: Path) -> tuple[dict[str, int], list[str]]:
    text = _read_text(path, MAX_JOURNAL_BYTES)
    lines = text.splitlines()
    warnings: list[str] = []
    if text and not text.endswith(("\n", "\r")):
        lines = lines[:-1]
        warnings.append("The final journal line is incomplete and was not counted.")
    if len(lines) > MAX_JOURNAL_RECORDS:
        raise InputError(f"FreeHand journal exceeds {MAX_JOURNAL_RECORDS} records")
    counts = {kind: 0 for kind in _JOURNAL_KINDS}
    for index, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line, object_pairs_hook=reject_duplicate_keys)
        except (json.JSONDecodeError, DuplicateJSONKeyError, RecursionError) as exc:
            raise InputError(f"invalid FreeHand journal record {index}: {exc}") from exc
        if not isinstance(record, dict):
            raise InputError(f"FreeHand journal record {index} must be an object")
        kind = record.get("kind")
        if not isinstance(kind, str) or not kind.strip():
            raise InputError(f"FreeHand journal record {index} needs a non-empty kind")
        if kind in counts:
            counts[kind] += 1
    return counts, warnings


def evaluate_freehand_session(
    session: Path,
    *,
    max_input_tokens: int | None = None,
    max_output_tokens: int | None = None,
    max_cost_usd: float | None = None,
    max_elapsed_seconds: float | None = None,
    max_tool_calls: int | None = None,
) -> dict[str, Any]:
    """Read a local FreeHand session and apply optional usage limits."""
    limits = {
        "max_input_tokens": max_input_tokens,
        "max_output_tokens": max_output_tokens,
        "max_cost_usd": max_cost_usd,
        "max_elapsed_seconds": max_elapsed_seconds,
        "max_tool_calls": max_tool_calls,
    }
    for name, limit in limits.items():
        if limit is None:
            continue
        if isinstance(limit, bool) or not isinstance(limit, int | float):
            raise InputError(f"{name} must be a finite non-negative number")
        if not math.isfinite(float(limit)) or limit < 0:
            raise InputError(f"{name} must be a finite non-negative number")

    root = Path(session)
    _require_session_directory(root)
    meta_path = root / ".state" / "meta.json"
    journal_path = root / "log" / "journal.jsonl"
    meta = _load_meta(meta_path)
    journal_counts, warnings = _journal_counts(journal_path)

    status = meta.get("status")
    if not isinstance(status, str) or not status.strip():
        raise InputError("FreeHand status must be a non-empty string")
    version = meta.get("version")
    if version is not None and (not isinstance(version, str) or not version.strip()):
        raise InputError("FreeHand version must be a non-empty string or null")

    metrics: dict[str, Any] = {
        "elapsed_seconds": _nonnegative_number(
            meta.get("elapsed_s"), "elapsed_s", optional=True
        ),
        "cost_usd": _nonnegative_number(
            meta.get("cost_usd"), "cost_usd", optional=True
        ),
        "cost_known": meta.get("cost_known")
        if type(meta.get("cost_known")) is bool
        else None,
        "tokens": {
            field: _nonnegative_int(meta.get(field), field, optional=True)
            for field in _TOKENS
        },
        "counts": {
            field: _nonnegative_int(meta.get(field), field, optional=True)
            for field in _COUNTERS
        },
    }
    if metrics["cost_known"] is not True:
        if metrics["cost_known"] is None and metrics["cost_usd"] is not None:
            warnings.append("Cost is present but cost_known is missing or invalid.")
        metrics["cost_usd"] = None

    for meta_key, journal_key in (
        ("model_calls", "model_call"),
        ("tool_calls", "tool_call"),
    ):
        declared = metrics["counts"][meta_key]
        observed = journal_counts[journal_key]
        if declared is not None and declared != observed:
            warnings.append(
                f"Metadata {meta_key} is {declared}, but the journal records {observed} {journal_key} events."
            )

    limits = (
        ("input_tokens", max_input_tokens, metrics["tokens"]["input_tokens"]),
        ("output_tokens", max_output_tokens, metrics["tokens"]["output_tokens"]),
        ("cost_usd", max_cost_usd, metrics["cost_usd"]),
        ("elapsed_seconds", max_elapsed_seconds, metrics["elapsed_seconds"]),
        ("tool_calls", max_tool_calls, metrics["counts"]["tool_calls"]),
    )
    checks = []
    for name, limit, observed in limits:
        if limit is None:
            continue
        if observed is None:
            check_status = "not_evaluable"
        else:
            check_status = "pass" if observed <= limit else "fail"
        checks.append(
            {
                "metric": name,
                "limit": limit,
                "observed": observed,
                "status": check_status,
            }
        )
    gate = "not_requested"
    if checks:
        gate = "pass" if all(check["status"] == "pass" for check in checks) else "fail"

    return {
        "source": "FreeHand local session metadata and journal",
        "version": version,
        "status": status.strip(),
        "metrics": metrics,
        "journal_events": journal_counts,
        "budget_checks": checks,
        "gate_status": gate,
        "warnings": warnings,
        "privacy": "Prompts, replies, shell arguments, tool outputs, paths, and session IDs are omitted.",
        "interpretation_limits": [
            "FreeHand metadata reports resource use. It does not prove task correctness or safety.",
            "Cost is unknown when FreeHand marks cost_known false, even if its stored cost is zero.",
            "Budget checks use reported metadata and do not estimate missing measurements.",
            "Journal counts can differ from metadata after interrupted or partially written sessions.",
        ],
    }


def render_freehand_session_html(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    tokens = metrics["tokens"]
    counts = metrics["counts"]

    def display(value: Any) -> str:
        return "Not reported" if value is None else str(value)

    rows = [
        ("Session status", report["status"]),
        ("FreeHand version", report["version"]),
        ("Elapsed seconds", metrics["elapsed_seconds"]),
        (
            "Cost (USD)",
            metrics["cost_usd"] if metrics["cost_known"] is not False else "Unknown",
        ),
        (
            "Cost status",
            "Known" if metrics["cost_known"] is True else "Unknown / not reported",
        ),
    ]
    rows.extend(
        (name.replace("_", " ").title(), value) for name, value in tokens.items()
    )
    rows.extend(
        (name.replace("_", " ").title(), value) for name, value in counts.items()
    )
    table = "".join(
        f'<tr><th scope="row">{html.escape(label)}</th><td>{html.escape(display(value))}</td></tr>'
        for label, value in rows
    )
    checks = (
        "".join(
            "<tr>"
            f'<th scope="row">{html.escape(check["metric"])}</th>'
            f"<td>{html.escape(display(check['observed']))}</td>"
            f"<td>{html.escape(display(check['limit']))}</td>"
            f"<td>{html.escape(check['status'])}</td></tr>"
            for check in report["budget_checks"]
        )
        or '<tr><td colspan="4">No budget limits were set.</td></tr>'
    )
    warnings = (
        "".join(f"<li>{html.escape(item)}</li>" for item in report["warnings"])
        or "<li>None</li>"
    )
    limits = "".join(
        f"<li>{html.escape(item)}</li>" for item in report["interpretation_limits"]
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>FreeHand session budget report</title><style>
body{{font:15px/1.5 system-ui,sans-serif;color:#17212b;margin:2rem;max-width:920px}}h1{{font-size:1.8rem}}.note{{background:#eef5fb;border-left:4px solid #3572a5;padding:.8rem 1rem}}table{{border-collapse:collapse;width:100%;margin:1rem 0 2rem}}th,td{{border:1px solid #d5dde5;padding:.55rem .7rem;text-align:left;vertical-align:top}}th{{background:#f3f6f8}}section{{margin-top:2rem}}
</style></head><body><main><h1>FreeHand session budget report</h1>
<p class="note">Offline summary. It omits session content and does not prove task correctness.</p>
<p>Budget gate: <strong>{html.escape(report["gate_status"])}</strong></p>
<table><caption>Reported session metrics</caption><tbody>{table}</tbody></table>
<section><h2>Budget checks</h2><table><thead><tr><th scope="col">Metric</th><th scope="col">Observed</th><th scope="col">Limit</th><th scope="col">Result</th></tr></thead><tbody>{checks}</tbody></table></section>
<section><h2>Journal event counts</h2><table><tbody>{"".join(f'<tr><th scope="row">{html.escape(name)}</th><td>{value}</td></tr>' for name, value in report["journal_events"].items())}</tbody></table></section>
<section><h2>Warnings</h2><ul>{warnings}</ul></section><section><h2>Limits</h2><ul>{limits}</ul></section>
<p>{html.escape(report["privacy"])}</p></main></body></html>"""
