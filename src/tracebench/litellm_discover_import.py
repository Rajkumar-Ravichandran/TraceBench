"""Import portable LiteLLM router deployment rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LT_SCHEMA = "litellm.router_deployment_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "success_rate_floor",
    "sample_shortfall",
    "deployment_missing",
    "inconclusive",
})


def load_litellm_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("litellm portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("litellm portable summary schema_version must be 1")
    report_schema = value.get("lt_schema", _LT_SCHEMA)
    if report_schema != _LT_SCHEMA:
        raise InputError(f"litellm portable summary lt_schema must be {_LT_SCHEMA!r}")
    run_id = value.get("run_id")
    team_name = value.get("team_name")
    router_profile_label = value.get("router_profile_label")
    for label, field in (
        ("run_id", run_id),
        ("team_name", team_name),
        ("router_profile_label", router_profile_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"litellm portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("litellm portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("litellm portable summary summary.gate_verdict must be pass or fail")
    min_success_rate_milli = summary.get("min_success_rate_milli", 850)
    if type(min_success_rate_milli) is not int or min_success_rate_milli < 0 or min_success_rate_milli > 1000:
        raise InputError("litellm portable summary summary.min_success_rate_milli must be 0-1000")
    for key in ("deployment_count", "deployments_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"litellm portable summary summary.{key} must be a non-negative int")
    deployment_count = summary["deployment_count"]
    deployments_passed = summary["deployments_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("deployment_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("litellm portable summary deployment_results must be a non-empty array")
    if len(raw_rows) != deployment_count:
        raise InputError("litellm portable summary deployment_results length must match summary.deployment_count")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"litellm portable summary deployment_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        deployment_key = row.get("deployment_key")
        requests_required = row.get("requests_required")
        requests_observed = row.get("requests_observed")
        success_count = row.get("success_count")
        success_rate_milli = row.get("success_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(deployment_key, str) or not deployment_key.strip():
            raise InputError(f"{where} deployment_key must be a non-empty string")
        if deployment_key in seen:
            raise InputError(f"duplicate deployment_key {deployment_key!r}")
        seen.add(deployment_key)
        if type(requests_required) is not int or requests_required < 1:
            raise InputError(f"{where} requests_required must be a positive int")
        if type(requests_observed) is not int or requests_observed < 0:
            raise InputError(f"{where} requests_observed must be a non-negative int")
        if type(success_count) is not int or success_count < 0:
            raise InputError(f"{where} success_count must be a non-negative int")
        if requests_observed > requests_required or success_count > requests_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(success_rate_milli) is not int or success_rate_milli < 0 or success_rate_milli > 1000:
            raise InputError(f"{where} success_rate_milli must be 0-1000")
        expected_rate = (1000 * success_count) // requests_observed if requests_observed else 0
        if success_rate_milli != expected_rate:
            raise InputError(f"{where} success_rate_milli must match success_count/requests_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = requests_observed == requests_required and success_rate_milli >= min_success_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match gateway deployment log coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed cases must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and requests_observed >= requests_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "success_rate_floor" and success_rate_milli >= min_success_rate_milli:
                raise InputError(f"{where} success_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "deployment_key": deployment_key.strip(),
            "requests_required": requests_required,
            "requests_observed": requests_observed,
            "success_count": success_count,
            "success_rate_milli": success_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        cases.append(entry)
    if passed_seen != deployments_passed:
        raise InputError("litellm portable summary deployments_passed must match passed deployment rows")
    expected_shortfall = deployment_count - deployments_passed
    if shortfall_count != expected_shortfall:
        raise InputError("litellm portable summary coverage_shortfall_count must equal failed deployments")
    should_fail = deployments_passed != deployment_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("litellm portable summary gate_verdict pass requires every deployment covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("litellm portable summary gate_verdict fail requires deployment gaps")
    return {
        "run_id": run_id.strip(),
        "team_name": team_name.strip(),
        "router_profile_label": router_profile_label.strip(),
        "lt_schema": _LT_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_success_rate_milli": min_success_rate_milli,
            "deployment_count": deployment_count,
            "deployments_passed": deployments_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "deployment_results": cases,
    }


def relai_audit_from_litellm_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_litellm_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_success_rate_milli"]
    for row in validated["deployment_results"]:
        if row["passed"]:
            continue
        name = row["deployment_key"]
        findings.append({
            "id": f"lt_{name}"[:80],
            "kind": "risk",
            "pattern": f"litellm:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable litellm.router_deployment_rollup/v1 from LiteLLM gateway eval deployment distill; "
                "no LiteLLM API or live ingest in TraceBench CI."
            ),
            "excerpts": [{
                "role": "router_deployment_gap",
                "redacted_text": (
                    f"project={validated['team_name']}; rate={row['success_rate_milli']}/{floor}; "
                    f"n={row['success_count']}/{row['requests_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.litellm-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"litellm portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.litellm-discover-import",
        "benchmark_id": (
            f"litellm:{validated['team_name']}:{validated['router_profile_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LiteLLM router deployment request gaps before ship; "
            "each deployment needs full request window and success-rate floor — not one lucky batch."
        ),
        "findings": findings,
    }