"""Import portable Haystack RAG pipeline rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_HAYSTACK_SCHEMA = "haystack.pipeline_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "retrieval_shortfall",
    "context_overrun",
    "faithfulness_ceiling",
    "inconclusive",
})


def load_haystack_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("haystack portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("haystack portable summary schema_version must be 1")
    report_schema = value.get("haystack_schema", _HAYSTACK_SCHEMA)
    if report_schema != _HAYSTACK_SCHEMA:
        raise InputError(
            f"haystack portable summary haystack_schema must be {_HAYSTACK_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    pipeline_id = value.get("pipeline_id")
    model_id = value.get("model_id")
    index_profile = value.get("index_profile")
    for label, field in (
        ("run_id", run_id),
        ("pipeline_id", pipeline_id),
        ("model_id", model_id),
        ("index_profile", index_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"haystack portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("haystack portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("haystack portable summary summary.gate_verdict must be pass or fail")
    min_faithfulness_bps = summary.get("min_faithfulness_bps", 8500)
    if type(min_faithfulness_bps) is not int or not 0 <= min_faithfulness_bps <= 10000:
        raise InputError(
            "haystack portable summary summary.min_faithfulness_bps must be an int 0–10000"
        )
    for key in ("component_count", "components_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"haystack portable summary summary.{key} must be a non-negative int")
    component_count = summary["component_count"]
    components_passed = summary["components_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("component_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("haystack portable summary component_results must be a non-empty array")
    if len(raw_rows) != component_count:
        raise InputError(
            "haystack portable summary component_results length must match summary.component_count"
        )
    components: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"haystack portable summary component_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        component_key = row.get("component_key")
        retrievals_required = row.get("retrievals_required")
        retrievals_hit = row.get("retrievals_hit")
        context_tokens_budget = row.get("context_tokens_budget")
        context_tokens_used = row.get("context_tokens_used")
        faithfulness_bps = row.get("faithfulness_bps")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(component_key, str) or not component_key.strip():
            raise InputError(f"{where} component_key must be a non-empty string")
        if component_key in seen:
            raise InputError(f"duplicate component_key {component_key!r}")
        seen.add(component_key)
        if type(retrievals_required) is not int or retrievals_required < 1:
            raise InputError(f"{where} retrievals_required must be a positive int")
        if type(retrievals_hit) is not int or retrievals_hit < 0:
            raise InputError(f"{where} retrievals_hit must be a non-negative int")
        if type(context_tokens_budget) is not int or context_tokens_budget < 1:
            raise InputError(f"{where} context_tokens_budget must be a positive int")
        if type(context_tokens_used) is not int or context_tokens_used < 0:
            raise InputError(f"{where} context_tokens_used must be a non-negative int")
        if type(faithfulness_bps) is not int or not 0 <= faithfulness_bps <= 10000:
            raise InputError(f"{where} faithfulness_bps must be an int 0–10000")
        if retrievals_hit > retrievals_required:
            raise InputError(f"{where} retrievals_hit cannot exceed retrievals_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            retrievals_hit == retrievals_required
            and context_tokens_used <= context_tokens_budget
            and faithfulness_bps >= min_faithfulness_bps
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match haystack RAG pipeline component contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed components must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "retrieval_shortfall" and retrievals_hit >= retrievals_required:
                raise InputError(f"{where} retrieval_shortfall requires hit < required")
            if gap_verdict == "context_overrun" and context_tokens_used <= context_tokens_budget:
                raise InputError(
                    f"{where} context_overrun requires context_tokens_used above budget"
                )
            if (
                gap_verdict == "faithfulness_ceiling"
                and faithfulness_bps >= min_faithfulness_bps
            ):
                raise InputError(
                    f"{where} faithfulness_ceiling requires faithfulness_bps below "
                    "min_faithfulness_bps"
                )
        entry: dict[str, Any] = {
            "component_key": component_key.strip(),
            "retrievals_required": retrievals_required,
            "retrievals_hit": retrievals_hit,
            "context_tokens_budget": context_tokens_budget,
            "context_tokens_used": context_tokens_used,
            "faithfulness_bps": faithfulness_bps,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        components.append(entry)
    if passed_seen != components_passed:
        raise InputError(
            "haystack portable summary components_passed must match passed component rows"
        )
    expected_shortfall = component_count - components_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "haystack portable summary coverage_shortfall_count must equal failed components"
        )
    should_fail = components_passed != component_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "haystack portable summary gate_verdict pass requires every pipeline component covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("haystack portable summary gate_verdict fail requires pipeline gaps")
    return {
        "run_id": run_id.strip(),
        "pipeline_id": pipeline_id.strip(),
        "model_id": model_id.strip(),
        "index_profile": index_profile.strip(),
        "haystack_schema": _HAYSTACK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_faithfulness_bps": min_faithfulness_bps,
            "component_count": component_count,
            "components_passed": components_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "component_results": components,
    }


def relai_audit_from_haystack_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_haystack_portable_summary(report)
    findings: list[dict[str, Any]] = []
    min_faith = validated["summary"]["min_faithfulness_bps"]
    for row in validated["component_results"]:
        if row["passed"]:
            continue
        key = row["component_key"]
        findings.append({
            "id": f"haystack_{key}"[:80],
            "kind": "risk",
            "pattern": f"haystack:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable haystack.pipeline_rollup/v1 from deepset Haystack RAG pipeline distill; "
                "no live Haystack index traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "haystack_pipeline_gap",
                "redacted_text": (
                    f"pipeline={validated['pipeline_id']}; model={validated['model_id']}; "
                    f"index={validated['index_profile'][:24]}; "
                    f"retrievals={row['retrievals_hit']}/{row['retrievals_required']}; "
                    f"context_tokens={row['context_tokens_used']}/{row['context_tokens_budget']}; "
                    f"faithfulness_bps={row['faithfulness_bps']}/{min_faith}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.haystack-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"haystack portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.haystack-discover-import",
        "benchmark_id": (
            f"haystack:{validated['pipeline_id']}:{validated['model_id']}:"
            f"{validated['index_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Haystack per-pipeline-component RAG coverage before ship; "
            "each component needs retrieval hits, context token budget, and faithfulness floor — "
            "not LMDeploy inference pipeline stages, LlamaIndex workflow steps, or Ragas sample metrics."
        ),
        "findings": findings,
    }