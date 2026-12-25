"""Import portable Ollama model-layer pull rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OLLAMA_SCHEMA = "ollama.pull_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pull_shortfall",
    "disk_overrun",
    "startup_latency_ceiling",
    "inconclusive",
})


def load_ollama_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("ollama portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("ollama portable summary schema_version must be 1")
    report_schema = value.get("ollama_schema", _OLLAMA_SCHEMA)
    if report_schema != _OLLAMA_SCHEMA:
        raise InputError(
            f"ollama portable summary ollama_schema must be {_OLLAMA_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    host_id = value.get("host_id")
    model_tag = value.get("model_tag")
    runtime_profile = value.get("runtime_profile")
    for label, field in (
        ("run_id", run_id),
        ("host_id", host_id),
        ("model_tag", model_tag),
        ("runtime_profile", runtime_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"ollama portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("ollama portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("ollama portable summary summary.gate_verdict must be pass or fail")
    startup_latency_ceiling_ms = summary.get("startup_latency_ceiling_ms")
    if type(startup_latency_ceiling_ms) is not int or startup_latency_ceiling_ms < 1:
        raise InputError(
            "ollama portable summary summary.startup_latency_ceiling_ms must be a positive int"
        )
    for key in ("layer_count", "layers_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"ollama portable summary summary.{key} must be a non-negative int")
    layer_count = summary["layer_count"]
    layers_passed = summary["layers_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("layer_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("ollama portable summary layer_results must be a non-empty array")
    if len(raw_rows) != layer_count:
        raise InputError(
            "ollama portable summary layer_results length must match summary.layer_count"
        )
    layers: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"ollama portable summary layer_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        layer_key = row.get("layer_key")
        layers_required = row.get("layers_required")
        layers_pulled = row.get("layers_pulled")
        disk_mb_budget = row.get("disk_mb_budget")
        disk_mb_used = row.get("disk_mb_used")
        startup_latency_ms = row.get("startup_latency_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(layer_key, str) or not layer_key.strip():
            raise InputError(f"{where} layer_key must be a non-empty string")
        if layer_key in seen:
            raise InputError(f"duplicate layer_key {layer_key!r}")
        seen.add(layer_key)
        if type(layers_required) is not int or layers_required < 1:
            raise InputError(f"{where} layers_required must be a positive int")
        if type(layers_pulled) is not int or layers_pulled < 0:
            raise InputError(f"{where} layers_pulled must be a non-negative int")
        if type(disk_mb_budget) is not int or disk_mb_budget < 1:
            raise InputError(f"{where} disk_mb_budget must be a positive int")
        if type(disk_mb_used) is not int or disk_mb_used < 0:
            raise InputError(f"{where} disk_mb_used must be a non-negative int")
        if type(startup_latency_ms) is not int or startup_latency_ms < 0:
            raise InputError(f"{where} startup_latency_ms must be a non-negative int")
        if layers_pulled > layers_required:
            raise InputError(f"{where} layers_pulled cannot exceed layers_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            layers_pulled == layers_required
            and disk_mb_used <= disk_mb_budget
            and startup_latency_ms <= startup_latency_ceiling_ms
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Ollama model-layer pull contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed layers must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "pull_shortfall" and layers_pulled >= layers_required:
                raise InputError(f"{where} pull_shortfall requires layers_pulled below layers_required")
            if gap_verdict == "disk_overrun" and disk_mb_used <= disk_mb_budget:
                raise InputError(f"{where} disk_overrun requires disk_mb_used above disk_mb_budget")
            if (
                gap_verdict == "startup_latency_ceiling"
                and startup_latency_ms <= startup_latency_ceiling_ms
            ):
                raise InputError(
                    f"{where} startup_latency_ceiling requires startup_latency_ms above ceiling"
                )
        entry: dict[str, Any] = {
            "layer_key": layer_key.strip(),
            "layers_required": layers_required,
            "layers_pulled": layers_pulled,
            "disk_mb_budget": disk_mb_budget,
            "disk_mb_used": disk_mb_used,
            "startup_latency_ms": startup_latency_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        layers.append(entry)
    if passed_seen != layers_passed:
        raise InputError("ollama portable summary layers_passed must match passed layer rows")
    expected_shortfall = layer_count - layers_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "ollama portable summary coverage_shortfall_count must equal failed layers"
        )
    should_fail = layers_passed != layer_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "ollama portable summary gate_verdict pass requires every model layer pulled"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("ollama portable summary gate_verdict fail requires layer gaps")
    return {
        "run_id": run_id.strip(),
        "host_id": host_id.strip(),
        "model_tag": model_tag.strip(),
        "runtime_profile": runtime_profile.strip(),
        "ollama_schema": _OLLAMA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "startup_latency_ceiling_ms": startup_latency_ceiling_ms,
            "layer_count": layer_count,
            "layers_passed": layers_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "layer_results": layers,
    }


def relai_audit_from_ollama_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_ollama_portable_summary(report)
    findings: list[dict[str, Any]] = []
    latency_ceiling = validated["summary"]["startup_latency_ceiling_ms"]
    for row in validated["layer_results"]:
        if row["passed"]:
            continue
        key = row["layer_key"]
        findings.append({
            "id": f"ollama_{key}"[:80],
            "kind": "risk",
            "pattern": f"ollama:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable ollama.pull_rollup/v1 from ollama/ollama local model pull & serve runtime; "
                "no live Ollama registry traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "ollama_layer_gap",
                "redacted_text": (
                    f"host={validated['host_id'][:24]}; "
                    f"tag={validated['model_tag'][:24]}; "
                    f"profile={validated['runtime_profile'][:24]}; "
                    f"layers={row['layers_pulled']}/{row['layers_required']}; "
                    f"disk={row['disk_mb_used']}/{row['disk_mb_budget']}mb; "
                    f"startup={row['startup_latency_ms']}/{latency_ceiling}ms; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.ollama-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"ollama portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.ollama-discover-import",
        "benchmark_id": (
            f"ollama:{validated['host_id']}:{validated['model_tag']}:"
            f"{validated['runtime_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Ollama per-model-layer pull coverage before ship; "
            "each layer needs blobs pulled, disk within budget, and serve startup within ceiling — "
            "not llama.cpp GGUF inference slot rows."
        ),
        "findings": findings,
    }