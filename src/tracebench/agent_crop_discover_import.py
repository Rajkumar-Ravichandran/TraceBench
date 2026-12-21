"""Import local agent-crop JSONL friction events into discover-shaped audits."""

from __future__ import annotations

import json
from typing import Any

from .autofa_discover_import import load_autofa_discover_export, relai_audit_from_autofa_discover
from .errors import InputError

_CROP_CATEGORIES = frozenset({
    "serial-wait",
    "repeat-pitfall",
    "design-churn",
    "decision-batching",
    "tool-misuse",
    "no-evidence",
    "spec-drift",
    "human-wait",
    "other",
})


def _clip(text: str, *, limit: int = 240) -> str:
    cleaned = " ".join(str(text).split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def parse_agent_crop_events_jsonl(text: str) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            event = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise InputError(f"agent-crop events line {line_number}: invalid JSON ({exc.msg})") from exc
        if not isinstance(event, dict):
            continue
        ev_type = event.get("ev")
        timestamp = event.get("t", line_number)
        if ev_type == "probe_report" and event.get("phase") == "blocked":
            category = event.get("category", "other")
            if category not in _CROP_CATEGORIES:
                category = "other"
            task_id = event.get("task_id") or event.get("work_id") or f"line-{line_number}"
            card_id = f"{task_id}-{timestamp}"
            if card_id in seen:
                card_id = f"{card_id}-{line_number}"
            seen.add(card_id)
            cause = event.get("cause") or event.get("summary") or "blocked without cause text"
            cards.append({
                "id": card_id,
                "pattern": category,
                "confidence": "medium",
                "excerpts": [{"role": "blocked_report", "redacted_text": _clip(cause)}],
            })
        elif ev_type == "tool_churn":
            tool = event.get("tool", "tool")
            card_id = f"churn-{tool}-{timestamp}"
            if card_id in seen:
                card_id = f"{card_id}-{line_number}"
            seen.add(card_id)
            count = event.get("count", "?")
            failures = event.get("failures", 0)
            cards.append({
                "id": card_id,
                "pattern": "tool_churn",
                "confidence": "high",
                "excerpts": [{
                    "role": "friction_evidence",
                    "redacted_text": _clip(
                        f"tool {tool} churn count={count} failures={failures}"
                    ),
                }],
            })
        if len(cards) >= 24:
            break
    if not cards:
        raise InputError(
            "agent-crop events contained no importable probe_report blocked or tool_churn rows"
        )
    return cards


def build_autofa_export_from_agent_crop(
    text: str,
    *,
    export_id: str,
) -> dict[str, Any]:
    if not export_id.strip():
        raise InputError("export_id must be a non-empty string")
    cards = parse_agent_crop_events_jsonl(text)
    return load_autofa_discover_export({
        "schema_version": 1,
        "export_id": export_id,
        "cards": cards,
    })


def relai_audit_from_agent_crop_events(text: str, *, export_id: str) -> dict[str, Any]:
    export = build_autofa_export_from_agent_crop(text, export_id=export_id)
    audit = relai_audit_from_autofa_discover(export)
    audit["producer"] = "tracebench.agent-crop-discover-import"
    audit["relai_discover_hint"] = (
        "Pair blocked crop categories (e.g. no-evidence) with TraceBench context gates and agent-strace session checks."
    )
    for finding in audit["findings"]:
        finding["source"] = audit["producer"]
        finding["mechanism"] = (
            "Local agent-crop friction event (probe_report blocked or deterministic tool_churn)."
        )
    return audit