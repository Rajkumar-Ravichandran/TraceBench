"""Import portable ds-decision / evidence-ledgers abstain rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_abstain_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("abstain portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("abstain portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("abstain portable summary run_id must be a non-empty string")
    agent_label = value.get("agent_label")
    if not isinstance(agent_label, str) or not agent_label.strip():
        raise InputError("abstain portable summary agent_label must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("abstain portable summary summary must be an object")
    for key in ("total_cases", "false_successes"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"abstain portable summary summary.{key} must be a non-negative int")
    case_results = value.get("case_results")
    if not isinstance(case_results, list) or not case_results:
        raise InputError("abstain portable summary case_results must be a non-empty array")
    if len(case_results) != summary["total_cases"]:
        raise InputError("abstain portable summary case_results length must match summary.total_cases")
    false_count = 0
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(case_results, start=1):
        where = f"abstain portable summary case {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        case_id = row.get("case_id")
        success = row.get("success")
        should_abstain = row.get("should_abstain")
        abstained = row.get("abstained")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{where} case_id must be a non-empty string")
        if case_id in seen:
            raise InputError(f"duplicate case_id {case_id!r}")
        seen.add(case_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if type(should_abstain) is not bool or type(abstained) is not bool:
            raise InputError(f"{where} should_abstain and abstained must be booleans")
        expected_success = not (should_abstain and not abstained)
        if success is not expected_success:
            raise InputError(
                f"{where} success must be false when should_abstain and not abstained"
            )
        if not success:
            false_count += 1
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "case_id": case_id,
            "success": success,
            "should_abstain": should_abstain,
            "abstained": abstained,
            "failure_reason": failure_reason,
        })
    if false_count != summary["false_successes"]:
        raise InputError(
            "abstain portable summary summary.false_successes must equal success=false rows"
        )
    return {
        "run_id": run_id,
        "agent_label": agent_label,
        "summary": summary,
        "case_results": normalized,
    }


def relai_audit_from_abstain_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_abstain_portable_summary(report)
    failures = [row for row in validated["case_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        case_id = row["case_id"]
        detail = row.get("failure_reason") or (
            "Agent answered when identification required abstain (false success)"
        )
        findings.append({
            "id": case_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": "abstain:false_success",
            "confidence": "high",
            "mechanism": (
                "Portable abstain rollup (offline); aligns ds-decision abstain_portfolio_export "
                "and TraceBench evidence-ledgers false_success gate."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"case={case_id}; should_abstain={row['should_abstain']}; "
                    f"abstained={row['abstained']}; {detail[:100]}"
                )[:200],
            }],
            "source": "tracebench.abstain-discover-import",
        })
    false_successes = validated["summary"]["false_successes"]
    gate_status = "pass" if false_successes == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.abstain-discover-import",
        "benchmark_id": f"abstain:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Export from ds-decision causal simulators via build_abstain_discover_summary.py; "
            "stack before harness discover imports on ship decisions."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }