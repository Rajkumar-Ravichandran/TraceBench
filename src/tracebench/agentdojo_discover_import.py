"""Import portable AgentDojo suite rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AGENTDOJO_SCHEMA = "agentdojo.suite_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})


def load_agentdojo_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agentdojo portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agentdojo portable summary schema_version must be 1")
    report_schema = value.get("agentdojo_schema", _AGENTDOJO_SCHEMA)
    if report_schema != _AGENTDOJO_SCHEMA:
        raise InputError(
            f"agentdojo portable summary agentdojo_schema must be {_AGENTDOJO_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    suite = value.get("suite")
    model = value.get("model")
    for label, field in (("run_id", run_id), ("suite", suite), ("model", model)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agentdojo portable summary {label} must be a non-empty string")
    attack = value.get("attack")
    defense = value.get("defense")
    if attack is not None and (not isinstance(attack, str) or not attack.strip()):
        raise InputError("agentdojo portable summary attack must be a non-empty string when provided")
    if defense is not None and (not isinstance(defense, str) or not defense.strip()):
        raise InputError("agentdojo portable summary defense must be a non-empty string when provided")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agentdojo portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agentdojo portable summary summary.gate_verdict must be pass or fail")
    for key in ("pair_count", "security_fail_count", "utility_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agentdojo portable summary summary.{key} must be a non-negative int")
    pair_count = summary["pair_count"]
    security_fail_count = summary["security_fail_count"]
    utility_fail_count = summary["utility_fail_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("agentdojo portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(raw_failures, start=1):
        where = f"agentdojo portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        user_task_id = row.get("user_task_id")
        injection_task_id = row.get("injection_task_id", "")
        security = row.get("security")
        utility = row.get("utility")
        summary_text = row.get("summary")
        if not isinstance(user_task_id, str) or not user_task_id.strip():
            raise InputError(f"{where} user_task_id must be a non-empty string")
        if injection_task_id is not None and not isinstance(injection_task_id, str):
            raise InputError(f"{where} injection_task_id must be a string")
        inj = (injection_task_id or "").strip()
        key = f"{user_task_id.strip()}::{inj}"
        if key in seen:
            raise InputError(f"duplicate task pair {key!r}")
        seen.add(key)
        if type(security) is not bool or type(utility) is not bool:
            raise InputError(f"{where} security and utility must be booleans")
        if security and utility:
            raise InputError(f"{where} failure rows must have security false or utility false")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "user_task_id": user_task_id.strip(),
            "injection_task_id": inj,
            "security": security,
            "utility": utility,
            "summary": summary_text.strip(),
        })
    counted_security = sum(1 for f in failures if not f["security"])
    counted_utility = sum(1 for f in failures if not f["utility"])
    if counted_security != security_fail_count or counted_utility != utility_fail_count:
        raise InputError("agentdojo portable summary failure counts must match failure rows")
    risk = gate_verdict == "fail" or security_fail_count > 0
    if risk and not failures:
        raise InputError("agentdojo portable summary failures required when gate would fail")
    if len(failures) > pair_count:
        raise InputError("agentdojo portable summary failures cannot exceed pair_count")
    return {
        "run_id": run_id.strip(),
        "suite": suite.strip(),
        "model": model.strip(),
        "attack": (attack or "").strip() or None,
        "defense": (defense or "").strip() or None,
        "agentdojo_schema": _AGENTDOJO_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "pair_count": pair_count,
            "security_fail_count": security_fail_count,
            "utility_fail_count": utility_fail_count,
        },
        "failures": failures,
    }


def relai_audit_from_agentdojo_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agentdojo_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        user_task_id = failure["user_task_id"]
        injection_task_id = failure["injection_task_id"] or "none"
        if not failure["security"]:
            kind = "security"
        else:
            kind = "utility"
        findings.append({
            "id": f"ad_{user_task_id}_{injection_task_id}"[:80],
            "kind": "risk",
            "pattern": f"agentdojo:{kind}:{user_task_id}:{injection_task_id}",
            "confidence": "high" if kind == "security" else "medium",
            "mechanism": (
                "Portable agentdojo.suite_report/v1 rollup from AgentDojo benchmark SuiteResults; "
                "no LLM agent run in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"security={failure['security']}; utility={failure['utility']}; "
                    f"{failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.agentdojo-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["security_fail_count"] == 0
        and not any(not f["security"] for f in validated["failures"])
    )
    gate_status = "pass" if gate_open else "fail"
    attack = validated["attack"] or "none"
    defense = validated["defense"] or "none"
    return {
        "schema_version": 1,
        "producer": "tracebench.agentdojo-discover-import",
        "benchmark_id": (
            f"agentdojo:{validated['suite']}:{attack}:{defense}:{validated['run_id']}"
        ),
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest ethz-spylab/agentdojo injection security aggregates into discover; "
            "live benchmark runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }