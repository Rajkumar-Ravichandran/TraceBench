"""Import portable olmOCR per-page VLM transcript rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OLMOCR_SCHEMA = "olmocr.page_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "token_shortfall",
    "hallucination_spike",
    "page_ceiling",
    "inconclusive",
})


def load_olmocr_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("olmocr portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("olmocr portable summary schema_version must be 1")
    report_schema = value.get("olmocr_schema", _OLMOCR_SCHEMA)
    if report_schema != _OLMOCR_SCHEMA:
        raise InputError(
            f"olmocr portable summary olmocr_schema must be {_OLMOCR_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    doc_id = value.get("doc_id")
    model_profile = value.get("model_profile")
    render_dpi = value.get("render_dpi")
    for label, field in (
        ("run_id", run_id),
        ("doc_id", doc_id),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"olmocr portable summary {label} must be a non-empty string")
    if type(render_dpi) is not int or render_dpi < 72:
        raise InputError("olmocr portable summary render_dpi must be an int >= 72")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("olmocr portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("olmocr portable summary summary.gate_verdict must be pass or fail")
    tokens_recovered_ceiling = summary.get("tokens_recovered_ceiling")
    if type(tokens_recovered_ceiling) is not int or tokens_recovered_ceiling < 1:
        raise InputError(
            "olmocr portable summary summary.tokens_recovered_ceiling must be a positive int"
        )
    for key in ("page_count", "pages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"olmocr portable summary summary.{key} must be a non-negative int")
    page_count = summary["page_count"]
    pages_passed = summary["pages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("page_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("olmocr portable summary page_results must be a non-empty array")
    if len(raw_rows) != page_count:
        raise InputError(
            "olmocr portable summary page_results length must match summary.page_count"
        )
    pages: list[dict[str, Any]] = []
    seen: set[int] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"olmocr portable summary page_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        page_index = row.get("page_index")
        tokens_budget = row.get("tokens_budget")
        tokens_recovered = row.get("tokens_recovered")
        hallucination_flags_budget = row.get("hallucination_flags_budget")
        hallucination_flags = row.get("hallucination_flags")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if type(page_index) is not int or page_index < 0:
            raise InputError(f"{where} page_index must be a non-negative int")
        if page_index in seen:
            raise InputError(f"duplicate page_index {page_index!r}")
        seen.add(page_index)
        if type(tokens_budget) is not int or tokens_budget < 1:
            raise InputError(f"{where} tokens_budget must be a positive int")
        if type(tokens_recovered) is not int or tokens_recovered < 0:
            raise InputError(f"{where} tokens_recovered must be a non-negative int")
        if type(hallucination_flags_budget) is not int or hallucination_flags_budget < 0:
            raise InputError(f"{where} hallucination_flags_budget must be a non-negative int")
        if type(hallucination_flags) is not int or hallucination_flags < 0:
            raise InputError(f"{where} hallucination_flags must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            tokens_recovered >= tokens_budget
            and hallucination_flags <= hallucination_flags_budget
            and tokens_recovered <= tokens_recovered_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match olmocr per-page VLM transcript contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed pages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "token_shortfall" and tokens_recovered >= tokens_budget:
                raise InputError(f"{where} token_shortfall requires tokens_recovered below budget")
            if gap_verdict == "hallucination_spike" and hallucination_flags <= hallucination_flags_budget:
                raise InputError(
                    f"{where} hallucination_spike requires hallucination_flags above budget"
                )
            if gap_verdict == "hallucination_spike":
                if tokens_recovered < tokens_budget:
                    raise InputError(
                        f"{where} hallucination_spike requires tokens_recovered at or above budget"
                    )
                if tokens_recovered > tokens_recovered_ceiling:
                    raise InputError(
                        f"{where} hallucination_spike requires tokens_recovered at or below ceiling"
                    )
            if gap_verdict == "page_ceiling":
                if tokens_recovered <= tokens_recovered_ceiling:
                    raise InputError(
                        f"{where} page_ceiling requires tokens_recovered above tokens_recovered_ceiling"
                    )
                if tokens_recovered < tokens_budget:
                    raise InputError(
                        f"{where} page_ceiling requires tokens_recovered at or above tokens_budget"
                    )
                if hallucination_flags > hallucination_flags_budget:
                    raise InputError(
                        f"{where} page_ceiling requires hallucination_flags at or below budget"
                    )
        entry: dict[str, Any] = {
            "page_index": page_index,
            "tokens_budget": tokens_budget,
            "tokens_recovered": tokens_recovered,
            "hallucination_flags_budget": hallucination_flags_budget,
            "hallucination_flags": hallucination_flags,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        pages.append(entry)
    if passed_seen != pages_passed:
        raise InputError(
            "olmocr portable summary pages_passed must match passed page rows"
        )
    expected_shortfall = page_count - pages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "olmocr portable summary coverage_shortfall_count must equal failed pages"
        )
    should_fail = pages_passed != page_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "olmocr portable summary gate_verdict pass requires every page transcript covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("olmocr portable summary gate_verdict fail requires transcript gaps")
    return {
        "run_id": run_id.strip(),
        "doc_id": doc_id.strip(),
        "model_profile": model_profile.strip(),
        "render_dpi": render_dpi,
        "olmocr_schema": _OLMOCR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "tokens_recovered_ceiling": tokens_recovered_ceiling,
            "page_count": page_count,
            "pages_passed": pages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "page_results": pages,
    }


def relai_audit_from_olmocr_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_olmocr_portable_summary(report)
    findings: list[dict[str, Any]] = []
    token_ceiling = validated["summary"]["tokens_recovered_ceiling"]
    for row in validated["page_results"]:
        if row["passed"]:
            continue
        key = row["page_index"]
        findings.append({
            "id": f"olmocr_p{key}"[:80],
            "kind": "risk",
            "pattern": f"olmocr:{row['gap_verdict']}:p{key}",
            "confidence": "high",
            "mechanism": (
                "Portable olmocr.page_rollup/v1 from allenai/olmocr VLM-based PDF OCR "
                "pipeline runs; no live olmOCR GPU traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "olmocr_page_transcript_gap",
                "redacted_text": (
                    f"doc={validated['doc_id']}; model={validated['model_profile'][:20]}; "
                    f"dpi={validated['render_dpi']}; "
                    f"tok={row['tokens_recovered']}/{row['tokens_budget']}/{token_ceiling}; "
                    f"halluc={row['hallucination_flags']}/{row['hallucination_flags_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.olmocr-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"olmocr portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.olmocr-discover-import",
        "benchmark_id": (
            f"olmocr:{validated['doc_id']}:{validated['model_profile']}:"
            f"{validated['render_dpi']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest olmOCR per-page VLM transcript fidelity before ship; "
            "each page needs token-recovery floor, hallucination-flag ceiling, and tokens-recovered ceiling — "
            "not Surya layout region boxes, Marker line merges, or MinerU content-block types."
        ),
        "findings": findings,
    }