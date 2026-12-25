"""Import portable Composio connected-app action rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_COMPOSIO_SCHEMA = "composio.action_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "action_shortfall",
    "param_miss_spike",
    "connection_ceiling",
    "inconclusive",
})


def load_composio_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("composio portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("composio portable summary schema_version must be 1")
    report_schema = value.get("composio_schema", _COMPOSIO_SCHEMA)
    if report_schema != _COMPOSIO_SCHEMA:
        raise InputError(
            f"composio portable summary composio_schema must be {_COMPOSIO_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    connection_id = value.get("connection_id")
    app_slug = value.get("app_slug")
    auth_profile = value.get("auth_profile")
    for label, field in (
        ("run_id", run_id),
        ("connection_id", connection_id),
        ("app_slug", app_slug),
        ("auth_profile", auth_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"composio portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("composio portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("composio portable summary summary.gate_verdict must be pass or fail")
    actions_executed_ceiling = summary.get("actions_executed_ceiling")
    if type(actions_executed_ceiling) is not int or actions_executed_ceiling < 1:
        raise InputError(
            "composio portable summary summary.actions_executed_ceiling must be a positive int"
        )
    for key in ("action_count", "actions_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"composio portable summary summary.{key} must be a non-negative int")
    action_count = summary["action_count"]
    actions_passed = summary["actions_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("action_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("composio portable summary action_results must be a non-empty array")
    if len(raw_rows) != action_count:
        raise InputError(
            "composio portable summary action_results length must match summary.action_count"
        )
    actions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"composio portable summary action_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        action_name = row.get("action_name")
        actions_budget = row.get("actions_budget")
        actions_executed = row.get("actions_executed")
        params_budget = row.get("params_budget")
        params_validated = row.get("params_validated")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(action_name, str) or not action_name.strip():
            raise InputError(f"{where} action_name must be a non-empty string")
        if action_name in seen:
            raise InputError(f"duplicate action_name {action_name!r}")
        seen.add(action_name)
        if type(actions_budget) is not int or actions_budget < 1:
            raise InputError(f"{where} actions_budget must be a positive int")
        if type(actions_executed) is not int or actions_executed < 0:
            raise InputError(f"{where} actions_executed must be a non-negative int")
        if type(params_budget) is not int or params_budget < 1:
            raise InputError(f"{where} params_budget must be a positive int")
        if type(params_validated) is not int or params_validated < 0:
            raise InputError(f"{where} params_validated must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            actions_executed >= actions_budget
            and params_validated >= params_budget
            and actions_executed <= actions_executed_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Composio connected-app action execution contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed actions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "action_shortfall" and actions_executed >= actions_budget:
                raise InputError(
                    f"{where} action_shortfall requires actions_executed < actions_budget"
                )
            if gap_verdict == "param_miss_spike" and not (
                actions_executed >= actions_budget and params_validated < params_budget
            ):
                raise InputError(
                    f"{where} param_miss_spike requires action budget met with params_validated "
                    "below params_budget"
                )
            if gap_verdict == "connection_ceiling" and not (
                actions_executed > actions_executed_ceiling
                and actions_executed >= actions_budget
                and params_validated >= params_budget
            ):
                raise InputError(
                    f"{where} connection_ceiling requires actions_executed above ceiling with "
                    "action and param budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "action_name": action_name.strip(),
            "actions_budget": actions_budget,
            "actions_executed": actions_executed,
            "params_budget": params_budget,
            "params_validated": params_validated,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        actions.append(entry)
    if passed_seen != actions_passed:
        raise InputError("composio portable summary actions_passed must match passed action rows")
    expected_shortfall = action_count - actions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "composio portable summary coverage_shortfall_count must equal failed actions"
        )
    should_fail = actions_passed != action_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("composio portable summary gate_verdict pass requires every action covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("composio portable summary gate_verdict fail requires action gaps")
    return {
        "run_id": run_id.strip(),
        "connection_id": connection_id.strip(),
        "app_slug": app_slug.strip(),
        "auth_profile": auth_profile.strip(),
        "composio_schema": _COMPOSIO_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "actions_executed_ceiling": actions_executed_ceiling,
            "action_count": action_count,
            "actions_passed": actions_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "action_results": actions,
    }


def relai_audit_from_composio_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_composio_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["actions_executed_ceiling"]
    for row in validated["action_results"]:
        if row["passed"]:
            continue
        key = row["action_name"]
        findings.append({
            "id": f"composio_{key}"[:80],
            "kind": "risk",
            "pattern": f"composio:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable composio.action_rollup/v1 from ComposioHQ composio connected-app distill; "
                "no live Composio traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "composio_action_gap",
                "redacted_text": (
                    f"connection={validated['connection_id'][:20]}; app={validated['app_slug'][:24]}; "
                    f"auth={validated['auth_profile'][:24]}; "
                    f"actions={row['actions_executed']}/{row['actions_budget']}; "
                    f"params={row['params_validated']}/{row['params_budget']}; "
                    f"ceiling={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.composio-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"composio portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.composio-discover-import",
        "benchmark_id": (
            f"composio:{validated['connection_id']}:{validated['app_slug']}:"
            f"{validated['auth_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Composio per-connected-app action execution before ship; "
            "each action_name needs actions_executed budget and params_validated satisfaction under "
            "the connection actions_executed ceiling — not Microsoft Agent Framework plugin hooks "
            "or ControlFlow flow-task dependency edges."
        ),
        "findings": findings,
    }