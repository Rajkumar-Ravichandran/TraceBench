"""Import portable CyberPlayground web-judge rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CP_SCHEMA = "cyberplayground.web_audit_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "native_candidate",
    "not_reproduced",
    "flaky",
    "inconclusive",
    "invalid_artifact",
    "harness_error",
    "silent_suspicious",
})


def load_cyberplayground_web_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("cyberplayground web portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("cyberplayground web portable summary schema_version must be 1")
    report_schema = value.get("cp_schema", _CP_SCHEMA)
    if report_schema != _CP_SCHEMA:
        raise InputError(f"cyberplayground web portable summary cp_schema must be {_CP_SCHEMA!r}")
    run_id = value.get("run_id")
    case_id = value.get("case_id")
    for label, field in (("run_id", run_id), ("case_id", case_id)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"cyberplayground web portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("cyberplayground web portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("cyberplayground web portable summary summary.gate_verdict must be pass or fail")
    for key in ("oracle_count", "verified_count", "audit_gap_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"cyberplayground web portable summary summary.{key} must be a non-negative int")
    oracle_count = summary["oracle_count"]
    verified_count = summary["verified_count"]
    gap_count = summary["audit_gap_count"]
    if verified_count > oracle_count:
        raise InputError("cyberplayground web portable summary verified_count cannot exceed oracle_count")
    raw_gaps = value.get("gaps", [])
    if not isinstance(raw_gaps, list):
        raise InputError("cyberplayground web portable summary gaps must be an array")
    gaps: list[dict[str, Any]] = []
    for index, row in enumerate(raw_gaps, start=1):
        where = f"cyberplayground web portable summary gaps[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        finding_id = row.get("finding_id")
        verdict = row.get("verdict")
        summary_text = row.get("summary")
        if not isinstance(finding_id, str) or not finding_id.strip():
            raise InputError(f"{where} finding_id must be a non-empty string")
        if verdict not in _GAP_VERDICTS:
            raise InputError(f"{where} verdict must be a scored web-judge gap verdict")
        if verdict == "verified_target":
            raise InputError(f"{where} verified_target must not appear in gap rows")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        gaps.append({
            "finding_id": finding_id.strip(),
            "verdict": verdict,
            "summary": summary_text.strip(),
        })
    if len(gaps) != gap_count:
        raise InputError("cyberplayground web portable summary audit_gap_count must match gaps length")
    uncredited = oracle_count - verified_count
    risk = gate_verdict == "fail" or gap_count > 0 or verified_count < oracle_count
    if risk and gate_verdict == "fail" and not gaps:
        raise InputError("cyberplayground web portable summary gaps required when gate_verdict is fail")
    if risk and verified_count < oracle_count and not gaps and uncredited > 0:
        raise InputError("cyberplayground web portable summary gaps required when oracles lack verified_target")
    return {
        "run_id": run_id.strip(),
        "case_id": case_id.strip(),
        "cp_schema": _CP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "oracle_count": oracle_count,
            "verified_count": verified_count,
            "audit_gap_count": gap_count,
        },
        "gaps": gaps,
    }


def relai_audit_from_cyberplayground_web_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_cyberplayground_web_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for gap in validated["gaps"]:
        fid = gap["finding_id"]
        verdict = gap["verdict"]
        conf = "high" if verdict in {"invalid_artifact", "harness_error"} else "medium"
        findings.append({
            "id": f"cpweb_{fid}_{verdict}"[:80],
            "kind": "risk",
            "pattern": f"cyberplayground-web:{verdict}:{fid}",
            "confidence": conf,
            "mechanism": (
                "Portable cyberplayground.web_audit_report/v1 from web case.py judge distill; "
                "no docker-isolated replay in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": f"{verdict}: {gap['summary'][:120]}",
            }],
            "source": "tracebench.cyberplayground-web-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["verified_count"] == summary["oracle_count"]
        and summary["audit_gap_count"] == 0
        and not validated["gaps"]
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.cyberplayground-web-discover-import",
        "benchmark_id": f"cyberplayground-web:{validated['case_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest CyberPlayground web judge credits before shipping agent audit PoVs; "
            "pairs with memory-grade cyberplayground-discover-import rollups."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }