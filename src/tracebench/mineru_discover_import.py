"""Import portable MinerU content-block extraction rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MINERU_SCHEMA = "mineru.extraction_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "block_shortfall",
    "table_span_miss",
    "reading_order_break",
    "inconclusive",
})


def load_mineru_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mineru portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("mineru portable summary schema_version must be 1")
    report_schema = value.get("mineru_schema", _MINERU_SCHEMA)
    if report_schema != _MINERU_SCHEMA:
        raise InputError(
            f"mineru portable summary mineru_schema must be {_MINERU_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    doc_id = value.get("doc_id")
    backend_profile = value.get("backend_profile")
    parse_mode = value.get("parse_mode")
    for label, field in (
        ("run_id", run_id),
        ("doc_id", doc_id),
        ("backend_profile", backend_profile),
        ("parse_mode", parse_mode),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"mineru portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mineru portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("mineru portable summary summary.gate_verdict must be pass or fail")
    for key in ("block_type_count", "block_types_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mineru portable summary summary.{key} must be a non-negative int")
    block_type_count = summary["block_type_count"]
    block_types_passed = summary["block_types_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("block_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("mineru portable summary block_results must be a non-empty array")
    if len(raw_rows) != block_type_count:
        raise InputError(
            "mineru portable summary block_results length must match summary.block_type_count"
        )
    blocks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"mineru portable summary block_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        block_type = row.get("block_type")
        blocks_expected = row.get("blocks_expected")
        blocks_recovered = row.get("blocks_recovered")
        table_cells_budget = row.get("table_cells_budget")
        table_cells_filled = row.get("table_cells_filled")
        reading_order_breaks = row.get("reading_order_breaks", 0)
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(block_type, str) or not block_type.strip():
            raise InputError(f"{where} block_type must be a non-empty string")
        if block_type in seen:
            raise InputError(f"duplicate block_type {block_type!r}")
        seen.add(block_type)
        if type(blocks_expected) is not int or blocks_expected < 1:
            raise InputError(f"{where} blocks_expected must be a positive int")
        if type(blocks_recovered) is not int or blocks_recovered < 0:
            raise InputError(f"{where} blocks_recovered must be a non-negative int")
        if type(table_cells_budget) is not int or table_cells_budget < 0:
            raise InputError(f"{where} table_cells_budget must be a non-negative int")
        if type(table_cells_filled) is not int or table_cells_filled < 0:
            raise InputError(f"{where} table_cells_filled must be a non-negative int")
        if type(reading_order_breaks) is not int or reading_order_breaks < 0:
            raise InputError(f"{where} reading_order_breaks must be a non-negative int")
        if blocks_recovered > blocks_expected:
            raise InputError(f"{where} blocks_recovered cannot exceed blocks_expected")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            blocks_recovered == blocks_expected
            and table_cells_filled >= table_cells_budget
            and reading_order_breaks == 0
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match mineru content-block extraction contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed block types must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "block_shortfall" and blocks_recovered >= blocks_expected:
                raise InputError(f"{where} block_shortfall requires recovered < expected")
            if gap_verdict == "table_span_miss" and table_cells_filled >= table_cells_budget:
                raise InputError(f"{where} table_span_miss requires table_cells_filled below budget")
            if gap_verdict == "reading_order_break" and reading_order_breaks < 1:
                raise InputError(f"{where} reading_order_break requires reading_order_breaks >= 1")
            if gap_verdict == "reading_order_break":
                if blocks_recovered != blocks_expected:
                    raise InputError(
                        f"{where} reading_order_break requires full block recovery counts"
                    )
                if table_cells_filled < table_cells_budget:
                    raise InputError(
                        f"{where} reading_order_break requires table cells at or above budget"
                    )
        entry: dict[str, Any] = {
            "block_type": block_type.strip(),
            "blocks_expected": blocks_expected,
            "blocks_recovered": blocks_recovered,
            "table_cells_budget": table_cells_budget,
            "table_cells_filled": table_cells_filled,
            "reading_order_breaks": reading_order_breaks,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        blocks.append(entry)
    if passed_seen != block_types_passed:
        raise InputError(
            "mineru portable summary block_types_passed must match passed block type rows"
        )
    expected_shortfall = block_type_count - block_types_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "mineru portable summary coverage_shortfall_count must equal failed block types"
        )
    should_fail = block_types_passed != block_type_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "mineru portable summary gate_verdict pass requires every content block type covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("mineru portable summary gate_verdict fail requires extraction gaps")
    return {
        "run_id": run_id.strip(),
        "doc_id": doc_id.strip(),
        "backend_profile": backend_profile.strip(),
        "parse_mode": parse_mode.strip(),
        "mineru_schema": _MINERU_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "block_type_count": block_type_count,
            "block_types_passed": block_types_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "block_results": blocks,
    }


def relai_audit_from_mineru_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mineru_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["block_results"]:
        if row["passed"]:
            continue
        key = row["block_type"]
        findings.append({
            "id": f"mineru_{key}"[:80],
            "kind": "risk",
            "pattern": f"mineru:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable mineru.extraction_rollup/v1 from opendatalab/MinerU PDF-to-markdown "
                "layout extraction runs; no live MinerU cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "mineru_extraction_gap",
                "redacted_text": (
                    f"doc={validated['doc_id']}; backend={validated['backend_profile'][:20]}; "
                    f"parse={validated['parse_mode'][:16]}; "
                    f"blocks={row['blocks_recovered']}/{row['blocks_expected']}; "
                    f"cells={row['table_cells_filled']}/{row['table_cells_budget']}; "
                    f"order_breaks={row['reading_order_breaks']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.mineru-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"mineru portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.mineru-discover-import",
        "benchmark_id": (
            f"mineru:{validated['doc_id']}:{validated['backend_profile']}:"
            f"{validated['parse_mode']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest MinerU per-content-block-type extraction coverage before ship; "
            "each block type needs full block recovery, table cell floor, and zero reading-order "
            "breaks — not Docling conversion stages, LlamaParse page bundles, or Unstructured "
            "partition rows."
        ),
        "findings": findings,
    }