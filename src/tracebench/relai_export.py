"""Redacted trace-audit bundles for RELAI agent-eval-loop discover workflows."""

from __future__ import annotations

from typing import Any

_MAX_EXCERPT = 240
_MAX_FINDINGS = 24


def _clip(text: str, *, limit: int = _MAX_EXCERPT) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def _call_excerpt(benchmark_case: dict[str, Any], strategy: str) -> str | None:
    strategies = benchmark_case.get("strategies") or {}
    payload = strategies.get(strategy) if isinstance(strategies, dict) else None
    if not isinstance(payload, dict):
        return None
    calls = payload.get("calls")
    if not isinstance(calls, list) or not calls:
        return None
    first = calls[0]
    return _clip(first) if isinstance(first, str) else None


def export_relai_trace_audit(
    report: dict[str, Any],
    benchmark: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Turn a context-benchmark report into a RELAI-friendly audit inventory."""
    cases_by_id = {case["id"]: case for case in report.get("cases", [])}
    benchmark_cases = {
        case["id"]: case for case in (benchmark or {}).get("cases", []) if isinstance(case, dict)
    }
    findings: list[dict[str, Any]] = []

    for failure in report.get("gate", {}).get("failures", []):
        case_id = failure["case_id"]
        strategy = failure["strategy"]
        case_report = cases_by_id.get(case_id, {})
        strategy_report = (case_report.get("strategies") or {}).get(strategy, {})
        excerpts: list[dict[str, str]] = []
        if strategy_report.get("missing_evidence"):
            for item in strategy_report["missing_evidence"][:3]:
                excerpts.append({"role": "missing_evidence", "redacted_text": _clip(str(item))})
        if strategy_report.get("retained_forbidden_content"):
            for item in strategy_report["retained_forbidden_content"][:3]:
                excerpts.append({"role": "retained_forbidden", "redacted_text": _clip(str(item))})
        bench_case = benchmark_cases.get(case_id)
        if bench_case is not None:
            call_text = _call_excerpt(bench_case, strategy)
            if call_text:
                excerpts.append({"role": "tool_output_sample", "redacted_text": call_text})
        findings.append({
            "id": f"gate-{failure['check']}-{case_id}-{strategy}",
            "kind": "risk",
            "pattern": failure["check"],
            "case_id": case_id,
            "strategy": strategy,
            "confidence": "high",
            "mechanism": (
                "Deterministic context gate failed on pinned tool-output benchmark; "
                "RELAI discover can treat this as a frozen regression scenario."
            ),
            "excerpts": excerpts or [{"role": "gate_metadata", "redacted_text": _clip(str(failure))}],
            "source": "tracebench.context_benchmark",
        })

    for case_report in report.get("cases", []):
        case_id = case_report["id"]
        baseline = case_report["baseline"]
        for name, strategy_report in (case_report.get("strategies") or {}).items():
            if name == baseline:
                continue
            missing = strategy_report.get("missing_evidence") or []
            retained_forbidden = strategy_report.get("retained_forbidden_content") or []
            if not missing and not retained_forbidden:
                continue
            if any(f["case_id"] == case_id and f["strategy"] == name for f in findings):
                continue
            findings.append({
                "id": f"contrast-{case_id}-{name}",
                "kind": "contrast",
                "pattern": "compression_side_effect",
                "case_id": case_id,
                "strategy": name,
                "confidence": "medium",
                "mechanism": (
                    "Baseline passed gates; alternate strategy shows dropped evidence or "
                    "forbidden retention — useful for eval design, not a ship blocker."
                ),
                "excerpts": [
                    {"role": "missing_evidence", "redacted_text": _clip(str(item))}
                    for item in missing[:2]
                ] + [
                    {"role": "retained_forbidden", "redacted_text": _clip(str(item))}
                    for item in retained_forbidden[:2]
                ],
                "source": "tracebench.context_benchmark",
            })
            if len(findings) >= _MAX_FINDINGS:
                break
        if len(findings) >= _MAX_FINDINGS:
            break

    priority = [item["id"] for item in findings if item["kind"] == "risk"][:8]
    priority.extend(
        item["id"] for item in findings if item["kind"] != "risk" and item["id"] not in priority
    )

    return {
        "schema_version": 1,
        "producer": "tracebench.context-relai-export",
        "benchmark_id": report.get("benchmark_id"),
        "baseline": report.get("baseline"),
        "gate_status": (report.get("gate") or {}).get("status"),
        "relai_discover_hint": (
            "Import as structured evidence for agent-eval-loop discover/trace-ingest. "
            "Pair with Harbor frozen evals for coding agents; keep TraceBench gates as pinned regression."
        ),
        "findings": findings[:_MAX_FINDINGS],
        "priority_shortlist": priority[:12],
        "open_questions": [],
    }