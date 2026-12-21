"""Import portable failure-card exports into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def _clip(text: str, *, limit: int = 240) -> str:
    cleaned = " ".join(str(text).split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def load_autofa_discover_export(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("autofa discover export must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("autofa discover export schema_version must be 1")
    export_id = value.get("export_id")
    if not isinstance(export_id, str) or not export_id.strip():
        raise InputError("autofa discover export export_id must be a non-empty string")
    cards = value.get("cards")
    if not isinstance(cards, list) or not cards:
        raise InputError("autofa discover export cards must be a non-empty array")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, card in enumerate(cards, start=1):
        where = f"autofa discover export card {index}"
        if not isinstance(card, dict):
            raise InputError(f"{where} must be an object")
        card_id = card.get("id")
        pattern = card.get("pattern")
        if not isinstance(card_id, str) or not card_id.strip():
            raise InputError(f"{where} id must be a non-empty string")
        if card_id in seen:
            raise InputError(f"duplicate autofa discover card id {card_id!r}")
        seen.add(card_id)
        if not isinstance(pattern, str) or not pattern.strip():
            raise InputError(f"{where} pattern must be a non-empty string")
        confidence = card.get("confidence", "medium")
        if confidence not in {"high", "medium", "low"}:
            raise InputError(f"{where} confidence must be high, medium, or low")
        excerpts_in = card.get("excerpts")
        if not isinstance(excerpts_in, list) or not excerpts_in:
            raise InputError(f"{where} excerpts must be a non-empty array")
        excerpts: list[dict[str, str]] = []
        for excerpt_index, excerpt in enumerate(excerpts_in[:3], start=1):
            if not isinstance(excerpt, dict):
                raise InputError(f"{where} excerpt {excerpt_index} must be an object")
            text = excerpt.get("redacted_text")
            role = excerpt.get("role", "failure_evidence")
            if not isinstance(text, str) or not text.strip():
                raise InputError(f"{where} excerpt {excerpt_index} redacted_text required")
            if not isinstance(role, str) or not role.strip():
                raise InputError(f"{where} excerpt {excerpt_index} role required")
            excerpts.append({"role": role, "redacted_text": _clip(text)})
        normalized.append({
            "id": card_id,
            "pattern": pattern,
            "confidence": confidence,
            "excerpts": excerpts,
        })
        if len(normalized) >= _MAX_FINDINGS:
            break
    return {"schema_version": 1, "export_id": export_id, "cards": normalized}


def relai_audit_from_autofa_discover(export: dict[str, Any]) -> dict[str, Any]:
    validated = load_autofa_discover_export(export)
    findings = [
        {
            "id": card["id"],
            "kind": "risk",
            "pattern": card["pattern"],
            "confidence": card["confidence"],
            "mechanism": "Portable failure card from discover workflow (e.g. NVIDIA AutoFA bottom-up).",
            "excerpts": card["excerpts"],
            "source": "tracebench.autofa-discover-import",
        }
        for card in validated["cards"]
    ]
    return {
        "schema_version": 1,
        "producer": "tracebench.autofa-discover-import",
        "benchmark_id": validated["export_id"],
        "gate_status": "unknown",
        "relai_discover_hint": (
            "Pair with pinned TraceBench context gates; AutoFA taxonomy classify stays offline."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }