"""Import portable Skyvern workflow rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SKYVERN_SCHEMA = "skyvern.workflow_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "step_success_shortfall",
    "block_rate_spike",
    "workflow_duration_ceiling",
    "inconclusive",
})


def _step_success_rate_milli(attempts_succeeded: int, attempts_budget: int) -> int:
    return (attempts_succeeded * 1000) // attempts_budget


def load_skyvern_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("skyvern portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("skyvern portable summary schema_version must be 1")
    report_schema = value.get("skyvern_schema", _SKYVERN_SCHEMA)
    if report_schema != _SKYVERN_SCHEMA:
        raise InputError(
            f"skyvern portable summary skyvern_schema must be {_SKYVERN_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    workflow_id = value.get("workflow_id")
    runtime_profile = value.get("runtime_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("workflow_id", workflow_id),
        ("runtime_profile", runtime_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"skyvern portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("skyvern portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("skyvern portable summary summary.gate_verdict must be pass or fail")
    workflow_duration_ms = summary.get("workflow_duration_ms")
    workflow_duration_ceiling_ms = summary.get("workflow_duration_ceiling_ms")
    if type(workflow_duration_ms) is not int or workflow_duration_ms < 0:
        raise InputError("skyvern portable summary summary.workflow_duration_ms must be a non-negative int")
    if type(workflow_duration_ceiling_ms) is not int or workflow_duration_ceiling_ms < 1:
        raise InputError(
            "skyvern portable summary summary.workflow_duration_ceiling_ms must be a positive int"
        )
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"skyvern portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("workflow_step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("skyvern portable summary workflow_step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "skyvern portable summary workflow_step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"skyvern portable summary workflow_step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        attempts_budget = row.get("attempts_budget")
        attempts_succeeded = row.get("attempts_succeeded")
        step_success_budget_milli = row.get("step_success_budget_milli")
        block_budget = row.get("block_budget")
        block_events = row.get("block_events")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(attempts_budget) is not int or attempts_budget < 1:
            raise InputError(f"{where} attempts_budget must be a positive int")
        if type(attempts_succeeded) is not int or attempts_succeeded < 0:
            raise InputError(f"{where} attempts_succeeded must be a non-negative int")
        if attempts_succeeded > attempts_budget:
            raise InputError(f"{where} attempts_succeeded cannot exceed attempts_budget")
        if type(step_success_budget_milli) is not int or not 1 <= step_success_budget_milli <= 1000:
            raise InputError(f"{where} step_success_budget_milli must be 1..1000")
        if type(block_budget) is not int or block_budget < 0:
            raise InputError(f"{where} block_budget must be a non-negative int")
        if type(block_events) is not int or block_events < 0:
            raise InputError(f"{where} block_events must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        rate_milli = _step_success_rate_milli(attempts_succeeded, attempts_budget)
        should_pass = (
            rate_milli >= step_success_budget_milli and block_events <= block_budget
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Skyvern workflow-step execution contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if gap_verdict == "workflow_duration_ceiling":
                raise InputError(
                    f"{where} workflow_duration_ceiling is a workflow-level gap, not per-step"
                )
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_success_shortfall" and rate_milli >= step_success_budget_milli:
                raise InputError(
                    f"{where} step_success_shortfall requires success rate below budget"
                )
            if gap_verdict == "block_rate_spike" and block_events <= block_budget:
                raise InputError(f"{where} block_rate_spike requires block_events above block_budget")
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "attempts_budget": attempts_budget,
            "attempts_succeeded": attempts_succeeded,
            "step_success_budget_milli": step_success_budget_milli,
            "block_budget": block_budget,
            "block_events": block_events,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError("skyvern portable summary steps_passed must match passed workflow-step rows")
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError("skyvern portable summary coverage_shortfall_count must equal failed steps")
    duration_exceeded = workflow_duration_ms > workflow_duration_ceiling_ms
    should_fail = steps_passed != step_count or duration_exceeded
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("skyvern portable summary gate_verdict pass requires full workflow coverage")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("skyvern portable summary gate_verdict fail requires workflow gaps")
    return {
        "run_id": run_id.strip(),
        "workflow_id": workflow_id.strip(),
        "runtime_profile": runtime_profile.strip(),
        "model_profile": model_profile.strip(),
        "skyvern_schema": _SKYVERN_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "workflow_duration_ms": workflow_duration_ms,
            "workflow_duration_ceiling_ms": workflow_duration_ceiling_ms,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "workflow_step_results": steps,
    }


def relai_audit_from_skyvern_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_skyvern_portable_summary(report)
    findings: list[dict[str, Any]] = []
    summary = validated["summary"]
    duration_ms = summary["workflow_duration_ms"]
    duration_ceil = summary["workflow_duration_ceiling_ms"]
    if duration_ms > duration_ceil:
        findings.append({
            "id": "skyvern_workflow_duration",
            "kind": "risk",
            "pattern": "skyvern:workflow_duration_ceiling:workflow",
            "confidence": "high",
            "mechanism": (
                "Portable skyvern.workflow_rollup/v1 from Skyvern workflow run distill; "
                "no live Skyvern browser traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "workflow_duration_gap",
                "redacted_text": (
                    f"workflow={validated['workflow_id']}; runtime={validated['runtime_profile']}; "
                    f"model={validated['model_profile']}; "
                    f"duration_ms={duration_ms}/{duration_ceil}; "
                    "Workflow run exceeded duration ceiling before ship gate."
                )[:200],
            }],
            "source": "tracebench.skyvern-discover-import",
        })
    for row in validated["workflow_step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        rate = _step_success_rate_milli(row["attempts_succeeded"], row["attempts_budget"])
        findings.append({
            "id": f"skyvern_{key}"[:80],
            "kind": "risk",
            "pattern": f"skyvern:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable skyvern.workflow_rollup/v1 from Skyvern workflow run distill; "
                "no live Skyvern browser traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "workflow_step_gap",
                "redacted_text": (
                    f"workflow={validated['workflow_id']}; runtime={validated['runtime_profile']}; "
                    f"model={validated['model_profile']}; "
                    f"success_rate_milli={rate}/{row['step_success_budget_milli']}; "
                    f"blocks={row['block_events']}/{row['block_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.skyvern-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"skyvern portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.skyvern-discover-import",
        "benchmark_id": (
            f"skyvern:{validated['workflow_id']}:{validated['runtime_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Skyvern per-workflow-step success rate and captcha/block budget before ship; "
            "workflow run duration must stay under ceiling — not Mastra branch checks or "
            "Bee handoff budgets if distinct."
        ),
        "findings": findings,
    }