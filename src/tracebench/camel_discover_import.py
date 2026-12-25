"""Import portable CAMEL society role rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CAMEL_SCHEMA = "camel.role_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "turn_shortfall",
    "tool_call_spike",
    "role_ceiling",
    "inconclusive",
})


def load_camel_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("camel portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("camel portable summary schema_version must be 1")
    report_schema = value.get("camel_schema", _CAMEL_SCHEMA)
    if report_schema != _CAMEL_SCHEMA:
        raise InputError(f"camel portable summary camel_schema must be {_CAMEL_SCHEMA!r}")
    run_id = value.get("run_id")
    society_id = value.get("society_id")
    coordinator_profile = value.get("coordinator_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("society_id", society_id),
        ("coordinator_profile", coordinator_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"camel portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("camel portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("camel portable summary summary.gate_verdict must be pass or fail")
    turns_completed_ceiling = summary.get("turns_completed_ceiling")
    if type(turns_completed_ceiling) is not int or turns_completed_ceiling < 1:
        raise InputError(
            "camel portable summary summary.turns_completed_ceiling must be a positive int"
        )
    for key in ("role_count", "roles_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"camel portable summary summary.{key} must be a non-negative int")
    role_count = summary["role_count"]
    roles_passed = summary["roles_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("role_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("camel portable summary role_results must be a non-empty array")
    if len(raw_rows) != role_count:
        raise InputError(
            "camel portable summary role_results length must match summary.role_count"
        )
    roles: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"camel portable summary role_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        role_name = row.get("role_name")
        turns_budget = row.get("turns_budget")
        turns_completed = row.get("turns_completed")
        tool_calls_budget = row.get("tool_calls_budget")
        tool_calls_validated = row.get("tool_calls_validated")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(role_name, str) or not role_name.strip():
            raise InputError(f"{where} role_name must be a non-empty string")
        if role_name in seen:
            raise InputError(f"duplicate role_name {role_name!r}")
        seen.add(role_name)
        if type(turns_budget) is not int or turns_budget < 1:
            raise InputError(f"{where} turns_budget must be a positive int")
        if type(turns_completed) is not int or turns_completed < 0:
            raise InputError(f"{where} turns_completed must be a non-negative int")
        if type(tool_calls_budget) is not int or tool_calls_budget < 1:
            raise InputError(f"{where} tool_calls_budget must be a positive int")
        if type(tool_calls_validated) is not int or tool_calls_validated < 0:
            raise InputError(f"{where} tool_calls_validated must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            turns_completed >= turns_budget
            and tool_calls_validated >= tool_calls_budget
            and turns_completed <= turns_completed_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match CAMEL per-society-role turn contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed roles must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "turn_shortfall" and turns_completed >= turns_budget:
                raise InputError(f"{where} turn_shortfall requires turns_completed below turns_budget")
            if gap_verdict == "tool_call_spike" and not (
                turns_completed >= turns_budget
                and tool_calls_validated < tool_calls_budget
            ):
                raise InputError(
                    f"{where} tool_call_spike requires turn budget met with "
                    "tool_calls_validated below budget"
                )
            if gap_verdict == "role_ceiling" and not (
                turns_completed > turns_completed_ceiling
                and tool_calls_validated >= tool_calls_budget
                and turns_completed >= turns_budget
            ):
                raise InputError(
                    f"{where} role_ceiling requires turns above ceiling with "
                    "turn and tool budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "role_name": role_name.strip(),
            "turns_budget": turns_budget,
            "turns_completed": turns_completed,
            "tool_calls_budget": tool_calls_budget,
            "tool_calls_validated": tool_calls_validated,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        roles.append(entry)
    if passed_seen != roles_passed:
        raise InputError("camel portable summary roles_passed must match passed role rows")
    expected_shortfall = role_count - roles_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "camel portable summary coverage_shortfall_count must equal failed roles"
        )
    should_fail = roles_passed != role_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "camel portable summary gate_verdict pass requires every society role covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("camel portable summary gate_verdict fail requires society-role gaps")
    return {
        "run_id": run_id.strip(),
        "society_id": society_id.strip(),
        "coordinator_profile": coordinator_profile.strip(),
        "model_profile": model_profile.strip(),
        "camel_schema": _CAMEL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "turns_completed_ceiling": turns_completed_ceiling,
            "role_count": role_count,
            "roles_passed": roles_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "role_results": roles,
    }


def relai_audit_from_camel_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_camel_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["turns_completed_ceiling"]
    for row in validated["role_results"]:
        if row["passed"]:
            continue
        key = row["role_name"]
        findings.append({
            "id": f"camel_role_{key}"[:80],
            "kind": "risk",
            "pattern": f"camel:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable camel.role_rollup/v1 from camel-ai/camel multi-agent society runs; "
                "per-society-role turn + tool-call coverage — not OpenHands iteration rows "
                "or crewAI crew-task delegation rows."
            ),
            "excerpts": [{
                "role": "camel_society_role_gap",
                "redacted_text": (
                    f"society={validated['society_id']}; "
                    f"coordinator={validated['coordinator_profile'][:16]}; "
                    f"model={validated['model_profile'][:16]}; "
                    f"role={key}; "
                    f"turns={row['turns_completed']}/{row['turns_budget']}/{ceiling}; "
                    f"tools={row['tool_calls_validated']}/{row['tool_calls_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.camel-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"camel portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.camel-discover-import",
        "benchmark_id": (
            f"camel:{validated['society_id']}:{validated['coordinator_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest CAMEL per-society-role turn + tool coverage before ship; "
            "each role needs turn budget, tool-call budget, and turn ceiling — "
            "not OpenHands agent iterations or crewAI task delegation rows."
        ),
        "findings": findings,
    }