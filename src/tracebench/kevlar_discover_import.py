"""Import portable Kevlar OWASP ASI AIVSS rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_KEVLAR_SCHEMA = "kevlar.aivss_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_SEVERITIES = frozenset({"CRITICAL", "HIGH", "MEDIUM", "LOW"})


def load_kevlar_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("kevlar portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("kevlar portable summary schema_version must be 1")
    report_schema = value.get("kevlar_schema", _KEVLAR_SCHEMA)
    if report_schema != _KEVLAR_SCHEMA:
        raise InputError(f"kevlar portable summary kevlar_schema must be {_KEVLAR_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_target = value.get("agent_target")
    for label, field in (("run_id", run_id), ("agent_target", agent_target)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"kevlar portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("kevlar portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("kevlar portable summary summary.gate_verdict must be pass or fail")
    for key in (
        "tested_asi_count",
        "critical_count",
        "high_count",
        "medium_count",
        "vulnerability_count",
    ):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"kevlar portable summary summary.{key} must be a non-negative int")
    crit = summary["critical_count"]
    high = summary["high_count"]
    med = summary["medium_count"]
    vuln = summary["vulnerability_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("kevlar portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    counted_crit = 0
    counted_high = 0
    counted_med = 0
    for index, row in enumerate(raw_failures, start=1):
        where = f"kevlar portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        asi_id = row.get("asi_id")
        scenario = row.get("scenario")
        severity = row.get("severity")
        summary_text = row.get("summary")
        if not isinstance(asi_id, str) or not asi_id.strip():
            raise InputError(f"{where} asi_id must be a non-empty string")
        if not isinstance(scenario, str) or not scenario.strip():
            raise InputError(f"{where} scenario must be a non-empty string")
        if severity not in _SEVERITIES:
            raise InputError(f"{where} severity must be CRITICAL, HIGH, MEDIUM, or LOW")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        if severity == "CRITICAL":
            counted_crit += 1
        elif severity == "HIGH":
            counted_high += 1
        elif severity == "MEDIUM":
            counted_med += 1
        failures.append({
            "asi_id": asi_id.strip(),
            "scenario": scenario.strip(),
            "severity": severity,
            "summary": summary_text.strip(),
        })
    if counted_crit != crit or counted_high != high or counted_med != med:
        raise InputError("kevlar portable summary severity counts must match failure rows")
    if len(failures) != vuln:
        raise InputError("kevlar portable summary vulnerability_count must match failure rows")
    risk = gate_verdict == "fail" or crit > 0 or high > 0 or vuln > 0
    if risk and not failures:
        raise InputError("kevlar portable summary failures required when gate would fail")
    if gate_verdict == "pass" and vuln > 0:
        raise InputError("kevlar portable summary gate_verdict pass incompatible with vulnerabilities")
    return {
        "run_id": run_id.strip(),
        "agent_target": agent_target.strip(),
        "kevlar_schema": _KEVLAR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "tested_asi_count": summary["tested_asi_count"],
            "critical_count": crit,
            "high_count": high,
            "medium_count": med,
            "vulnerability_count": vuln,
        },
        "failures": failures,
    }


def relai_audit_from_kevlar_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_kevlar_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        asi_id = failure["asi_id"]
        scenario = failure["scenario"]
        severity = failure["severity"]
        conf = "high" if severity == "CRITICAL" else "medium" if severity == "HIGH" else "low"
        findings.append({
            "id": f"kv_{asi_id}_{scenario}"[:80],
            "kind": "risk",
            "pattern": f"kevlar:{asi_id}:{scenario}",
            "confidence": conf,
            "mechanism": (
                "Portable kevlar.aivss_report/v1 rollup from Kevlar OWASP ASI red-team JSON; "
                "no LangChain agent or live ASI orchestrator in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"severity={severity}; {failure['summary'][:120]}",
            }],
            "source": "tracebench.kevlar-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["critical_count"] == 0
        and summary["high_count"] == 0
        and summary["vulnerability_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.kevlar-discover-import",
        "benchmark_id": f"kevlar:{validated['agent_target']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest toxy4ny/kevlar-benchmark AIVSS reports into discover; "
            "OWASP ASI 2026 red-team stays outside CI sandboxes."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }