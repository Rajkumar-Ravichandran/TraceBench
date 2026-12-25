"""Import portable Modal per-function invocation rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MODAL_SCHEMA = "modal.function_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "cold_start_spike",
    "gpu_quota_shortfall",
    "concurrency_ceiling",
    "inconclusive",
})


def load_modal_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("modal portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("modal portable summary schema_version must be 1")
    report_schema = value.get("modal_schema", _MODAL_SCHEMA)
    if report_schema != _MODAL_SCHEMA:
        raise InputError(f"modal portable summary modal_schema must be {_MODAL_SCHEMA!r}")
    run_id = value.get("run_id")
    app_id = value.get("app_id")
    deploy_env = value.get("deploy_env")
    runtime_profile = value.get("runtime_profile")
    for label, field in (
        ("run_id", run_id),
        ("app_id", app_id),
        ("deploy_env", deploy_env),
        ("runtime_profile", runtime_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"modal portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("modal portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("modal portable summary summary.gate_verdict must be pass or fail")
    concurrent_invocations_ceiling = summary.get("concurrent_invocations_ceiling")
    if type(concurrent_invocations_ceiling) is not int or concurrent_invocations_ceiling < 1:
        raise InputError(
            "modal portable summary summary.concurrent_invocations_ceiling "
            "must be a positive int"
        )
    for key in ("function_count", "functions_passed", "readiness_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"modal portable summary summary.{key} must be a non-negative int")
    function_count = summary["function_count"]
    functions_passed = summary["functions_passed"]
    shortfall_count = summary["readiness_shortfall_count"]
    raw_rows = value.get("function_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("modal portable summary function_results must be a non-empty array")
    if len(raw_rows) != function_count:
        raise InputError(
            "modal portable summary function_results length must match summary.function_count"
        )
    functions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    ceiling = concurrent_invocations_ceiling
    for index, row in enumerate(raw_rows, start=1):
        where = f"modal portable summary function_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        function_key = row.get("function_key")
        cold_start_budget_ms = row.get("cold_start_budget_ms")
        cold_start_p99_ms = row.get("cold_start_p99_ms")
        quota_headroom_budget = row.get("quota_headroom_budget")
        quota_headroom_units = row.get("quota_headroom_units")
        concurrent_peak = row.get("concurrent_peak")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(function_key, str) or not function_key.strip():
            raise InputError(f"{where} function_key must be a non-empty string")
        if function_key in seen:
            raise InputError(f"duplicate function_key {function_key!r}")
        seen.add(function_key)
        if type(cold_start_budget_ms) is not int or cold_start_budget_ms < 1:
            raise InputError(f"{where} cold_start_budget_ms must be a positive int")
        if type(cold_start_p99_ms) is not int or cold_start_p99_ms < 0:
            raise InputError(f"{where} cold_start_p99_ms must be a non-negative int")
        if type(quota_headroom_budget) is not int or quota_headroom_budget < 1:
            raise InputError(f"{where} quota_headroom_budget must be a positive int")
        if type(quota_headroom_units) is not int or quota_headroom_units < 0:
            raise InputError(f"{where} quota_headroom_units must be a non-negative int")
        if type(concurrent_peak) is not int or concurrent_peak < 0:
            raise InputError(f"{where} concurrent_peak must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            quota_headroom_units >= quota_headroom_budget
            and cold_start_p99_ms <= cold_start_budget_ms
            and concurrent_peak <= ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Modal per-function invocation readiness contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed function rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "gpu_quota_shortfall" and quota_headroom_units >= quota_headroom_budget:
                raise InputError(
                    f"{where} gpu_quota_shortfall requires quota_headroom_units below budget"
                )
            if gap_verdict == "cold_start_spike" and not (
                quota_headroom_units >= quota_headroom_budget
                and cold_start_p99_ms > cold_start_budget_ms
            ):
                raise InputError(
                    f"{where} cold_start_spike requires quota budget met with "
                    "cold_start_p99_ms above cold_start_budget_ms"
                )
            if gap_verdict == "concurrency_ceiling" and not (
                concurrent_peak > ceiling
                and quota_headroom_units >= quota_headroom_budget
                and cold_start_p99_ms <= cold_start_budget_ms
            ):
                raise InputError(
                    f"{where} concurrency_ceiling requires concurrent_peak above ceiling "
                    "with quota and cold-start budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "function_key": function_key.strip(),
            "cold_start_budget_ms": cold_start_budget_ms,
            "cold_start_p99_ms": cold_start_p99_ms,
            "quota_headroom_budget": quota_headroom_budget,
            "quota_headroom_units": quota_headroom_units,
            "concurrent_peak": concurrent_peak,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        functions.append(entry)
    if passed_seen != functions_passed:
        raise InputError(
            "modal portable summary functions_passed must match passed function rows"
        )
    expected_shortfall = function_count - functions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "modal portable summary readiness_shortfall_count must equal failed functions"
        )
    should_fail = functions_passed != function_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("modal portable summary gate_verdict pass requires every function ready")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("modal portable summary gate_verdict fail requires function gaps")
    return {
        "run_id": run_id.strip(),
        "app_id": app_id.strip(),
        "deploy_env": deploy_env.strip(),
        "runtime_profile": runtime_profile.strip(),
        "modal_schema": _MODAL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "concurrent_invocations_ceiling": ceiling,
            "function_count": function_count,
            "functions_passed": functions_passed,
            "readiness_shortfall_count": shortfall_count,
        },
        "function_results": functions,
    }


def relai_audit_from_modal_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_modal_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["concurrent_invocations_ceiling"]
    for row in validated["function_results"]:
        if row["passed"]:
            continue
        key = row["function_key"]
        findings.append({
            "id": f"modal_{key}"[:80],
            "kind": "risk",
            "pattern": f"modal:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable modal.function_rollup/v1 from modal-labs/modal serverless "
                "function distill; no live Modal traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "modal_function_gap",
                "redacted_text": (
                    f"app={validated['app_id'][:20]}; "
                    f"env={validated['deploy_env'][:16]}; "
                    f"profile={validated['runtime_profile'][:24]}; "
                    f"cold_ms={row['cold_start_p99_ms']}/{row['cold_start_budget_ms']}; "
                    f"quota={row['quota_headroom_units']}/{row['quota_headroom_budget']}; "
                    f"concurrent={row['concurrent_peak']}/{ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.modal-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"modal portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.modal-discover-import",
        "benchmark_id": (
            f"modal:{validated['app_id']}:{validated['deploy_env']}:"
            f"{validated['runtime_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Modal per-function invocation readiness before ship; "
            "each function_key needs GPU/CPU quota_headroom budget, cold_start_p99_ms "
            "within cold_start_budget_ms, and concurrent_peak under the app "
            "concurrent_invocations_ceiling — not e2b sandbox resource kinds or "
            "Daytona workspace port reachability."
        ),
        "findings": findings,
    }