"""Import portable RouteLLM router policy eval rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RL_SCHEMA = "routellm.route_eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "route_missing",
    "inconclusive",
})


def load_routellm_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("routellm portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("routellm portable summary schema_version must be 1")
    report_schema = value.get("rl_schema", _RL_SCHEMA)
    if report_schema != _RL_SCHEMA:
        raise InputError(f"routellm portable summary rl_schema must be {_RL_SCHEMA!r}")
    run_id = value.get("run_id")
    router_id = value.get("router_id")
    benchmark_name = value.get("benchmark_name")
    for label, field in (
        ("run_id", run_id),
        ("router_id", router_id),
        ("benchmark_name", benchmark_name),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"routellm portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("routellm portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("routellm portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("routellm portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("route_count", "routes_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"routellm portable summary summary.{key} must be a non-negative int")
    route_count = summary["route_count"]
    routes_passed = summary["routes_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("route_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("routellm portable summary route_results must be a non-empty array")
    if len(raw_rows) != route_count:
        raise InputError("routellm portable summary route_results length must match summary.route_count")
    routes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"routellm portable summary route_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        route_key = row.get("route_key")
        samples_required = row.get("samples_required")
        samples_observed = row.get("samples_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(route_key, str) or not route_key.strip():
            raise InputError(f"{where} route_key must be a non-empty string")
        if route_key in seen:
            raise InputError(f"duplicate route_key {route_key!r}")
        seen.add(route_key)
        if type(samples_required) is not int or samples_required < 1:
            raise InputError(f"{where} samples_required must be a positive int")
        if type(samples_observed) is not int or samples_observed < 0:
            raise InputError(f"{where} samples_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if samples_observed > samples_required or pass_count > samples_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // samples_observed if samples_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/samples_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = samples_observed == samples_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match RouteLLM route coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed routes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and samples_observed >= samples_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "route_key": route_key.strip(),
            "samples_required": samples_required,
            "samples_observed": samples_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        routes.append(entry)
    if passed_seen != routes_passed:
        raise InputError("routellm portable summary routes_passed must match passed route rows")
    expected_shortfall = route_count - routes_passed
    if shortfall_count != expected_shortfall:
        raise InputError("routellm portable summary coverage_shortfall_count must equal failed routes")
    should_fail = routes_passed != route_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("routellm portable summary gate_verdict pass requires every route covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("routellm portable summary gate_verdict fail requires route gaps")
    return {
        "run_id": run_id.strip(),
        "router_id": router_id.strip(),
        "benchmark_name": benchmark_name.strip(),
        "rl_schema": _RL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "route_count": route_count,
            "routes_passed": routes_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "route_results": routes,
    }


def relai_audit_from_routellm_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_routellm_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["route_results"]:
        if row["passed"]:
            continue
        key = row["route_key"]
        findings.append({
            "id": f"rl_{key}"[:80],
            "kind": "risk",
            "pattern": f"routellm:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable routellm.route_eval_rollup/v1 from RouteLLM router eval distill; "
                "no RouteLLM serving traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "route_eval_gap",
                "redacted_text": (
                    f"router={validated['router_id']}; benchmark={validated['benchmark_name']}; "
                    f"rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['samples_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.routellm-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"routellm portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.routellm-discover-import",
        "benchmark_id": (
            f"routellm:{validated['router_id']}:{validated['benchmark_name']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest RouteLLM per-policy routing accuracy before ship; "
            "each weak/strong routing policy needs full query coverage — not LiteLLM deployment uptime alone."
        ),
        "findings": findings,
    }