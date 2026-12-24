"""Import portable browser-use navigation-step rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_BU_SCHEMA = "browser_use.navigation_step_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "selector_miss_spike",
    "action_shortfall",
    "fallback_ceiling",
    "inconclusive",
})


def load_browser_use_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("browser-use portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("browser-use portable summary schema_version must be 1")
    report_schema = value.get("bu_schema", _BU_SCHEMA)
    if report_schema != _BU_SCHEMA:
        raise InputError(f"browser-use portable summary bu_schema must be {_BU_SCHEMA!r}")
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    browser_profile = value.get("browser_profile")
    start_url = value.get("start_url")
    for label, field in (
        ("run_id", run_id),
        ("session_id", session_id),
        ("browser_profile", browser_profile),
        ("start_url", start_url),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"browser-use portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("browser-use portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("browser-use portable summary summary.gate_verdict must be pass or fail")
    max_fallback_count = summary.get("max_fallback_count", 2)
    if type(max_fallback_count) is not int or max_fallback_count < 0:
        raise InputError(
            "browser-use portable summary summary.max_fallback_count must be a non-negative int"
        )
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"browser-use portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("navigation_step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("browser-use portable summary navigation_step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "browser-use portable summary navigation_step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"browser-use portable summary navigation_step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        actions_required = row.get("actions_required")
        actions_executed = row.get("actions_executed")
        selector_misses = row.get("selector_misses")
        screenshot_fallbacks = row.get("screenshot_fallbacks")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(actions_required) is not int or actions_required < 1:
            raise InputError(f"{where} actions_required must be a positive int")
        if type(actions_executed) is not int or actions_executed < 0:
            raise InputError(f"{where} actions_executed must be a non-negative int")
        if type(selector_misses) is not int or selector_misses < 0:
            raise InputError(f"{where} selector_misses must be a non-negative int")
        if type(screenshot_fallbacks) is not int or screenshot_fallbacks < 0:
            raise InputError(f"{where} screenshot_fallbacks must be a non-negative int")
        if actions_executed > actions_required:
            raise InputError(f"{where} actions_executed cannot exceed actions_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            actions_executed == actions_required
            and selector_misses == 0
            and screenshot_fallbacks <= max_fallback_count
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match browser-use navigation-step contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "action_shortfall" and actions_executed >= actions_required:
                raise InputError(f"{where} action_shortfall requires executed < required")
            if gap_verdict == "selector_miss_spike" and selector_misses == 0:
                raise InputError(f"{where} selector_miss_spike requires selector_misses > 0")
            if gap_verdict == "fallback_ceiling" and screenshot_fallbacks <= max_fallback_count:
                raise InputError(
                    f"{where} fallback_ceiling requires screenshot_fallbacks above max_fallback_count"
                )
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "actions_required": actions_required,
            "actions_executed": actions_executed,
            "selector_misses": selector_misses,
            "screenshot_fallbacks": screenshot_fallbacks,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError("browser-use portable summary steps_passed must match passed step rows")
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError("browser-use portable summary coverage_shortfall_count must equal failed steps")
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("browser-use portable summary gate_verdict pass requires every navigation step covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("browser-use portable summary gate_verdict fail requires navigation-step gaps")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "browser_profile": browser_profile.strip(),
        "start_url": start_url.strip(),
        "bu_schema": _BU_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_fallback_count": max_fallback_count,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "navigation_step_results": steps,
    }


def relai_audit_from_browser_use_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_browser_use_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_fallback = validated["summary"]["max_fallback_count"]
    for row in validated["navigation_step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"bu_{key}"[:80],
            "kind": "risk",
            "pattern": f"browser-use:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable browser_use.navigation_step_rollup/v1 from browser-use agent run distill; "
                "no live browser-use traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "navigation_step_gap",
                "redacted_text": (
                    f"session={validated['session_id']}; profile={validated['browser_profile']}; "
                    f"url={validated['start_url'][:40]}; "
                    f"actions={row['actions_executed']}/{row['actions_required']}; "
                    f"misses={row['selector_misses']}; "
                    f"fallbacks={row['screenshot_fallbacks']}/{max_fallback}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.browser-use-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"browser-use portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.browser-use-discover-import",
        "benchmark_id": (
            f"browser-use:{validated['session_id']}:{validated['browser_profile']}:"
            f"{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest browser-use per-DOM/navigation-step action coverage before ship; "
            "each agent run needs full action execution, zero selector-miss spike, and fallback ceiling — "
            "not smolagents code interpreter or Pydantic tool validation."
        ),
        "findings": findings,
    }