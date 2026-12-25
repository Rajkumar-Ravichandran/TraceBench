"""Import portable Daytona per-workspace service reachability rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_DAYTONA_SCHEMA = "daytona.workspace_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "port_shortfall",
    "sync_miss_spike",
    "workspace_ceiling",
    "inconclusive",
})


def load_daytona_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("daytona portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("daytona portable summary schema_version must be 1")
    report_schema = value.get("daytona_schema", _DAYTONA_SCHEMA)
    if report_schema != _DAYTONA_SCHEMA:
        raise InputError(f"daytona portable summary daytona_schema must be {_DAYTONA_SCHEMA!r}")
    run_id = value.get("run_id")
    workspace_id = value.get("workspace_id")
    image_profile = value.get("image_profile")
    region = value.get("region")
    for label, field in (
        ("run_id", run_id),
        ("workspace_id", workspace_id),
        ("image_profile", image_profile),
        ("region", region),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"daytona portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("daytona portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("daytona portable summary summary.gate_verdict must be pass or fail")
    ports_open_ceiling = summary.get("ports_open_ceiling")
    if type(ports_open_ceiling) is not int or ports_open_ceiling < 1:
        raise InputError(
            "daytona portable summary summary.ports_open_ceiling must be a positive int"
        )
    for key in ("service_count", "services_passed", "reachability_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"daytona portable summary summary.{key} must be a non-negative int")
    service_count = summary["service_count"]
    services_passed = summary["services_passed"]
    shortfall_count = summary["reachability_shortfall_count"]
    raw_rows = value.get("service_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("daytona portable summary service_results must be a non-empty array")
    if len(raw_rows) != service_count:
        raise InputError(
            "daytona portable summary service_results length must match summary.service_count"
        )
    services: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"daytona portable summary service_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        service_key = row.get("service_key")
        ports_budget = row.get("ports_budget")
        ports_open = row.get("ports_open")
        sync_targets_budget = row.get("sync_targets_budget")
        sync_targets_reached = row.get("sync_targets_reached")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(service_key, str) or not service_key.strip():
            raise InputError(f"{where} service_key must be a non-empty string")
        if service_key in seen:
            raise InputError(f"duplicate service_key {service_key!r}")
        seen.add(service_key)
        if type(ports_budget) is not int or ports_budget < 1:
            raise InputError(f"{where} ports_budget must be a positive int")
        if type(ports_open) is not int or ports_open < 0:
            raise InputError(f"{where} ports_open must be a non-negative int")
        if type(sync_targets_budget) is not int or sync_targets_budget < 1:
            raise InputError(f"{where} sync_targets_budget must be a positive int")
        if type(sync_targets_reached) is not int or sync_targets_reached < 0:
            raise InputError(f"{where} sync_targets_reached must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            ports_open >= ports_budget
            and sync_targets_reached >= sync_targets_budget
            and ports_open <= ports_open_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Daytona per-workspace service reachability contract"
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
            if gap_verdict == "port_shortfall" and ports_open >= ports_budget:
                raise InputError(f"{where} port_shortfall requires ports_open below ports_budget")
            if gap_verdict == "sync_miss_spike" and not (
                ports_open >= ports_budget and sync_targets_reached < sync_targets_budget
            ):
                raise InputError(
                    f"{where} sync_miss_spike requires port budget met with sync_targets_reached "
                    "below sync_targets_budget"
                )
            if gap_verdict == "workspace_ceiling" and not (
                ports_open > ports_open_ceiling
                and ports_open >= ports_budget
                and sync_targets_reached >= sync_targets_budget
            ):
                raise InputError(
                    f"{where} workspace_ceiling requires ports_open above ceiling with "
                    "port and sync budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "service_key": service_key.strip(),
            "ports_budget": ports_budget,
            "ports_open": ports_open,
            "sync_targets_budget": sync_targets_budget,
            "sync_targets_reached": sync_targets_reached,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        services.append(entry)
    if passed_seen != services_passed:
        raise InputError("daytona portable summary services_passed must match passed service rows")
    expected_shortfall = service_count - services_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "daytona portable summary reachability_shortfall_count must equal failed services"
        )
    should_fail = services_passed != service_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("daytona portable summary gate_verdict pass requires every service reachable")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("daytona portable summary gate_verdict fail requires service gaps")
    return {
        "run_id": run_id.strip(),
        "workspace_id": workspace_id.strip(),
        "image_profile": image_profile.strip(),
        "region": region.strip(),
        "daytona_schema": _DAYTONA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "ports_open_ceiling": ports_open_ceiling,
            "service_count": service_count,
            "services_passed": services_passed,
            "reachability_shortfall_count": shortfall_count,
        },
        "service_results": services,
    }


def relai_audit_from_daytona_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_daytona_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["ports_open_ceiling"]
    for row in validated["service_results"]:
        if row["passed"]:
            continue
        key = row["service_key"]
        findings.append({
            "id": f"daytona_{key}"[:80],
            "kind": "risk",
            "pattern": f"daytona:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable daytona.workspace_rollup/v1 from daytonaio/daytona dev-workspace "
                "distill; no live Daytona traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "daytona_service_gap",
                "redacted_text": (
                    f"workspace={validated['workspace_id'][:20]}; "
                    f"image={validated['image_profile'][:24]}; "
                    f"region={validated['region'][:16]}; "
                    f"ports={row['ports_open']}/{row['ports_budget']}; "
                    f"sync={row['sync_targets_reached']}/{row['sync_targets_budget']}; "
                    f"ceiling={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.daytona-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"daytona portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.daytona-discover-import",
        "benchmark_id": (
            f"daytona:{validated['workspace_id']}:{validated['image_profile']}:"
            f"{validated['region']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Daytona per-workspace service reachability before ship; "
            "each service_key needs ports_open budget and sync_targets_reached satisfaction "
            "under the workspace ports_open ceiling — not e2b sandbox resource kinds."
        ),
        "findings": findings,
    }