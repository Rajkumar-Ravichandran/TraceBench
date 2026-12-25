"""Import portable Guidance template rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_GUIDANCE_SCHEMA = "guidance.template_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "branch_shortfall",
    "budget_overrun",
    "divergence_ceiling",
    "inconclusive",
})


def load_guidance_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("guidance portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("guidance portable summary schema_version must be 1")
    report_schema = value.get("guidance_schema", _GUIDANCE_SCHEMA)
    if report_schema != _GUIDANCE_SCHEMA:
        raise InputError(
            f"guidance portable summary guidance_schema must be {_GUIDANCE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    template_id = value.get("template_id")
    model_id = value.get("model_id")
    constraint_profile = value.get("constraint_profile")
    for label, field in (
        ("run_id", run_id),
        ("template_id", template_id),
        ("model_id", model_id),
        ("constraint_profile", constraint_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"guidance portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("guidance portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("guidance portable summary summary.gate_verdict must be pass or fail")
    max_interleave_branches = summary.get("max_interleave_branches", 2)
    if type(max_interleave_branches) is not int or max_interleave_branches < 0:
        raise InputError(
            "guidance portable summary summary.max_interleave_branches must be a non-negative int"
        )
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"guidance portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("guidance portable summary step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "guidance portable summary step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"guidance portable summary step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        branches_required = row.get("branches_required")
        branches_taken = row.get("branches_taken")
        token_budget = row.get("token_budget")
        token_used = row.get("token_used")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(branches_required) is not int or branches_required < 1:
            raise InputError(f"{where} branches_required must be a positive int")
        if type(branches_taken) is not int or branches_taken < 0:
            raise InputError(f"{where} branches_taken must be a non-negative int")
        if type(token_budget) is not int or token_budget < 1:
            raise InputError(f"{where} token_budget must be a positive int")
        if type(token_used) is not int or token_used < 0:
            raise InputError(f"{where} token_used must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            branches_taken == branches_required
            and token_used <= token_budget
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Guidance template-step contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "branch_shortfall" and branches_taken >= branches_required:
                raise InputError(
                    f"{where} branch_shortfall requires branches_taken < branches_required"
                )
            if gap_verdict == "budget_overrun" and not (
                branches_taken == branches_required and token_used > token_budget
            ):
                raise InputError(
                    f"{where} budget_overrun requires full branch coverage with "
                    "token_used above token_budget"
                )
            excess = branches_taken - branches_required
            if gap_verdict == "divergence_ceiling" and not (
                branches_taken > branches_required
                and excess > max_interleave_branches
                and token_used <= token_budget
            ):
                raise InputError(
                    f"{where} divergence_ceiling requires interleave branches above "
                    "max_interleave_branches with token budget intact"
                )
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "branches_required": branches_required,
            "branches_taken": branches_taken,
            "token_budget": token_budget,
            "token_used": token_used,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError(
            "guidance portable summary steps_passed must match passed template-step rows"
        )
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "guidance portable summary coverage_shortfall_count must equal failed steps"
        )
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "guidance portable summary gate_verdict pass requires every template step covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("guidance portable summary gate_verdict fail requires template-step gaps")
    return {
        "run_id": run_id.strip(),
        "template_id": template_id.strip(),
        "model_id": model_id.strip(),
        "constraint_profile": constraint_profile.strip(),
        "guidance_schema": _GUIDANCE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_interleave_branches": max_interleave_branches,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "step_results": steps,
    }


def relai_audit_from_guidance_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_guidance_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_interleave = validated["summary"]["max_interleave_branches"]
    for row in validated["step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"guidance_{key}"[:80],
            "kind": "risk",
            "pattern": f"guidance:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable guidance.template_rollup/v1 from guidance-ai/guidance "
                "constrained interleaved generation distill; "
                "no live Guidance engine traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "template_step_gap",
                "redacted_text": (
                    f"template={validated['template_id']}; model={validated['model_id']}; "
                    f"profile={validated['constraint_profile'][:24]}; "
                    f"branches={row['branches_taken']}/{row['branches_required']}; "
                    f"tokens={row['token_used']}/{row['token_budget']}; "
                    f"interleave_ceiling={max_interleave}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.guidance-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"guidance portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.guidance-discover-import",
        "benchmark_id": (
            f"guidance:{validated['template_id']}:{validated['model_id']}:"
            f"{validated['constraint_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Guidance per-template-step constraint coverage before ship; "
            "each template step needs full branch coverage and token budget — "
            "not vLLM PagedAttention scheduler slots, SGLang serving-batch rows, "
            "or Outlines FSM guide-step violations."
        ),
        "findings": findings,
    }