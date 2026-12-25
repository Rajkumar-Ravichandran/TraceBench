"""Import portable Stagehand browser-action rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_STAGEHAND_SCHEMA = "stagehand.action_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "action_shortfall",
    "mutation_overrun",
    "selector_drift_ceiling",
    "inconclusive",
})


def load_stagehand_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("stagehand portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("stagehand portable summary schema_version must be 1")
    report_schema = value.get("stagehand_schema", _STAGEHAND_SCHEMA)
    if report_schema != _STAGEHAND_SCHEMA:
        raise InputError(
            f"stagehand portable summary stagehand_schema must be {_STAGEHAND_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    page_profile = value.get("page_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("session_id", session_id),
        ("page_profile", page_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"stagehand portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("stagehand portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("stagehand portable summary summary.gate_verdict must be pass or fail")
    selector_drift_ceiling = summary.get("selector_drift_ceiling")
    if isinstance(selector_drift_ceiling, float):
        if not selector_drift_ceiling.is_integer() or selector_drift_ceiling < 0:
            raise InputError(
                "stagehand portable summary summary.selector_drift_ceiling must be a non-negative int"
            )
        selector_drift_ceiling = int(selector_drift_ceiling)
    if type(selector_drift_ceiling) is not int or selector_drift_ceiling < 0:
        raise InputError(
            "stagehand portable summary summary.selector_drift_ceiling must be a non-negative int"
        )
    for key in ("action_count", "actions_passed", "action_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"stagehand portable summary summary.{key} must be a non-negative int")
    action_count = summary["action_count"]
    actions_passed = summary["actions_passed"]
    shortfall_count = summary["action_shortfall_count"]
    raw_rows = value.get("action_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("stagehand portable summary action_results must be a non-empty array")
    if len(raw_rows) != action_count:
        raise InputError(
            "stagehand portable summary action_results length must match summary.action_count"
        )
    actions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"stagehand portable summary action_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        action_key = row.get("action_key")
        actions_required = row.get("actions_required")
        actions_completed = row.get("actions_completed")
        dom_mutations_budget = row.get("dom_mutations_budget")
        dom_mutations_observed = row.get("dom_mutations_observed")
        selector_drift = row.get("selector_drift")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(action_key, str) or not action_key.strip():
            raise InputError(f"{where} action_key must be a non-empty string")
        if action_key in seen:
            raise InputError(f"duplicate action_key {action_key!r}")
        seen.add(action_key)
        if type(actions_required) is not int or actions_required < 1:
            raise InputError(f"{where} actions_required must be a positive int")
        if type(actions_completed) is not int or actions_completed < 0:
            raise InputError(f"{where} actions_completed must be a non-negative int")
        if type(dom_mutations_budget) is not int or dom_mutations_budget < 1:
            raise InputError(f"{where} dom_mutations_budget must be a positive int")
        if type(dom_mutations_observed) is not int or dom_mutations_observed < 0:
            raise InputError(f"{where} dom_mutations_observed must be a non-negative int")
        if isinstance(selector_drift, float):
            if not selector_drift.is_integer() or selector_drift < 0:
                raise InputError(f"{where} selector_drift must be a non-negative int")
            selector_drift = int(selector_drift)
        if type(selector_drift) is not int or selector_drift < 0:
            raise InputError(f"{where} selector_drift must be a non-negative int")
        if actions_completed > actions_required:
            raise InputError(f"{where} actions_completed cannot exceed actions_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            actions_completed == actions_required
            and dom_mutations_observed <= dom_mutations_budget
            and selector_drift <= selector_drift_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Stagehand browser-action contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed actions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "action_shortfall" and actions_completed >= actions_required:
                raise InputError(
                    f"{where} action_shortfall requires actions_completed below actions_required"
                )
            if gap_verdict == "mutation_overrun" and dom_mutations_observed <= dom_mutations_budget:
                raise InputError(
                    f"{where} mutation_overrun requires dom_mutations_observed above budget"
                )
            if gap_verdict == "selector_drift_ceiling" and selector_drift <= selector_drift_ceiling:
                raise InputError(
                    f"{where} selector_drift_ceiling requires selector_drift above ceiling"
                )
        entry: dict[str, Any] = {
            "action_key": action_key.strip(),
            "actions_required": actions_required,
            "actions_completed": actions_completed,
            "dom_mutations_budget": dom_mutations_budget,
            "dom_mutations_observed": dom_mutations_observed,
            "selector_drift": selector_drift,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        actions.append(entry)
    if passed_seen != actions_passed:
        raise InputError("stagehand portable summary actions_passed must match passed action rows")
    expected_shortfall = action_count - actions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "stagehand portable summary action_shortfall_count must equal failed action rows"
        )
    should_fail = actions_passed != action_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "stagehand portable summary gate_verdict pass requires every browser action covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("stagehand portable summary gate_verdict fail requires action gaps")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "page_profile": page_profile.strip(),
        "model_profile": model_profile.strip(),
        "stagehand_schema": _STAGEHAND_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "selector_drift_ceiling": selector_drift_ceiling,
            "action_count": action_count,
            "actions_passed": actions_passed,
            "action_shortfall_count": shortfall_count,
        },
        "action_results": actions,
    }


def relai_audit_from_stagehand_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_stagehand_portable_summary(report)
    findings: list[dict[str, Any]] = []
    selector_drift_ceiling = validated["summary"]["selector_drift_ceiling"]
    for row in validated["action_results"]:
        if row["passed"]:
            continue
        key = row["action_key"]
        findings.append({
            "id": f"stagehand_{key}"[:80],
            "kind": "risk",
            "pattern": f"stagehand:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable stagehand.action_rollup/v1 from browserbase/stagehand AI browser "
                "automation; no live Stagehand Browserbase traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "stagehand_action_gap",
                "redacted_text": (
                    f"session={validated['session_id'][:24]}; "
                    f"page={validated['page_profile'][:24]}; "
                    f"model={validated['model_profile'][:24]}; "
                    f"actions={row['actions_completed']}/{row['actions_required']}; "
                    f"dom={row['dom_mutations_observed']}/{row['dom_mutations_budget']}; "
                    f"drift={row['selector_drift']}/{selector_drift_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.stagehand-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"stagehand portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.stagehand-discover-import",
        "benchmark_id": (
            f"stagehand:{validated['session_id']}:{validated['page_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Stagehand per-browser-action coverage before ship; "
            "each action needs full step budget, DOM mutations within budget, and "
            "selector drift at ceiling — not Crawl4AI crawl URL rows."
        ),
        "findings": findings,
    }