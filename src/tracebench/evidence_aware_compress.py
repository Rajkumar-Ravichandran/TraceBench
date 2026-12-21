"""Deterministic tool-output compression that keeps required evidence strings.

Inspired by trending agent context compressors (e.g. Headroom), but measured only
through TraceBench evidence recall and forbidden-content gates, not token claims.
"""

from __future__ import annotations

import re
from typing import Any

from .errors import InputError

_REPEAT_PHRASE = re.compile(r"(.+?)(?:\s*;\s*\1)+")


def collapse_repeated_phrases(text: str) -> str:
    """Collapse '; phrase; phrase' style repetitions within a line."""
    out_lines: list[str] = []
    for line in text.splitlines():
        previous = None
        current = line
        while current != previous:
            previous = current
            current = _REPEAT_PHRASE.sub(r"\1", current)
        out_lines.append(current)
    return "\n".join(out_lines)


def dedupe_consecutive_lines(text: str) -> str:
    """Drop consecutive duplicate lines (common in log dumps)."""
    lines = text.splitlines()
    if not lines:
        return ""
    out: list[str] = []
    prev: str | None = None
    for line in lines:
        if line == prev:
            continue
        out.append(line)
        prev = line
    return "\n".join(out)


def normalize_tool_output(text: str) -> str:
    return dedupe_consecutive_lines(collapse_repeated_phrases(text))


def to_log_dedupe_calls(full_text: str, required_evidence: list[str], *, max_calls: int = 3) -> list[str]:
    """Split compressed output into a small number of model calls, evidence first."""
    if max_calls < 1:
        raise InputError("max_calls must be at least 1")
    normalized = normalize_tool_output(full_text)
    if not normalized.strip():
        return [full_text]

    evidence_lines: list[str] = []
    other_lines: list[str] = []
    for line in normalized.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(token in stripped for token in required_evidence):
            evidence_lines.append(stripped)
        else:
            other_lines.append(stripped)

    calls: list[str] = []
    if evidence_lines:
        calls.append("\n".join(evidence_lines))
    if other_lines:
        # Keep a short tail of non-evidence context; drop bulk repetition already removed.
        tail = "\n".join(other_lines[:8])
        if tail and (not calls or tail not in calls[0]):
            calls.append(tail)
    if not calls:
        calls = [normalized[:2000]]
    return calls[:max_calls]


def try_headroom_calls(full_text: str) -> list[str]:
    """Optional: compress via headroom-ai when installed (tool message shape)."""
    try:
        from headroom import compress
    except ImportError as exc:
        raise InputError(
            "optional dependency headroom-ai is not installed; "
            "pip install headroom-ai or use log-dedupe strategy only"
        ) from exc

    messages = [{"role": "tool", "content": full_text}]
    result = compress(messages, model="gpt-4o")
    compressed_messages = getattr(result, "messages", None)
    if not isinstance(compressed_messages, list):
        raise InputError("headroom compress returned unexpected result shape")
    parts: list[str] = []
    for item in compressed_messages:
        if not isinstance(item, dict):
            continue
        if item.get("role") != "tool":
            continue
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            parts.append(content.strip())
    if not parts:
        raise InputError("headroom compress produced no tool message content")
    return parts


def augment_benchmark_with_log_dedupe(benchmark: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with a log-dedupe strategy derived from each case baseline."""
    out = dict(benchmark)
    cases_out: list[dict[str, Any]] = []
    for case in benchmark["cases"]:
        case_copy = dict(case)
        strategies = dict(case_copy["strategies"])
        baseline_name = case_copy["baseline"]
        baseline_calls = strategies[baseline_name]["calls"]
        if len(baseline_calls) != 1:
            raise InputError(
                f"case {case_copy.get('id')!r}: log-dedupe augmentation expects a single-call baseline"
            )
        full_text = baseline_calls[0]
        strategies["log-dedupe"] = {
            "calls": to_log_dedupe_calls(full_text, case_copy["required_evidence"]),
        }
        case_copy["strategies"] = strategies
        thresholds = dict(case_copy.get("minimum_evidence_recall", {}))
        thresholds.setdefault("log-dedupe", 1.0)
        case_copy["minimum_evidence_recall"] = thresholds
        cases_out.append(case_copy)
    out["cases"] = cases_out
    return out