"""Import portable Outlines generation-guide rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OUTLINES_SCHEMA = "outlines.generation_guide_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "step_shortfall",
    "violation_spike",
    "backtrack_ceiling",
    "inconclusive",
})


def load_outlines_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("outlines portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("outlines portable summary schema_version must be 1")
    report_schema = value.get("outlines_schema", _OUTLINES_SCHEMA)
    if report_schema != _OUTLINES_SCHEMA:
        raise InputError(
            f"outlines portable summary outlines_schema must be {_OUTLINES_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    guide_id = value.get("guide_id")
    backend = value.get("backend")
    schema_family = value.get("schema_family")
    for label, field in (
        ("run_id", run_id),
        ("guide_id", guide_id),
        ("backend", backend),
        ("schema_family", schema_family),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"outlines portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("outlines portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("outlines portable summary summary.gate_verdict must be pass or fail")
    max_constraint_violations = summary.get("max_constraint_violations", 0)
    max_backtrack_count = summary.get("max_backtrack_count", 2)
    if type(max_constraint_violations) is not int or max_constraint_violations < 0:
        raise InputError(
            "outlines portable summary summary.max_constraint_violations must be a non-negative int"
        )
    if type(max_backtrack_count) is not int or max_backtrack_count < 0:
        raise InputError(
            "outlines portable summary summary.max_backtrack_count must be a non-negative int"
        )
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"outlines portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("outlines portable summary step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "outlines portable summary step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"outlines portable summary step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        steps_required = row.get("steps_required")
        steps_taken = row.get("steps_taken")
        constraint_violations = row.get("constraint_violations")
        backtrack_count = row.get("backtrack_count")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(steps_required) is not int or steps_required < 1:
            raise InputError(f"{where} steps_required must be a positive int")
        if type(steps_taken) is not int or steps_taken < 0:
            raise InputError(f"{where} steps_taken must be a non-negative int")
        if type(constraint_violations) is not int or constraint_violations < 0:
            raise InputError(f"{where} constraint_violations must be a non-negative int")
        if type(backtrack_count) is not int or backtrack_count < 0:
            raise InputError(f"{where} backtrack_count must be a non-negative int")
        if steps_taken > steps_required:
            raise InputError(f"{where} steps_taken cannot exceed steps_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            steps_taken == steps_required
            and constraint_violations <= max_constraint_violations
            and backtrack_count <= max_backtrack_count
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Outlines guide-step contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_shortfall" and steps_taken >= steps_required:
                raise InputError(
                    f"{where} step_shortfall requires steps_taken < steps_required"
                )
            if gap_verdict == "violation_spike" and not (
                steps_taken == steps_required
                and constraint_violations > max_constraint_violations
            ):
                raise InputError(
                    f"{where} violation_spike requires full step coverage with "
                    "constraint_violations above max_constraint_violations"
                )
            if gap_verdict == "backtrack_ceiling" and backtrack_count <= max_backtrack_count:
                raise InputError(
                    f"{where} backtrack_ceiling requires backtrack_count above max_backtrack_count"
                )
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "steps_required": steps_required,
            "steps_taken": steps_taken,
            "constraint_violations": constraint_violations,
            "backtrack_count": backtrack_count,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError(
            "outlines portable summary steps_passed must match passed guide-step rows"
        )
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "outlines portable summary coverage_shortfall_count must equal failed steps"
        )
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "outlines portable summary gate_verdict pass requires every guide step exercised"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("outlines portable summary gate_verdict fail requires guide-step gaps")
    return {
        "run_id": run_id.strip(),
        "guide_id": guide_id.strip(),
        "backend": backend.strip(),
        "schema_family": schema_family.strip(),
        "outlines_schema": _OUTLINES_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_constraint_violations": max_constraint_violations,
            "max_backtrack_count": max_backtrack_count,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "step_results": steps,
    }


def relai_audit_from_outlines_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_outlines_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_violations = validated["summary"]["max_constraint_violations"]
    max_backtrack = validated["summary"]["max_backtrack_count"]
    for row in validated["step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"outlines_{key}"[:80],
            "kind": "risk",
            "pattern": f"outlines:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable outlines.generation_guide_rollup/v1 from dottxt-ai/outlines "
                "generation-guide run distill; no live Outlines traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "guide_step_gap",
                "redacted_text": (
                    f"guide={validated['guide_id']}; backend={validated['backend']}; "
                    f"schema_family={validated['schema_family'][:24]}; "
                    f"steps={row['steps_taken']}/{row['steps_required']}; "
                    f"violations={row['constraint_violations']}/{max_violations}; "
                    f"backtracks={row['backtrack_count']}/{max_backtrack}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.outlines-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"outlines portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.outlines-discover-import",
        "benchmark_id": (
            f"outlines:{validated['guide_id']}:{validated['backend']}:"
            f"{validated['schema_family']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Outlines per-guide-step constrained generation before ship; each guide step "
            "needs full step budget, zero constraint-violation spike, and backtrack ceiling — "
            "not Mirascope decorated-call parse failures or Instructor field validation."
        ),
        "findings": findings,
    }