"""Import portable TensorRT-LLM engine build rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_TENSORRT_SCHEMA = "tensorrt_llm.engine_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "fusion_shortfall",
    "workspace_overrun",
    "build_latency_ceiling",
    "inconclusive",
})


def load_tensorrt_llm_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("tensorrt_llm portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("tensorrt_llm portable summary schema_version must be 1")
    report_schema = value.get("tensorrt_llm_schema", _TENSORRT_SCHEMA)
    if report_schema != _TENSORRT_SCHEMA:
        raise InputError(
            f"tensorrt_llm portable summary tensorrt_llm_schema must be {_TENSORRT_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    engine_id = value.get("engine_id")
    model_id = value.get("model_id")
    precision_profile = value.get("precision_profile")
    for label, field in (
        ("run_id", run_id),
        ("engine_id", engine_id),
        ("model_id", model_id),
        ("precision_profile", precision_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"tensorrt_llm portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("tensorrt_llm portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("tensorrt_llm portable summary summary.gate_verdict must be pass or fail")
    max_build_latency_ms = summary.get("max_build_latency_ms", 420000)
    if type(max_build_latency_ms) is not int or max_build_latency_ms < 1:
        raise InputError(
            "tensorrt_llm portable summary summary.max_build_latency_ms must be a positive int"
        )
    for key in ("build_count", "builds_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"tensorrt_llm portable summary summary.{key} must be a non-negative int")
    build_count = summary["build_count"]
    builds_passed = summary["builds_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("build_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("tensorrt_llm portable summary build_results must be a non-empty array")
    if len(raw_rows) != build_count:
        raise InputError(
            "tensorrt_llm portable summary build_results length must match summary.build_count"
        )
    builds: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"tensorrt_llm portable summary build_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        build_key = row.get("build_key")
        layers_required = row.get("layers_required")
        layers_fused = row.get("layers_fused")
        workspace_mb_budget = row.get("workspace_mb_budget")
        workspace_mb_peak = row.get("workspace_mb_peak")
        build_latency_ms = row.get("build_latency_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(build_key, str) or not build_key.strip():
            raise InputError(f"{where} build_key must be a non-empty string")
        if build_key in seen:
            raise InputError(f"duplicate build_key {build_key!r}")
        seen.add(build_key)
        if type(layers_required) is not int or layers_required < 1:
            raise InputError(f"{where} layers_required must be a positive int")
        if type(layers_fused) is not int or layers_fused < 0:
            raise InputError(f"{where} layers_fused must be a non-negative int")
        if type(workspace_mb_budget) is not int or workspace_mb_budget < 1:
            raise InputError(f"{where} workspace_mb_budget must be a positive int")
        if type(workspace_mb_peak) is not int or workspace_mb_peak < 0:
            raise InputError(f"{where} workspace_mb_peak must be a non-negative int")
        if type(build_latency_ms) is not int or build_latency_ms < 0:
            raise InputError(f"{where} build_latency_ms must be a non-negative int")
        if layers_fused > layers_required:
            raise InputError(f"{where} layers_fused cannot exceed layers_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            layers_fused == layers_required
            and workspace_mb_peak <= workspace_mb_budget
            and build_latency_ms <= max_build_latency_ms
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match tensorrt_llm engine build contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed builds must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "fusion_shortfall" and layers_fused >= layers_required:
                raise InputError(f"{where} fusion_shortfall requires fused < required")
            if gap_verdict == "workspace_overrun" and workspace_mb_peak <= workspace_mb_budget:
                raise InputError(
                    f"{where} workspace_overrun requires workspace_mb_peak above budget"
                )
            if gap_verdict == "build_latency_ceiling" and build_latency_ms <= max_build_latency_ms:
                raise InputError(
                    f"{where} build_latency_ceiling requires build_latency_ms above max"
                )
        entry: dict[str, Any] = {
            "build_key": build_key.strip(),
            "layers_required": layers_required,
            "layers_fused": layers_fused,
            "workspace_mb_budget": workspace_mb_budget,
            "workspace_mb_peak": workspace_mb_peak,
            "build_latency_ms": build_latency_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        builds.append(entry)
    if passed_seen != builds_passed:
        raise InputError("tensorrt_llm portable summary builds_passed must match passed build rows")
    expected_shortfall = build_count - builds_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "tensorrt_llm portable summary coverage_shortfall_count must equal failed builds"
        )
    should_fail = builds_passed != build_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "tensorrt_llm portable summary gate_verdict pass requires every engine build covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("tensorrt_llm portable summary gate_verdict fail requires build gaps")
    return {
        "run_id": run_id.strip(),
        "engine_id": engine_id.strip(),
        "model_id": model_id.strip(),
        "precision_profile": precision_profile.strip(),
        "tensorrt_llm_schema": _TENSORRT_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_build_latency_ms": max_build_latency_ms,
            "build_count": build_count,
            "builds_passed": builds_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "build_results": builds,
    }


def relai_audit_from_tensorrt_llm_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_tensorrt_llm_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_latency = validated["summary"]["max_build_latency_ms"]
    for row in validated["build_results"]:
        if row["passed"]:
            continue
        key = row["build_key"]
        findings.append({
            "id": f"tensorrt_llm_{key}"[:80],
            "kind": "risk",
            "pattern": f"tensorrt_llm:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable tensorrt_llm.engine_rollup/v1 from NVIDIA TensorRT-LLM engine builds; "
                "no live TRT-LLM compile traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "tensorrt_llm_engine_gap",
                "redacted_text": (
                    f"engine={validated['engine_id']}; model={validated['model_id']}; "
                    f"profile={validated['precision_profile'][:24]}; "
                    f"layers={row['layers_fused']}/{row['layers_required']}; "
                    f"workspace_mb={row['workspace_mb_peak']}/{row['workspace_mb_budget']}; "
                    f"build_ms={row['build_latency_ms']}/{max_latency}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.tensorrt-llm-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"tensorrt_llm portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.tensorrt-llm-discover-import",
        "benchmark_id": (
            f"tensorrt_llm:{validated['engine_id']}:{validated['model_id']}:"
            f"{validated['precision_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest TensorRT-LLM per-engine-build coverage before ship; "
            "each build needs full layer fusion, workspace MB budget, and build latency ceiling — "
            "not Haystack RAG components, LMDeploy pipeline stages, or vLLM scheduler slots."
        ),
        "findings": findings,
    }