"""Import portable RunPod per-pod GPU rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RUNPOD_SCHEMA = "runpod.pod_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "gpu_util_shortfall",
    "queue_wait_spike",
    "endpoint_cold_start",
    "inconclusive",
})


def load_runpod_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("runpod portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("runpod portable summary schema_version must be 1")
    report_schema = value.get("runpod_schema", _RUNPOD_SCHEMA)
    if report_schema != _RUNPOD_SCHEMA:
        raise InputError(f"runpod portable summary runpod_schema must be {_RUNPOD_SCHEMA!r}")
    run_id = value.get("run_id")
    endpoint_id = value.get("endpoint_id")
    deploy_env = value.get("deploy_env")
    runtime_profile = value.get("runtime_profile")
    for label, field in (
        ("run_id", run_id),
        ("endpoint_id", endpoint_id),
        ("deploy_env", deploy_env),
        ("runtime_profile", runtime_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"runpod portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("runpod portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("runpod portable summary summary.gate_verdict must be pass or fail")
    for key in ("pod_count", "pods_passed", "readiness_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"runpod portable summary summary.{key} must be a non-negative int")
    pod_count = summary["pod_count"]
    pods_passed = summary["pods_passed"]
    shortfall_count = summary["readiness_shortfall_count"]
    raw_rows = value.get("pod_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("runpod portable summary pod_results must be a non-empty array")
    if len(raw_rows) != pod_count:
        raise InputError(
            "runpod portable summary pod_results length must match summary.pod_count"
        )
    pods: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"runpod portable summary pod_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        pod_key = row.get("pod_key")
        gpu_util_headroom_budget = row.get("gpu_util_headroom_budget")
        gpu_util_headroom_units = row.get("gpu_util_headroom_units")
        queue_wait_budget_ms = row.get("queue_wait_budget_ms")
        queue_wait_p99_ms = row.get("queue_wait_p99_ms")
        endpoint_cold_start_budget_ms = row.get("endpoint_cold_start_budget_ms")
        endpoint_cold_start_p99_ms = row.get("endpoint_cold_start_p99_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(pod_key, str) or not pod_key.strip():
            raise InputError(f"{where} pod_key must be a non-empty string")
        if pod_key in seen:
            raise InputError(f"duplicate pod_key {pod_key!r}")
        seen.add(pod_key)
        if type(gpu_util_headroom_budget) is not int or gpu_util_headroom_budget < 1:
            raise InputError(f"{where} gpu_util_headroom_budget must be a positive int")
        if type(gpu_util_headroom_units) is not int or gpu_util_headroom_units < 0:
            raise InputError(f"{where} gpu_util_headroom_units must be a non-negative int")
        if type(queue_wait_budget_ms) is not int or queue_wait_budget_ms < 1:
            raise InputError(f"{where} queue_wait_budget_ms must be a positive int")
        if type(queue_wait_p99_ms) is not int or queue_wait_p99_ms < 0:
            raise InputError(f"{where} queue_wait_p99_ms must be a non-negative int")
        if type(endpoint_cold_start_budget_ms) is not int or endpoint_cold_start_budget_ms < 1:
            raise InputError(f"{where} endpoint_cold_start_budget_ms must be a positive int")
        if type(endpoint_cold_start_p99_ms) is not int or endpoint_cold_start_p99_ms < 0:
            raise InputError(f"{where} endpoint_cold_start_p99_ms must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            gpu_util_headroom_units >= gpu_util_headroom_budget
            and queue_wait_p99_ms <= queue_wait_budget_ms
            and endpoint_cold_start_p99_ms <= endpoint_cold_start_budget_ms
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match RunPod per-pod GPU utilization readiness contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed pod rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "gpu_util_shortfall" and (
                gpu_util_headroom_units >= gpu_util_headroom_budget
            ):
                raise InputError(
                    f"{where} gpu_util_shortfall requires gpu_util_headroom_units below budget"
                )
            if gap_verdict == "queue_wait_spike" and not (
                gpu_util_headroom_units >= gpu_util_headroom_budget
                and queue_wait_p99_ms > queue_wait_budget_ms
            ):
                raise InputError(
                    f"{where} queue_wait_spike requires GPU headroom budget met with "
                    "queue_wait_p99_ms above queue_wait_budget_ms"
                )
            if gap_verdict == "endpoint_cold_start" and not (
                gpu_util_headroom_units >= gpu_util_headroom_budget
                and queue_wait_p99_ms <= queue_wait_budget_ms
                and endpoint_cold_start_p99_ms > endpoint_cold_start_budget_ms
            ):
                raise InputError(
                    f"{where} endpoint_cold_start requires GPU and queue budgets met with "
                    "endpoint_cold_start_p99_ms above endpoint_cold_start_budget_ms"
                )
        entry: dict[str, Any] = {
            "pod_key": pod_key.strip(),
            "gpu_util_headroom_budget": gpu_util_headroom_budget,
            "gpu_util_headroom_units": gpu_util_headroom_units,
            "queue_wait_budget_ms": queue_wait_budget_ms,
            "queue_wait_p99_ms": queue_wait_p99_ms,
            "endpoint_cold_start_budget_ms": endpoint_cold_start_budget_ms,
            "endpoint_cold_start_p99_ms": endpoint_cold_start_p99_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        pods.append(entry)
    if passed_seen != pods_passed:
        raise InputError("runpod portable summary pods_passed must match passed pod rows")
    expected_shortfall = pod_count - pods_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "runpod portable summary readiness_shortfall_count must equal failed pods"
        )
    should_fail = pods_passed != pod_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("runpod portable summary gate_verdict pass requires every pod ready")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("runpod portable summary gate_verdict fail requires pod gaps")
    return {
        "run_id": run_id.strip(),
        "endpoint_id": endpoint_id.strip(),
        "deploy_env": deploy_env.strip(),
        "runtime_profile": runtime_profile.strip(),
        "runpod_schema": _RUNPOD_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "pod_count": pod_count,
            "pods_passed": pods_passed,
            "readiness_shortfall_count": shortfall_count,
        },
        "pod_results": pods,
    }


def relai_audit_from_runpod_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_runpod_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["pod_results"]:
        if row["passed"]:
            continue
        key = row["pod_key"]
        findings.append({
            "id": f"runpod_{key}"[:80],
            "kind": "risk",
            "pattern": f"runpod:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable runpod.pod_rollup/v1 from runpod/runpod-python GPU cloud "
                "endpoint distill; no live RunPod traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "runpod_pod_gap",
                "redacted_text": (
                    f"endpoint={validated['endpoint_id'][:20]}; "
                    f"env={validated['deploy_env'][:16]}; "
                    f"profile={validated['runtime_profile'][:24]}; "
                    f"gpu_util={row['gpu_util_headroom_units']}/"
                    f"{row['gpu_util_headroom_budget']}; "
                    f"queue_ms={row['queue_wait_p99_ms']}/{row['queue_wait_budget_ms']}; "
                    f"cold_ms={row['endpoint_cold_start_p99_ms']}/"
                    f"{row['endpoint_cold_start_budget_ms']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.runpod-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"runpod portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.runpod-discover-import",
        "benchmark_id": (
            f"runpod:{validated['endpoint_id']}:{validated['deploy_env']}:"
            f"{validated['runtime_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest RunPod per-pod GPU utilization readiness before ship; "
            "each pod_key needs gpu_util_headroom_units budget, queue_wait_p99_ms "
            "within queue_wait_budget_ms, and endpoint_cold_start_p99_ms within "
            "endpoint_cold_start_budget_ms — not Modal function cold-start quotas, "
            "e2b sandbox resource kinds, or Daytona workspace port reachability."
        ),
        "findings": findings,
    }