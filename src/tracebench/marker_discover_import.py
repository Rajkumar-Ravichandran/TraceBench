"""Import portable Marker per-page assembly rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MARKER_SCHEMA = "marker.page_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "line_merge_shortfall",
    "block_gap_spike",
    "page_ceiling",
    "inconclusive",
})


def load_marker_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("marker portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("marker portable summary schema_version must be 1")
    report_schema = value.get("marker_schema", _MARKER_SCHEMA)
    if report_schema != _MARKER_SCHEMA:
        raise InputError(
            f"marker portable summary marker_schema must be {_MARKER_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    doc_id = value.get("doc_id")
    renderer_profile = value.get("renderer_profile")
    ocr_backend = value.get("ocr_backend")
    for label, field in (
        ("run_id", run_id),
        ("doc_id", doc_id),
        ("renderer_profile", renderer_profile),
        ("ocr_backend", ocr_backend),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"marker portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("marker portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("marker portable summary summary.gate_verdict must be pass or fail")
    lines_merge_ceiling = summary.get("lines_merge_ceiling", 0)
    if type(lines_merge_ceiling) is not int or lines_merge_ceiling < 1:
        raise InputError(
            "marker portable summary summary.lines_merge_ceiling must be a positive int"
        )
    for key in ("page_count", "pages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"marker portable summary summary.{key} must be a non-negative int")
    page_count = summary["page_count"]
    pages_passed = summary["pages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("page_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("marker portable summary page_results must be a non-empty array")
    if len(raw_rows) != page_count:
        raise InputError(
            "marker portable summary page_results length must match summary.page_count"
        )
    pages: list[dict[str, Any]] = []
    seen: set[int] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"marker portable summary page_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        page_index = row.get("page_index")
        lines_budget = row.get("lines_budget")
        lines_merged = row.get("lines_merged")
        block_gaps_budget = row.get("block_gaps_budget")
        block_gaps_closed = row.get("block_gaps_closed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if type(page_index) is not int or page_index < 0:
            raise InputError(f"{where} page_index must be a non-negative int")
        if page_index in seen:
            raise InputError(f"duplicate page_index {page_index!r}")
        seen.add(page_index)
        if type(lines_budget) is not int or lines_budget < 1:
            raise InputError(f"{where} lines_budget must be a positive int")
        if type(lines_merged) is not int or lines_merged < 0:
            raise InputError(f"{where} lines_merged must be a non-negative int")
        if type(block_gaps_budget) is not int or block_gaps_budget < 0:
            raise InputError(f"{where} block_gaps_budget must be a non-negative int")
        if type(block_gaps_closed) is not int or block_gaps_closed < 0:
            raise InputError(f"{where} block_gaps_closed must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            lines_merged >= lines_budget
            and block_gaps_closed >= block_gaps_budget
            and lines_merged <= lines_merge_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match marker per-page assembly contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed pages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "line_merge_shortfall" and lines_merged >= lines_budget:
                raise InputError(f"{where} line_merge_shortfall requires lines_merged below budget")
            if gap_verdict == "block_gap_spike" and block_gaps_closed >= block_gaps_budget:
                raise InputError(f"{where} block_gap_spike requires block_gaps_closed below budget")
            if gap_verdict == "page_ceiling":
                if lines_merged <= lines_merge_ceiling:
                    raise InputError(
                        f"{where} page_ceiling requires lines_merged above lines_merge_ceiling"
                    )
                if lines_merged < lines_budget:
                    raise InputError(
                        f"{where} page_ceiling requires lines_merged at or above lines_budget"
                    )
                if block_gaps_closed < block_gaps_budget:
                    raise InputError(
                        f"{where} page_ceiling requires block gaps at or above budget"
                    )
        entry: dict[str, Any] = {
            "page_index": page_index,
            "lines_budget": lines_budget,
            "lines_merged": lines_merged,
            "block_gaps_budget": block_gaps_budget,
            "block_gaps_closed": block_gaps_closed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        pages.append(entry)
    if passed_seen != pages_passed:
        raise InputError(
            "marker portable summary pages_passed must match passed page rows"
        )
    expected_shortfall = page_count - pages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "marker portable summary coverage_shortfall_count must equal failed pages"
        )
    should_fail = pages_passed != page_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "marker portable summary gate_verdict pass requires every page assembly covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("marker portable summary gate_verdict fail requires assembly gaps")
    return {
        "run_id": run_id.strip(),
        "doc_id": doc_id.strip(),
        "renderer_profile": renderer_profile.strip(),
        "ocr_backend": ocr_backend.strip(),
        "marker_schema": _MARKER_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "lines_merge_ceiling": lines_merge_ceiling,
            "page_count": page_count,
            "pages_passed": pages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "page_results": pages,
    }


def relai_audit_from_marker_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_marker_portable_summary(report)
    findings: list[dict[str, Any]] = []
    merge_ceiling = validated["summary"]["lines_merge_ceiling"]
    for row in validated["page_results"]:
        if row["passed"]:
            continue
        key = row["page_index"]
        findings.append({
            "id": f"marker_p{key}"[:80],
            "kind": "risk",
            "pattern": f"marker:{row['gap_verdict']}:p{key}",
            "confidence": "high",
            "mechanism": (
                "Portable marker.page_rollup/v1 from datalab-to/marker fast PDF→markdown "
                "layout-heuristic runs; no live Marker cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "marker_page_assembly_gap",
                "redacted_text": (
                    f"doc={validated['doc_id']}; renderer={validated['renderer_profile'][:20]}; "
                    f"ocr={validated['ocr_backend'][:16]}; "
                    f"lines={row['lines_merged']}/{row['lines_budget']}/{merge_ceiling}; "
                    f"gaps={row['block_gaps_closed']}/{row['block_gaps_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.marker-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"marker portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.marker-discover-import",
        "benchmark_id": (
            f"marker:{validated['doc_id']}:{validated['renderer_profile']}:"
            f"{validated['ocr_backend']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Marker per-page assembly coverage before ship; "
            "each page needs line-merge floor, block-gap closure floor, and lines-merge ceiling — "
            "not MinerU content-block types, Docling conversion stages, or LlamaParse page bundles."
        ),
        "findings": findings,
    }