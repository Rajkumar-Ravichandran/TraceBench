"""Import portable LlamaIndex workflow-step rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LLAMA_INDEX_SCHEMA = "llama_index.workflow_step_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "step_shortfall",
    "retrieval_miss_spike",
    "rerank_floor",
    "inconclusive",
})


def load_llama_index_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("llama_index portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("llama_index portable summary schema_version must be 1")
    report_schema = value.get("llama_index_schema", _LLAMA_INDEX_SCHEMA)
    if report_schema != _LLAMA_INDEX_SCHEMA:
        raise InputError(
            f"llama_index portable summary llama_index_schema must be {_LLAMA_INDEX_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    workflow_id = value.get("workflow_id")
    index_profile = value.get("index_profile")
    tenant_id = value.get("tenant_id")
    for label, field in (
        ("run_id", run_id),
        ("workflow_id", workflow_id),
        ("index_profile", index_profile),
        ("tenant_id", tenant_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"llama_index portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("llama_index portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("llama_index portable summary summary.gate_verdict must be pass or fail")
    max_retrieval_misses = summary.get("max_retrieval_misses", 0)
    max_rerank_drops = summary.get("max_rerank_drops", 2)
    if type(max_retrieval_misses) is not int or max_retrieval_misses < 0:
        raise InputError(
            "llama_index portable summary summary.max_retrieval_misses must be a non-negative int"
        )
    if type(max_rerank_drops) is not int or max_rerank_drops < 0:
        raise InputError(
            "llama_index portable summary summary.max_rerank_drops must be a non-negative int"
        )
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"llama_index portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("workflow_step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("llama_index portable summary workflow_step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "llama_index portable summary workflow_step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"llama_index portable summary workflow_step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        steps_required = row.get("steps_required")
        steps_executed = row.get("steps_executed")
        retrieval_misses = row.get("retrieval_misses")
        rerank_drops = row.get("rerank_drops")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(steps_required) is not int or steps_required < 1:
            raise InputError(f"{where} steps_required must be a positive int")
        if type(steps_executed) is not int or steps_executed < 0:
            raise InputError(f"{where} steps_executed must be a non-negative int")
        if type(retrieval_misses) is not int or retrieval_misses < 0:
            raise InputError(f"{where} retrieval_misses must be a non-negative int")
        if type(rerank_drops) is not int or rerank_drops < 0:
            raise InputError(f"{where} rerank_drops must be a non-negative int")
        if steps_executed > steps_required:
            raise InputError(f"{where} steps_executed cannot exceed steps_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            steps_executed == steps_required
            and retrieval_misses <= max_retrieval_misses
            and rerank_drops <= max_rerank_drops
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match llama_index workflow-step RAG contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_shortfall" and steps_executed >= steps_required:
                raise InputError(f"{where} step_shortfall requires steps_executed < steps_required")
            if gap_verdict == "retrieval_miss_spike" and retrieval_misses <= max_retrieval_misses:
                raise InputError(
                    f"{where} retrieval_miss_spike requires retrieval_misses above max_retrieval_misses"
                )
            if gap_verdict == "rerank_floor" and rerank_drops <= max_rerank_drops:
                raise InputError(f"{where} rerank_floor requires rerank_drops above max_rerank_drops")
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "steps_required": steps_required,
            "steps_executed": steps_executed,
            "retrieval_misses": retrieval_misses,
            "rerank_drops": rerank_drops,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError("llama_index portable summary steps_passed must match passed workflow-step rows")
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError("llama_index portable summary coverage_shortfall_count must equal failed steps")
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("llama_index portable summary gate_verdict pass requires every workflow step covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("llama_index portable summary gate_verdict fail requires workflow-step gaps")
    return {
        "run_id": run_id.strip(),
        "workflow_id": workflow_id.strip(),
        "index_profile": index_profile.strip(),
        "tenant_id": tenant_id.strip(),
        "llama_index_schema": _LLAMA_INDEX_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_retrieval_misses": max_retrieval_misses,
            "max_rerank_drops": max_rerank_drops,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "workflow_step_results": steps,
    }


def relai_audit_from_llama_index_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_llama_index_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_retrieval = validated["summary"]["max_retrieval_misses"]
    max_rerank = validated["summary"]["max_rerank_drops"]
    for row in validated["workflow_step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"li_{key}"[:80],
            "kind": "risk",
            "pattern": f"llama_index:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable llama_index.workflow_step_rollup/v1 from LlamaIndex agentic RAG run distill; "
                "no live llama_index traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "workflow_step_gap",
                "redacted_text": (
                    f"workflow={validated['workflow_id']}; profile={validated['index_profile']}; "
                    f"tenant={validated['tenant_id'][:24]}; "
                    f"steps={row['steps_executed']}/{row['steps_required']}; "
                    f"retrieval_miss={row['retrieval_misses']}/{max_retrieval}; "
                    f"rerank_drop={row['rerank_drops']}/{max_rerank}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.llama-index-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"llama_index portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.llama-index-discover-import",
        "benchmark_id": (
            f"llama_index:{validated['workflow_id']}:{validated['index_profile']}:"
            f"{validated['tenant_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LlamaIndex per-workflow-step RAG coverage before ship; "
            "each agentic workflow needs full step budget, zero retrieval-miss spike, and rerank floor — "
            "not LangGraph node interrupts, AutoGen chat turns, or crewAI task delegation."
        ),
        "findings": findings,
    }