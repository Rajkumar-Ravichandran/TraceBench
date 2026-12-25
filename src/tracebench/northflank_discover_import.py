"""Import portable Northflank per-service deployment rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_NORTHFLANK_SCHEMA = "northflank.service_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "health_check_shortfall",
    "revision_lag_spike",
    "autoscale_ceiling",
    "inconclusive",
})


def load_northflank_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("northflank portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("northflank portable summary schema_version must be 1")
    report_schema = value.get("northflank_schema", _NORTHFLANK_SCHEMA)
    if report_schema != _NORTHFLANK_SCHEMA:
        raise InputError(
            f"northflank portable summary northflank_schema must be {_NORTHFLANK_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    project_id = value.get("project_id")
    deploy_env = value.get("deploy_env")
    region = value.get("region")
    for label, field in (
        ("run_id", run_id),
        ("project_id", project_id),
        ("deploy_env", deploy_env),
        ("region", region),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"northflank portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("northflank portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("northflank portable summary summary.gate_verdict must be pass or fail")
    for key in ("service_count", "services_passed", "readiness_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"northflank portable summary summary.{key} must be a non-negative int")
    service_count = summary["service_count"]
    services_passed = summary["services_passed"]
    shortfall_count = summary["readiness_shortfall_count"]
    raw_rows = value.get("service_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("northflank portable summary service_results must be a non-empty array")
    if len(raw_rows) != service_count:
        raise InputError(
            "northflank portable summary service_results length must match summary.service_count"
        )
    services: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"northflank portable summary service_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        service_key = row.get("service_key")
        health_budget = row.get("health_check_pass_rate_budget_milli")
        health_rate = row.get("health_check_pass_rate_milli")
        revision_ceiling = row.get("revision_lag_ceiling_ms")
        revision_lag = row.get("revision_lag_ms")
        autoscale_budget = row.get("autoscale_headroom_budget")
        autoscale_units = row.get("autoscale_headroom_units")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(service_key, str) or not service_key.strip():
            raise InputError(f"{where} service_key must be a non-empty string")
        if service_key in seen:
            raise InputError(f"duplicate service_key {service_key!r}")
        seen.add(service_key)
        if type(health_budget) is not int or health_budget < 1:
            raise InputError(f"{where} health_check_pass_rate_budget_milli must be a positive int")
        if type(health_rate) is not int or health_rate < 0:
            raise InputError(f"{where} health_check_pass_rate_milli must be a non-negative int")
        if type(revision_ceiling) is not int or revision_ceiling < 1:
            raise InputError(f"{where} revision_lag_ceiling_ms must be a positive int")
        if type(revision_lag) is not int or revision_lag < 0:
            raise InputError(f"{where} revision_lag_ms must be a non-negative int")
        if type(autoscale_budget) is not int or autoscale_budget < 1:
            raise InputError(f"{where} autoscale_headroom_budget must be a positive int")
        if type(autoscale_units) is not int or autoscale_units < 0:
            raise InputError(f"{where} autoscale_headroom_units must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            health_rate >= health_budget
            and revision_lag <= revision_ceiling
            and autoscale_units >= autoscale_budget
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Northflank per-service deployment readiness contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed service rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "health_check_shortfall" and health_rate >= health_budget:
                raise InputError(
                    f"{where} health_check_shortfall requires health_check_pass_rate_milli "
                    "below budget"
                )
            if gap_verdict == "revision_lag_spike" and not (
                health_rate >= health_budget and revision_lag > revision_ceiling
            ):
                raise InputError(
                    f"{where} revision_lag_spike requires health budget met with "
                    "revision_lag_ms above revision_lag_ceiling_ms"
                )
            if gap_verdict == "autoscale_ceiling" and not (
                health_rate >= health_budget
                and revision_lag <= revision_ceiling
                and autoscale_units < autoscale_budget
            ):
                raise InputError(
                    f"{where} autoscale_ceiling requires health and revision budgets met with "
                    "autoscale_headroom_units below autoscale_headroom_budget"
                )
        entry: dict[str, Any] = {
            "service_key": service_key.strip(),
            "health_check_pass_rate_budget_milli": health_budget,
            "health_check_pass_rate_milli": health_rate,
            "revision_lag_ceiling_ms": revision_ceiling,
            "revision_lag_ms": revision_lag,
            "autoscale_headroom_budget": autoscale_budget,
            "autoscale_headroom_units": autoscale_units,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        services.append(entry)
    if passed_seen != services_passed:
        raise InputError(
            "northflank portable summary services_passed must match passed service rows"
        )
    expected_shortfall = service_count - services_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "northflank portable summary readiness_shortfall_count must equal failed services"
        )
    should_fail = services_passed != service_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "northflank portable summary gate_verdict pass requires every service ready"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("northflank portable summary gate_verdict fail requires service gaps")
    return {
        "run_id": run_id.strip(),
        "project_id": project_id.strip(),
        "deploy_env": deploy_env.strip(),
        "region": region.strip(),
        "northflank_schema": _NORTHFLANK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "service_count": service_count,
            "services_passed": services_passed,
            "readiness_shortfall_count": shortfall_count,
        },
        "service_results": services,
    }


def relai_audit_from_northflank_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_northflank_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["service_results"]:
        if row["passed"]:
            continue
        key = row["service_key"]
        findings.append({
            "id": f"northflank_{key}"[:80],
            "kind": "risk",
            "pattern": f"northflank:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable northflank.service_rollup/v1 from Northflank deploy/service "
                "distill; no live Northflank traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "northflank_service_gap",
                "redacted_text": (
                    f"project={validated['project_id'][:20]}; "
                    f"env={validated['deploy_env'][:16]}; "
                    f"region={validated['region'][:16]}; "
                    f"health_milli={row['health_check_pass_rate_milli']}/"
                    f"{row['health_check_pass_rate_budget_milli']}; "
                    f"rev_ms={row['revision_lag_ms']}/{row['revision_lag_ceiling_ms']}; "
                    f"autoscale={row['autoscale_headroom_units']}/"
                    f"{row['autoscale_headroom_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.northflank-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"northflank portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.northflank-discover-import",
        "benchmark_id": (
            f"northflank:{validated['project_id']}:{validated['deploy_env']}:"
            f"{validated['region']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Northflank per-service deployment readiness before ship; "
            "each service_key needs health_check_pass_rate_milli budget, "
            "revision_lag_ms within revision_lag_ceiling_ms, and autoscale_headroom_units "
            "budget — not RunPod pod GPU rollups, Modal function quotas, or Daytona "
            "workspace port reachability."
        ),
        "findings": findings,
    }