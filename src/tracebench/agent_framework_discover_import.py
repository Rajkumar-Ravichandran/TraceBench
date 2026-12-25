"""Import portable Microsoft Agent Framework plugin rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AGENT_FRAMEWORK_SCHEMA = "agent_framework.plugin_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "plugin_shortfall",
    "hook_miss_spike",
    "session_ceiling",
    "inconclusive",
})


def load_agent_framework_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agent framework portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agent framework portable summary schema_version must be 1")
    report_schema = value.get("agent_framework_schema", _AGENT_FRAMEWORK_SCHEMA)
    if report_schema != _AGENT_FRAMEWORK_SCHEMA:
        raise InputError(
            "agent framework portable summary agent_framework_schema must be "
            f"{_AGENT_FRAMEWORK_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    host_profile = value.get("host_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("session_id", session_id),
        ("host_profile", host_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agent framework portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agent framework portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agent framework portable summary summary.gate_verdict must be pass or fail")
    plugins_loaded_ceiling = summary.get("plugins_loaded_ceiling")
    if type(plugins_loaded_ceiling) is not int or plugins_loaded_ceiling < 1:
        raise InputError(
            "agent framework portable summary summary.plugins_loaded_ceiling must be a positive int"
        )
    for key in ("plugin_count", "plugins_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agent framework portable summary summary.{key} must be a non-negative int")
    plugin_count = summary["plugin_count"]
    plugins_passed = summary["plugins_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("plugin_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("agent framework portable summary plugin_results must be a non-empty array")
    if len(raw_rows) != plugin_count:
        raise InputError(
            "agent framework portable summary plugin_results length must match summary.plugin_count"
        )
    plugins: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"agent framework portable summary plugin_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        plugin_id = row.get("plugin_id")
        plugins_budget = row.get("plugins_budget")
        plugins_loaded = row.get("plugins_loaded")
        hooks_budget = row.get("hooks_budget")
        hooks_fired = row.get("hooks_fired")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            raise InputError(f"{where} plugin_id must be a non-empty string")
        if plugin_id in seen:
            raise InputError(f"duplicate plugin_id {plugin_id!r}")
        seen.add(plugin_id)
        if type(plugins_budget) is not int or plugins_budget < 1:
            raise InputError(f"{where} plugins_budget must be a positive int")
        if type(plugins_loaded) is not int or plugins_loaded < 0:
            raise InputError(f"{where} plugins_loaded must be a non-negative int")
        if type(hooks_budget) is not int or hooks_budget < 1:
            raise InputError(f"{where} hooks_budget must be a positive int")
        if type(hooks_fired) is not int or hooks_fired < 0:
            raise InputError(f"{where} hooks_fired must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            plugins_loaded >= plugins_budget
            and hooks_fired >= hooks_budget
            and plugins_loaded <= plugins_loaded_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Microsoft Agent Framework plugin hook contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed plugins must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "plugin_shortfall" and plugins_loaded >= plugins_budget:
                raise InputError(
                    f"{where} plugin_shortfall requires plugins_loaded < plugins_budget"
                )
            if gap_verdict == "hook_miss_spike" and not (
                plugins_loaded >= plugins_budget and hooks_fired < hooks_budget
            ):
                raise InputError(
                    f"{where} hook_miss_spike requires plugin budget met with hooks_fired "
                    "below hooks_budget"
                )
            if gap_verdict == "session_ceiling" and not (
                plugins_loaded > plugins_loaded_ceiling
                and plugins_loaded >= plugins_budget
                and hooks_fired >= hooks_budget
            ):
                raise InputError(
                    f"{where} session_ceiling requires plugins_loaded above ceiling with "
                    "plugin and hook budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "plugin_id": plugin_id.strip(),
            "plugins_budget": plugins_budget,
            "plugins_loaded": plugins_loaded,
            "hooks_budget": hooks_budget,
            "hooks_fired": hooks_fired,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        plugins.append(entry)
    if passed_seen != plugins_passed:
        raise InputError("agent framework portable summary plugins_passed must match passed plugin rows")
    expected_shortfall = plugin_count - plugins_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "agent framework portable summary coverage_shortfall_count must equal failed plugins"
        )
    should_fail = plugins_passed != plugin_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("agent framework portable summary gate_verdict pass requires every plugin covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("agent framework portable summary gate_verdict fail requires plugin gaps")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "host_profile": host_profile.strip(),
        "model_profile": model_profile.strip(),
        "agent_framework_schema": _AGENT_FRAMEWORK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "plugins_loaded_ceiling": plugins_loaded_ceiling,
            "plugin_count": plugin_count,
            "plugins_passed": plugins_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "plugin_results": plugins,
    }


def relai_audit_from_agent_framework_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agent_framework_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["plugins_loaded_ceiling"]
    for row in validated["plugin_results"]:
        if row["passed"]:
            continue
        key = row["plugin_id"]
        findings.append({
            "id": f"agent_framework_{key}"[:80],
            "kind": "risk",
            "pattern": f"agent_framework:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable agent_framework.plugin_rollup/v1 from Microsoft Agent Framework distill; "
                "no live Agent Framework traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "agent_framework_plugin_gap",
                "redacted_text": (
                    f"session={validated['session_id']}; host={validated['host_profile'][:24]}; "
                    f"model={validated['model_profile'][:24]}; "
                    f"plugins={row['plugins_loaded']}/{row['plugins_budget']}; "
                    f"hooks={row['hooks_fired']}/{row['hooks_budget']}; "
                    f"ceiling={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.agent-framework-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"agent framework portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.agent-framework-discover-import",
        "benchmark_id": (
            f"agent_framework:{validated['session_id']}:{validated['host_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Microsoft Agent Framework per-plugin hook coverage before ship; "
            "each plugin_id needs plugins_loaded budget and hooks_fired satisfaction under "
            "the session plugins_loaded ceiling — not Google ADK session tool rows or "
            "ControlFlow flow-task dependency edges."
        ),
        "findings": findings,
    }