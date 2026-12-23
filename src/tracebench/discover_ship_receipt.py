"""Grade RELAI discover audits for ship / hold / abstain_review (no LLM).

Keep behavior aligned with ds-decision-agents ``dsal.relai_discover_ship_receipt``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .errors import InputError

_HOLD_PRODUCERS = frozenset({"tracebench.skillevaluator-discover-import"})


@dataclass(slots=True)
class DiscoverShipReceipt:
    decision: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    high_confidence_findings: int = 0


def grade_relai_discover_for_ship(audit: dict[str, Any]) -> DiscoverShipReceipt:
    if not isinstance(audit, dict):
        raise InputError("discover audit must be a JSON object")
    producer = audit.get("producer")
    if not isinstance(producer, str) or not producer.strip():
        raise InputError("discover audit producer must be a non-empty string")
    findings = audit.get("findings")
    if not isinstance(findings, list):
        raise InputError("discover audit findings must be an array")
    gate = audit.get("gate_status", "unknown")
    high = sum(
        1 for item in findings if isinstance(item, dict) and item.get("confidence") == "high"
    )

    reasons: list[str] = []
    decision = "ship"

    if producer in _HOLD_PRODUCERS and gate == "fail":
        decision = "hold"
        reasons.append("SkillEvaluator tier-1 gate failed on packaged skills")
    elif gate == "fail":
        decision = "hold"
        reasons.append(f"discover gate_status=fail ({producer})")
    elif high >= 2:
        decision = "abstain_review"
        reasons.append(f"{high} high-confidence discover findings require review")
    elif producer == "tracebench.autofa-discover-import" and findings:
        decision = "abstain_review"
        reasons.append("AutoFA-shaped failure cards present; review before ship")

    return DiscoverShipReceipt(
        decision=decision,
        passed=decision == "ship",
        reasons=reasons,
        high_confidence_findings=high,
    )