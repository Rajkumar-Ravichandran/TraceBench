"""Import portable EvalView golden-diff summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_FAIL_STATUSES = frozenset({"TOOLS_CHANGED", "OUTPUT_CHANGED", "REGRESSION"})
_VALID_STATUSES = frozenset({"PASSED", *_FAIL_STATUSES})


def load_evalview_portable_diff(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("evalview portable diff must be a JSON object")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("evalview portable diff run_id must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("evalview portable diff summary must be an object")
    for key in ("passed", "tools_changed", "output_changed", "regression"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"evalview portable diff summary.{key} must be a non-negative int")
    cases = value.get("cases")
    if not isinstance(cases, list) or not cases:
        raise InputError("evalview portable diff cases must be a non-empty array")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(cases, start=1):
        where = f"evalview portable diff case {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        test_case = row.get("test_case")
        status = row.get("status")
        if not isinstance(test_case, str) or not test_case.strip():
            raise InputError(f"{where} test_case must be a non-empty string")
        if test_case in seen:
            raise InputError(f"duplicate test_case {test_case!r}")
        seen.add(test_case)
        if status not in _VALID_STATUSES:
            raise InputError(f"{where} status must be one of {sorted(_VALID_STATUSES)}")
        detail = row.get("detail")
        if detail is not None and (not isinstance(detail, str) or not detail.strip()):
            raise InputError(f"{where} detail must be a non-empty string when provided")
        normalized.append({
            "test_case": test_case,
            "status": status,
            "detail": detail,
        })
    return {"run_id": run_id, "summary": summary, "cases": normalized}


def relai_audit_from_evalview_diff(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_evalview_portable_diff(report)
    failures = [row for row in validated["cases"] if row["status"] in _FAIL_STATUSES]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        slug = row["status"].lower().replace("_", "-")
        detail = row.get("detail") or row["status"]
        findings.append({
            "id": row["test_case"].replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"evalview-golden:{slug}",
            "confidence": "high" if row["status"] == "REGRESSION" else "medium",
            "mechanism": (
                "Portable EvalView golden diff import (offline); no evalview run in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"test={row['test_case']}; {detail[:140]}",
            }],
            "source": "tracebench.evalview-discover-import",
        })
    summary = validated["summary"]
    gate_status = (
        "pass"
        if summary["regression"] == 0 and summary["tools_changed"] == 0 else "fail"
    )
    return {
        "schema_version": 1,
        "producer": "tracebench.evalview-discover-import",
        "benchmark_id": validated["run_id"],
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with OTLP evaluate suites; run evalview golden save locally, export portable diff JSON."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }