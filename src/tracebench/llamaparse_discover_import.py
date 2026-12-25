"""Import portable LlamaParse document page rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LLAMAPARSE_SCHEMA = "llamaparse.document_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "page_shortfall",
    "table_miss_spike",
    "ocr_ceiling",
    "inconclusive",
})


def load_llamaparse_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("llamaparse portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("llamaparse portable summary schema_version must be 1")
    report_schema = value.get("llamaparse_schema", _LLAMAPARSE_SCHEMA)
    if report_schema != _LLAMAPARSE_SCHEMA:
        raise InputError(
            f"llamaparse portable summary llamaparse_schema must be {_LLAMAPARSE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    job_id = value.get("job_id")
    doc_profile = value.get("doc_profile")
    output_mode = value.get("output_mode")
    for label, field in (
        ("run_id", run_id),
        ("job_id", job_id),
        ("doc_profile", doc_profile),
        ("output_mode", output_mode),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"llamaparse portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("llamaparse portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("llamaparse portable summary summary.gate_verdict must be pass or fail")
    ocr_pages_ceiling = summary.get("ocr_pages_ceiling", 0)
    if type(ocr_pages_ceiling) is not int or ocr_pages_ceiling < 0:
        raise InputError(
            "llamaparse portable summary summary.ocr_pages_ceiling must be a non-negative int"
        )
    for key in ("page_count", "pages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"llamaparse portable summary summary.{key} must be a non-negative int")
    page_count = summary["page_count"]
    pages_passed = summary["pages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("page_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("llamaparse portable summary page_results must be a non-empty array")
    if len(raw_rows) != page_count:
        raise InputError(
            "llamaparse portable summary page_results length must match summary.page_count"
        )
    pages: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"llamaparse portable summary page_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        page_key = row.get("page_key")
        pages_required = row.get("pages_required")
        pages_parsed = row.get("pages_parsed")
        tables_budget = row.get("tables_budget")
        tables_extracted = row.get("tables_extracted")
        ocr_pages = row.get("ocr_pages")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(page_key, str) or not page_key.strip():
            raise InputError(f"{where} page_key must be a non-empty string")
        if page_key in seen:
            raise InputError(f"duplicate page_key {page_key!r}")
        seen.add(page_key)
        if type(pages_required) is not int or pages_required < 1:
            raise InputError(f"{where} pages_required must be a positive int")
        if type(pages_parsed) is not int or pages_parsed < 0:
            raise InputError(f"{where} pages_parsed must be a non-negative int")
        if type(tables_budget) is not int or tables_budget < 0:
            raise InputError(f"{where} tables_budget must be a non-negative int")
        if type(tables_extracted) is not int or tables_extracted < 0:
            raise InputError(f"{where} tables_extracted must be a non-negative int")
        if type(ocr_pages) is not int or ocr_pages < 0:
            raise InputError(f"{where} ocr_pages must be a non-negative int")
        if pages_parsed > pages_required:
            raise InputError(f"{where} pages_parsed cannot exceed pages_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            pages_parsed == pages_required
            and tables_extracted >= tables_budget
            and ocr_pages <= ocr_pages_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match llamaparse document-page contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed pages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "page_shortfall" and pages_parsed >= pages_required:
                raise InputError(f"{where} page_shortfall requires pages_parsed < pages_required")
            if gap_verdict == "table_miss_spike" and tables_extracted >= tables_budget:
                raise InputError(f"{where} table_miss_spike requires tables_extracted below budget")
            if gap_verdict == "ocr_ceiling" and ocr_pages <= ocr_pages_ceiling:
                raise InputError(f"{where} ocr_ceiling requires ocr_pages above ceiling")
        entry: dict[str, Any] = {
            "page_key": page_key.strip(),
            "pages_required": pages_required,
            "pages_parsed": pages_parsed,
            "tables_budget": tables_budget,
            "tables_extracted": tables_extracted,
            "ocr_pages": ocr_pages,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        pages.append(entry)
    if passed_seen != pages_passed:
        raise InputError(
            "llamaparse portable summary pages_passed must match passed document-page rows"
        )
    expected_shortfall = page_count - pages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "llamaparse portable summary coverage_shortfall_count must equal failed pages"
        )
    should_fail = pages_passed != page_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "llamaparse portable summary gate_verdict pass requires every document page covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("llamaparse portable summary gate_verdict fail requires page gaps")
    return {
        "run_id": run_id.strip(),
        "job_id": job_id.strip(),
        "doc_profile": doc_profile.strip(),
        "output_mode": output_mode.strip(),
        "llamaparse_schema": _LLAMAPARSE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "ocr_pages_ceiling": ocr_pages_ceiling,
            "page_count": page_count,
            "pages_passed": pages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "page_results": pages,
    }


def relai_audit_from_llamaparse_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_llamaparse_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ocr_ceiling = validated["summary"]["ocr_pages_ceiling"]
    for row in validated["page_results"]:
        if row["passed"]:
            continue
        key = row["page_key"]
        findings.append({
            "id": f"llamaparse_{key}"[:80],
            "kind": "risk",
            "pattern": f"llamaparse:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable llamaparse.document_rollup/v1 from run-llama/llama_parse document API runs; "
                "no live LlamaParse traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "llamaparse_page_gap",
                "redacted_text": (
                    f"job={validated['job_id']}; profile={validated['doc_profile'][:24]}; "
                    f"mode={validated['output_mode'][:16]}; "
                    f"pages={row['pages_parsed']}/{row['pages_required']}; "
                    f"tables={row['tables_extracted']}/{row['tables_budget']}; "
                    f"ocr_pages={row['ocr_pages']}/{ocr_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.llamaparse-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"llamaparse portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.llamaparse-discover-import",
        "benchmark_id": (
            f"llamaparse:{validated['job_id']}:{validated['doc_profile']}:"
            f"{validated['output_mode']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LlamaParse per-document page parse coverage before ship; "
            "each page needs full page budget, table extraction floor, and OCR page ceiling — "
            "not Unstructured layout partition rows, ParseBench dimension scores, or llama_index workflow steps."
        ),
        "findings": findings,
    }