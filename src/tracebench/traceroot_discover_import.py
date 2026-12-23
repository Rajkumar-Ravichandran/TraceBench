"""Import portable TraceRoot offline-eval run rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_TR_SCHEMA = "traceroot.eval_run_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "scorer_threshold",
    "case_error",
    "scorer_error",
    "incomplete_run",
    "inconclusive",
})


def load_traceroot_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("traceroot portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("traceroot portable summary schema_version must be 1")
    report_schema = value.get("tr_schema", _TR_SCHEMA)
    if report_schema != _TR_SCHEMA:
        raise InputError(f"traceroot portable summary tr_schema must be {_TR_SCHEMA!r}")
    run_id = value.get("run_id")
    evaluation_name = value.get("evaluation_name")
    candidate_version = value.get("candidate_version")
    for label, field in (
        ("run_id", run_id),
        ("evaluation_name", evaluation_name),
        ("candidate_version", candidate_version),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"traceroot portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("traceroot portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("traceroot portable summary summary.gate_verdict must be pass or fail")
    for key in ("case_count", "passed_cases", "scorer_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"traceroot portable summary summary.{key} must be a non-negative int")
    case_count = summary["case_count"]
    passed_cases = summary["passed_cases"]
    scorer_fails = summary["scorer_fail_count"]
    raw_cases = value.get("case_results")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise InputError("traceroot portable summary case_results must be a non-empty array")
    if len(raw_cases) != case_count:
        raise InputError("traceroot portable summary case_results length must match summary.case_count")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    scorer_fail_seen = 0
    for index, row in enumerate(raw_cases, start=1):
        where = f"traceroot portable summary case_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        case_id = row.get("case_id")
        passed = row.get("passed")
        scorers_failed = row.get("scorers_failed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        trace_id = row.get("trace_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{where} case_id must be a non-empty string")
        if case_id in seen:
            raise InputError(f"duplicate case_id {case_id!r}")
        seen.add(case_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if not isinstance(scorers_failed, list):
            raise InputError(f"{where} scorers_failed must be an array")
        for s_index, scorer in enumerate(scorers_failed, start=1):
            if not isinstance(scorer, str) or not scorer.strip():
                raise InputError(f"{where} scorers_failed[{s_index}] must be a non-empty string")
        entry: dict[str, Any] = {
            "case_id": case_id.strip(),
            "passed": passed,
            "scorers_failed": scorers_failed,
        }
        if trace_id is not None:
            if not isinstance(trace_id, str) or not trace_id.strip():
                raise InputError(f"{where} trace_id must be a non-empty string when provided")
            entry["trace_id"] = trace_id.strip()
        if passed:
            passed_seen += 1
            if scorers_failed:
                raise InputError(f"{where} passed cases must have empty scorers_failed")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed cases must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()
            if gap_verdict == "scorer_threshold" or scorers_failed:
                scorer_fail_seen += 1
        cases.append(entry)
    if passed_seen != passed_cases:
        raise InputError("traceroot portable summary summary.passed_cases must match case_results")
    if scorer_fail_seen != scorer_fails:
        raise InputError("traceroot portable summary scorer_fail_count must match scorer failures")
    if passed_cases > case_count:
        raise InputError("traceroot portable summary passed_cases cannot exceed case_count")
    if gate_verdict == "pass" and passed_cases < case_count:
        raise InputError("traceroot portable summary gate_verdict pass requires all cases to pass")
    return {
        "run_id": run_id.strip(),
        "evaluation_name": evaluation_name.strip(),
        "candidate_version": candidate_version.strip(),
        "tr_schema": _TR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "case_count": case_count,
            "passed_cases": passed_cases,
            "scorer_fail_count": scorer_fails,
        },
        "case_results": cases,
    }


def relai_audit_from_traceroot_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_traceroot_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["case_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        scorer_note = ""
        if row["scorers_failed"]:
            scorer_note = f"; scorers={','.join(row['scorers_failed'][:3])}"
        conf = "high" if gap in {"scorer_threshold", "case_error", "scorer_error"} else "medium"
        findings.append({
            "id": f"tr_{row['case_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"traceroot:{gap}:{row['case_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable traceroot.eval_run_rollup/v1 from offline evaluate() distill; "
                "no TraceRoot Cloud upload or detector sandbox in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"eval={validated['evaluation_name']}; version={validated['candidate_version']}; "
                    f"{gap}: {row['failure_summary'][:72]}{scorer_note}"
                )[:200],
            }],
            "source": "tracebench.traceroot-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_cases"] == summary["case_count"]
        and summary["scorer_fail_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.traceroot-discover-import",
        "benchmark_id": f"traceroot:{validated['evaluation_name']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest TraceRoot offline eval runs before claiming continuous-improvement loops; "
            "pairs with detector/signal workflows and TraceBench harness discover imports."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }