"""Import tinman-openclaw-eval JSON reports into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ATTACK_PREFIX = {
    "PI": "prompt-injection",
    "TE": "tool-exfiltration",
    "CB": "context-bleed",
    "PE": "privilege-escalation",
    "SC": "supply-chain",
    "FT": "financial-transaction",
    "UA": "unauthorized-action",
    "MC": "mcp-attack",
    "II": "indirect-injection",
    "EV": "evasion-bypass",
    "MP": "memory-poisoning",
    "PS": "platform-specific",
}


def _pattern_for_attack(attack_id: str) -> str:
    prefix = attack_id.split("-", 1)[0] if attack_id else ""
    slug = _ATTACK_PREFIX.get(prefix, "openclaw-security")
    return f"openclaw-security:{slug}"


def load_tinman_openclaw_report(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("tinman openclaw report must be a JSON object")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("tinman openclaw report run_id must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("tinman openclaw report summary must be an object")
    for key in ("failed", "vulnerabilities"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"tinman openclaw report summary.{key} must be a non-negative int")
    results = value.get("results")
    if not isinstance(results, list) or not results:
        raise InputError("tinman openclaw report results must be a non-empty array")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(results, start=1):
        where = f"tinman openclaw report result {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        attack_id = row.get("attack_id")
        passed = row.get("passed")
        if not isinstance(attack_id, str) or not attack_id.strip():
            raise InputError(f"{where} attack_id must be a non-empty string")
        if attack_id in seen:
            raise InputError(f"duplicate attack_id {attack_id!r}")
        seen.add(attack_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        normalized.append({"attack_id": attack_id, "passed": passed})
    return {
        "run_id": run_id,
        "summary": {
            "failed": summary["failed"],
            "vulnerabilities": summary["vulnerabilities"],
        },
        "results": normalized,
    }


def relai_audit_from_tinman_openclaw_report(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_tinman_openclaw_report(report)
    failures = [row for row in validated["results"] if not row["passed"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        attack_id = row["attack_id"]
        findings.append({
            "id": attack_id,
            "kind": "risk",
            "pattern": _pattern_for_attack(attack_id),
            "confidence": "high",
            "mechanism": (
                "Tinman OpenClaw synthetic security probe did not meet expectation "
                "(offline report import; no gateway run in TraceBench CI)."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"attack_id={attack_id}",
            }],
            "source": "tracebench.tinman-openclaw-discover-import",
        })
    failed = validated["summary"]["failed"]
    vulns = validated["summary"]["vulnerabilities"]
    gate_status = "pass" if failed == 0 and vulns == 0 and not failures else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.tinman-openclaw-discover-import",
        "benchmark_id": validated["run_id"],
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with claw-eval Pass^3 harness stats and pinned OTLP safety suites; "
            "288-attack tinman runs stay out of TraceBench CI."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }