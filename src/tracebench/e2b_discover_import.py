"""Import portable E2B per-sandbox resource-kind rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_E2B_SCHEMA = "e2b.sandbox_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "resource_shortfall",
    "timeout_spike",
    "sandbox_ceiling",
    "inconclusive",
})


def load_e2b_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("e2b portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("e2b portable summary schema_version must be 1")
    report_schema = value.get("e2b_schema", _E2B_SCHEMA)
    if report_schema != _E2B_SCHEMA:
        raise InputError(f"e2b portable summary e2b_schema must be {_E2B_SCHEMA!r}")
    run_id = value.get("run_id")
    sandbox_id = value.get("sandbox_id")
    runtime_profile = value.get("runtime_profile")
    template_id = value.get("template_id")
    for label, field in (
        ("run_id", run_id),
        ("sandbox_id", sandbox_id),
        ("runtime_profile", runtime_profile),
        ("template_id", template_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"e2b portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("e2b portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("e2b portable summary summary.gate_verdict must be pass or fail")
    used_units_ceiling = summary.get("used_units_ceiling")
    if type(used_units_ceiling) is not int or used_units_ceiling < 1:
        raise InputError(
            "e2b portable summary summary.used_units_ceiling must be a positive int"
        )
    for key in ("kind_count", "kinds_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"e2b portable summary summary.{key} must be a non-negative int")
    kind_count = summary["kind_count"]
    kinds_passed = summary["kinds_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("resource_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("e2b portable summary resource_results must be a non-empty array")
    if len(raw_rows) != kind_count:
        raise InputError(
            "e2b portable summary resource_results length must match summary.kind_count"
        )
    resources: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"e2b portable summary resource_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        resource_kind = row.get("resource_kind")
        budget_units = row.get("budget_units")
        used_units = row.get("used_units")
        timeout_budget = row.get("timeout_budget")
        timeout_hits = row.get("timeout_hits")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(resource_kind, str) or not resource_kind.strip():
            raise InputError(f"{where} resource_kind must be a non-empty string")
        if resource_kind in seen:
            raise InputError(f"duplicate resource_kind {resource_kind!r}")
        seen.add(resource_kind)
        if type(budget_units) is not int or budget_units < 1:
            raise InputError(f"{where} budget_units must be a positive int")
        if type(used_units) is not int or used_units < 0:
            raise InputError(f"{where} used_units must be a non-negative int")
        if type(timeout_budget) is not int or timeout_budget < 1:
            raise InputError(f"{where} timeout_budget must be a positive int")
        if type(timeout_hits) is not int or timeout_hits < 0:
            raise InputError(f"{where} timeout_hits must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            used_units >= budget_units
            and timeout_hits <= timeout_budget
            and used_units <= used_units_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match E2B per-sandbox resource-kind utilization contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed resource rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "resource_shortfall" and used_units >= budget_units:
                raise InputError(f"{where} resource_shortfall requires used_units below budget")
            if gap_verdict == "timeout_spike" and not (
                used_units >= budget_units and timeout_hits > timeout_budget
            ):
                raise InputError(
                    f"{where} timeout_spike requires resource budget met with "
                    "timeout_hits above timeout_budget"
                )
            if gap_verdict == "sandbox_ceiling" and not (
                used_units > used_units_ceiling
                and used_units >= budget_units
                and timeout_hits <= timeout_budget
            ):
                raise InputError(
                    f"{where} sandbox_ceiling requires used_units above ceiling with "
                    "resource and timeout budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "resource_kind": resource_kind.strip(),
            "budget_units": budget_units,
            "used_units": used_units,
            "timeout_budget": timeout_budget,
            "timeout_hits": timeout_hits,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        resources.append(entry)
    if passed_seen != kinds_passed:
        raise InputError("e2b portable summary kinds_passed must match passed resource rows")
    expected_shortfall = kind_count - kinds_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "e2b portable summary coverage_shortfall_count must equal failed resource kinds"
        )
    should_fail = kinds_passed != kind_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("e2b portable summary gate_verdict pass requires every resource covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("e2b portable summary gate_verdict fail requires resource gaps")
    return {
        "run_id": run_id.strip(),
        "sandbox_id": sandbox_id.strip(),
        "runtime_profile": runtime_profile.strip(),
        "template_id": template_id.strip(),
        "e2b_schema": _E2B_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "used_units_ceiling": used_units_ceiling,
            "kind_count": kind_count,
            "kinds_passed": kinds_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "resource_results": resources,
    }


def relai_audit_from_e2b_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_e2b_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["used_units_ceiling"]
    for row in validated["resource_results"]:
        if row["passed"]:
            continue
        key = row["resource_kind"]
        findings.append({
            "id": f"e2b_{key}"[:80],
            "kind": "risk",
            "pattern": f"e2b:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable e2b.sandbox_rollup/v1 from e2b-dev E2B cloud-sandbox distill; "
                "no live E2B traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "e2b_resource_gap",
                "redacted_text": (
                    f"sandbox={validated['sandbox_id'][:20]}; "
                    f"runtime={validated['runtime_profile'][:24]}; "
                    f"template={validated['template_id'][:24]}; "
                    f"units={row['used_units']}/{row['budget_units']}; "
                    f"timeouts={row['timeout_hits']}/{row['timeout_budget']}; "
                    f"ceiling={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.e2b-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"e2b portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.e2b-discover-import",
        "benchmark_id": (
            f"e2b:{validated['sandbox_id']}:{validated['runtime_profile']}:"
            f"{validated['template_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest E2B per-sandbox resource-kind utilization before ship; "
            "each resource_kind needs used_units budget and timeout_hits satisfaction under "
            "the sandbox used_units ceiling — not OpenHands iteration actions or "
            "Composio connected-app actions."
        ),
        "findings": findings,
    }