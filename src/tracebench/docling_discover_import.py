"""Import portable Docling conversion-stage rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_DOCLING_SCHEMA = "docling.conversion_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "stage_shortfall",
    "layout_miss_spike",
    "conversion_ceiling",
    "inconclusive",
})


def load_docling_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("docling portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("docling portable summary schema_version must be 1")
    report_schema = value.get("docling_schema", _DOCLING_SCHEMA)
    if report_schema != _DOCLING_SCHEMA:
        raise InputError(
            f"docling portable summary docling_schema must be {_DOCLING_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    doc_id = value.get("doc_id")
    format_profile = value.get("format_profile")
    ocr_profile = value.get("ocr_profile")
    for label, field in (
        ("run_id", run_id),
        ("doc_id", doc_id),
        ("format_profile", format_profile),
        ("ocr_profile", ocr_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"docling portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("docling portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("docling portable summary summary.gate_verdict must be pass or fail")
    conversion_passes_ceiling = summary.get("conversion_passes_ceiling", 0)
    if type(conversion_passes_ceiling) is not int or conversion_passes_ceiling < 0:
        raise InputError(
            "docling portable summary summary.conversion_passes_ceiling "
            "must be a non-negative int"
        )
    for key in ("stage_count", "stages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"docling portable summary summary.{key} must be a non-negative int")
    stage_count = summary["stage_count"]
    stages_passed = summary["stages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("stage_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("docling portable summary stage_results must be a non-empty array")
    if len(raw_rows) != stage_count:
        raise InputError(
            "docling portable summary stage_results length must match summary.stage_count"
        )
    stages: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"docling portable summary stage_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        stage_key = row.get("stage_key")
        stages_required = row.get("stages_required")
        stages_completed = row.get("stages_completed")
        layout_regions_budget = row.get("layout_regions_budget")
        layout_regions_detected = row.get("layout_regions_detected")
        conversion_passes = row.get("conversion_passes")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(stage_key, str) or not stage_key.strip():
            raise InputError(f"{where} stage_key must be a non-empty string")
        if stage_key in seen:
            raise InputError(f"duplicate stage_key {stage_key!r}")
        seen.add(stage_key)
        if type(stages_required) is not int or stages_required < 1:
            raise InputError(f"{where} stages_required must be a positive int")
        if type(stages_completed) is not int or stages_completed < 0:
            raise InputError(f"{where} stages_completed must be a non-negative int")
        if type(layout_regions_budget) is not int or layout_regions_budget < 0:
            raise InputError(f"{where} layout_regions_budget must be a non-negative int")
        if type(layout_regions_detected) is not int or layout_regions_detected < 0:
            raise InputError(f"{where} layout_regions_detected must be a non-negative int")
        if type(conversion_passes) is not int or conversion_passes < 0:
            raise InputError(f"{where} conversion_passes must be a non-negative int")
        if stages_completed > stages_required:
            raise InputError(f"{where} stages_completed cannot exceed stages_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            stages_completed == stages_required
            and layout_regions_detected >= layout_regions_budget
            and conversion_passes <= conversion_passes_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match docling conversion-stage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed stages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "stage_shortfall" and stages_completed >= stages_required:
                raise InputError(f"{where} stage_shortfall requires stages_completed < required")
            if gap_verdict == "layout_miss_spike" and layout_regions_detected >= layout_regions_budget:
                raise InputError(f"{where} layout_miss_spike requires layout regions below budget")
            if gap_verdict == "conversion_ceiling":
                if stages_completed != stages_required:
                    raise InputError(
                        f"{where} conversion_ceiling requires stages_completed == stages_required"
                    )
                if layout_regions_detected < layout_regions_budget:
                    raise InputError(
                        f"{where} conversion_ceiling requires layout regions at or above budget"
                    )
                if conversion_passes <= conversion_passes_ceiling:
                    raise InputError(
                        f"{where} conversion_ceiling requires conversion_passes above ceiling"
                    )
        entry: dict[str, Any] = {
            "stage_key": stage_key.strip(),
            "stages_required": stages_required,
            "stages_completed": stages_completed,
            "layout_regions_budget": layout_regions_budget,
            "layout_regions_detected": layout_regions_detected,
            "conversion_passes": conversion_passes,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        stages.append(entry)
    if passed_seen != stages_passed:
        raise InputError(
            "docling portable summary stages_passed must match passed conversion-stage rows"
        )
    expected_shortfall = stage_count - stages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "docling portable summary coverage_shortfall_count must equal failed stages"
        )
    should_fail = stages_passed != stage_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "docling portable summary gate_verdict pass requires every conversion stage covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("docling portable summary gate_verdict fail requires conversion gaps")
    return {
        "run_id": run_id.strip(),
        "doc_id": doc_id.strip(),
        "format_profile": format_profile.strip(),
        "ocr_profile": ocr_profile.strip(),
        "docling_schema": _DOCLING_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "conversion_passes_ceiling": conversion_passes_ceiling,
            "stage_count": stage_count,
            "stages_passed": stages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "stage_results": stages,
    }


def relai_audit_from_docling_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_docling_portable_summary(report)
    findings: list[dict[str, Any]] = []
    passes_ceiling = validated["summary"]["conversion_passes_ceiling"]
    for row in validated["stage_results"]:
        if row["passed"]:
            continue
        key = row["stage_key"]
        findings.append({
            "id": f"docling_{key}"[:80],
            "kind": "risk",
            "pattern": f"docling:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable docling.conversion_rollup/v1 from docling-project/docling PDF/layout "
                "conversion runs; no live Docling cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "docling_conversion_gap",
                "redacted_text": (
                    f"doc={validated['doc_id']}; format={validated['format_profile'][:20]}; "
                    f"ocr={validated['ocr_profile'][:16]}; "
                    f"stages={row['stages_completed']}/{row['stages_required']}; "
                    f"layout={row['layout_regions_detected']}/{row['layout_regions_budget']}; "
                    f"passes={row['conversion_passes']}/{passes_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.docling-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"docling portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.docling-discover-import",
        "benchmark_id": (
            f"docling:{validated['doc_id']}:{validated['format_profile']}:"
            f"{validated['ocr_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Docling per-conversion-stage coverage before ship; "
            "each stage needs full stage budget, layout region floor, and conversion pass ceiling — "
            "not Pathway stream operators, LlamaParse document pages, or Unstructured partition rows."
        ),
        "findings": findings,
    }