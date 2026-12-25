"""Import portable OpenHands per-agent-iteration sandbox rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OH_SCHEMA = "openhands.iteration_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "action_shortfall",
    "sandbox_fail_spike",
    "iteration_ceiling",
    "inconclusive",
})


def load_openhands_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("openhands portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("openhands portable summary schema_version must be 1")
    report_schema = value.get("openhands_schema", _OH_SCHEMA)
    if report_schema != _OH_SCHEMA:
        raise InputError(f"openhands portable summary openhands_schema must be {_OH_SCHEMA!r}")
    run_id = value.get("run_id")
    sandbox_profile = value.get("sandbox_profile")
    model_profile = value.get("model_profile")
    repo_id = value.get("repo_id")
    for label, field in (
        ("run_id", run_id),
        ("sandbox_profile", sandbox_profile),
        ("model_profile", model_profile),
        ("repo_id", repo_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"openhands portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("openhands portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("openhands portable summary summary.gate_verdict must be pass or fail")
    actions_executed_ceiling = summary.get("actions_executed_ceiling")
    if type(actions_executed_ceiling) is not int or actions_executed_ceiling < 1:
        raise InputError(
            "openhands portable summary summary.actions_executed_ceiling must be a positive int"
        )
    for key in ("iteration_count", "iterations_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"openhands portable summary summary.{key} must be a non-negative int")
    iteration_count = summary["iteration_count"]
    iterations_passed = summary["iterations_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("iteration_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("openhands portable summary iteration_results must be a non-empty array")
    if len(raw_rows) != iteration_count:
        raise InputError(
            "openhands portable summary iteration_results length must match summary.iteration_count"
        )
    iterations: list[dict[str, Any]] = []
    seen: set[int] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"openhands portable summary iteration_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        iteration_index = row.get("iteration_index")
        actions_budget = row.get("actions_budget")
        actions_executed = row.get("actions_executed")
        sandbox_checks_budget = row.get("sandbox_checks_budget")
        sandbox_checks_passed = row.get("sandbox_checks_passed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if type(iteration_index) is not int or iteration_index < 0:
            raise InputError(f"{where} iteration_index must be a non-negative int")
        if iteration_index in seen:
            raise InputError(f"duplicate iteration_index {iteration_index!r}")
        seen.add(iteration_index)
        if type(actions_budget) is not int or actions_budget < 1:
            raise InputError(f"{where} actions_budget must be a positive int")
        if type(actions_executed) is not int or actions_executed < 0:
            raise InputError(f"{where} actions_executed must be a non-negative int")
        if type(sandbox_checks_budget) is not int or sandbox_checks_budget < 1:
            raise InputError(f"{where} sandbox_checks_budget must be a positive int")
        if type(sandbox_checks_passed) is not int or sandbox_checks_passed < 0:
            raise InputError(f"{where} sandbox_checks_passed must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            actions_executed >= actions_budget
            and sandbox_checks_passed >= sandbox_checks_budget
            and actions_executed <= actions_executed_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match OpenHands per-iteration sandbox contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed iterations must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "action_shortfall" and actions_executed >= actions_budget:
                raise InputError(f"{where} action_shortfall requires actions_executed below budget")
            if gap_verdict == "sandbox_fail_spike" and not (
                actions_executed >= actions_budget
                and sandbox_checks_passed < sandbox_checks_budget
            ):
                raise InputError(
                    f"{where} sandbox_fail_spike requires action budget met with "
                    "sandbox_checks_passed below budget"
                )
            if gap_verdict == "iteration_ceiling" and not (
                actions_executed > actions_executed_ceiling
                and sandbox_checks_passed >= sandbox_checks_budget
                and actions_executed >= actions_budget
            ):
                raise InputError(
                    f"{where} iteration_ceiling requires actions above ceiling with "
                    "action and sandbox budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "iteration_index": iteration_index,
            "actions_budget": actions_budget,
            "actions_executed": actions_executed,
            "sandbox_checks_budget": sandbox_checks_budget,
            "sandbox_checks_passed": sandbox_checks_passed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        iterations.append(entry)
    if passed_seen != iterations_passed:
        raise InputError(
            "openhands portable summary iterations_passed must match passed iteration rows"
        )
    expected_shortfall = iteration_count - iterations_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "openhands portable summary coverage_shortfall_count must equal failed iterations"
        )
    should_fail = iterations_passed != iteration_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "openhands portable summary gate_verdict pass requires every agent iteration covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("openhands portable summary gate_verdict fail requires iteration gaps")
    return {
        "run_id": run_id.strip(),
        "sandbox_profile": sandbox_profile.strip(),
        "model_profile": model_profile.strip(),
        "repo_id": repo_id.strip(),
        "openhands_schema": _OH_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "actions_executed_ceiling": actions_executed_ceiling,
            "iteration_count": iteration_count,
            "iterations_passed": iterations_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "iteration_results": iterations,
    }


def relai_audit_from_openhands_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_openhands_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["actions_executed_ceiling"]
    for row in validated["iteration_results"]:
        if row["passed"]:
            continue
        key = row["iteration_index"]
        findings.append({
            "id": f"openhands_iter_{key}"[:80],
            "kind": "risk",
            "pattern": f"openhands:{row['gap_verdict']}:iter_{key}",
            "confidence": "high",
            "mechanism": (
                "Portable openhands.iteration_rollup/v1 from All-Hands-AI/OpenHands autonomous "
                "dev agent sandbox runs; per-agent-iteration action + sandbox-check coverage — "
                "not FastMCP tool rows or browser-use navigation steps."
            ),
            "excerpts": [{
                "role": "openhands_iteration_gap",
                "redacted_text": (
                    f"repo={validated['repo_id']}; sandbox={validated['sandbox_profile'][:16]}; "
                    f"model={validated['model_profile'][:16]}; "
                    f"iter={key}; "
                    f"actions={row['actions_executed']}/{row['actions_budget']}/{ceiling}; "
                    f"sandbox={row['sandbox_checks_passed']}/{row['sandbox_checks_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.openhands-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"openhands portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.openhands-discover-import",
        "benchmark_id": (
            f"openhands:{validated['repo_id']}:{validated['sandbox_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest OpenHands per-agent-iteration sandbox action coverage before ship; "
            "each iteration needs action budget, sandbox-check budget, and action ceiling — "
            "not FastMCP registered-tool rows or browser-use DOM steps."
        ),
        "findings": findings,
    }