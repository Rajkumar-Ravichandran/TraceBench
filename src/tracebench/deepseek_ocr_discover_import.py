"""Import portable DeepSeek-OCR per-document-tile VLM read rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_DEEPSEEK_OCR_SCHEMA = "deepseek_ocr.tile_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "coverage_shortfall",
    "span_miss_spike",
    "tile_ceiling",
    "inconclusive",
})


def load_deepseek_ocr_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("deepseek ocr portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("deepseek ocr portable summary schema_version must be 1")
    report_schema = value.get("deepseek_ocr_schema", _DEEPSEEK_OCR_SCHEMA)
    if report_schema != _DEEPSEEK_OCR_SCHEMA:
        raise InputError(
            f"deepseek ocr portable summary deepseek_ocr_schema must be {_DEEPSEEK_OCR_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    doc_id = value.get("doc_id")
    model_revision = value.get("model_revision")
    tile_stride = value.get("tile_stride")
    for label, field in (
        ("run_id", run_id),
        ("doc_id", doc_id),
        ("model_revision", model_revision),
        ("tile_stride", tile_stride),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"deepseek ocr portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("deepseek ocr portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("deepseek ocr portable summary summary.gate_verdict must be pass or fail")
    text_span_recovered_ceiling = summary.get("text_span_recovered_ceiling")
    if type(text_span_recovered_ceiling) is not int or text_span_recovered_ceiling < 1:
        raise InputError(
            "deepseek ocr portable summary summary.text_span_recovered_ceiling must be a positive int"
        )
    for key in ("tile_count", "tiles_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"deepseek ocr portable summary summary.{key} must be a non-negative int")
    tile_count = summary["tile_count"]
    tiles_passed = summary["tiles_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("tile_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("deepseek ocr portable summary tile_results must be a non-empty array")
    if len(raw_rows) != tile_count:
        raise InputError(
            "deepseek ocr portable summary tile_results length must match summary.tile_count"
        )
    tiles: list[dict[str, Any]] = []
    seen: set[int] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"deepseek ocr portable summary tile_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        tile_id = row.get("tile_id")
        pixels_budget = row.get("pixels_budget")
        pixels_covered = row.get("pixels_covered")
        text_span_budget = row.get("text_span_budget")
        text_span_recovered = row.get("text_span_recovered")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if type(tile_id) is not int or tile_id < 0:
            raise InputError(f"{where} tile_id must be a non-negative int")
        if tile_id in seen:
            raise InputError(f"duplicate tile_id {tile_id!r}")
        seen.add(tile_id)
        if type(pixels_budget) is not int or pixels_budget < 1:
            raise InputError(f"{where} pixels_budget must be a positive int")
        if type(pixels_covered) is not int or pixels_covered < 0:
            raise InputError(f"{where} pixels_covered must be a non-negative int")
        if type(text_span_budget) is not int or text_span_budget < 1:
            raise InputError(f"{where} text_span_budget must be a positive int")
        if type(text_span_recovered) is not int or text_span_recovered < 0:
            raise InputError(f"{where} text_span_recovered must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            pixels_covered >= pixels_budget
            and text_span_recovered >= text_span_budget
            and text_span_recovered <= text_span_recovered_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match deepseek ocr per-tile VLM read contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tiles must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "coverage_shortfall" and pixels_covered >= pixels_budget:
                raise InputError(f"{where} coverage_shortfall requires pixels_covered below budget")
            if gap_verdict == "span_miss_spike" and text_span_recovered >= text_span_budget:
                raise InputError(
                    f"{where} span_miss_spike requires text_span_recovered below budget"
                )
            if gap_verdict == "span_miss_spike":
                if pixels_covered < pixels_budget:
                    raise InputError(
                        f"{where} span_miss_spike requires pixels_covered at or above budget"
                    )
                if text_span_recovered > text_span_recovered_ceiling:
                    raise InputError(
                        f"{where} span_miss_spike requires text_span_recovered at or below ceiling"
                    )
            if gap_verdict == "tile_ceiling":
                if text_span_recovered <= text_span_recovered_ceiling:
                    raise InputError(
                        f"{where} tile_ceiling requires text_span_recovered above ceiling"
                    )
                if pixels_covered < pixels_budget:
                    raise InputError(
                        f"{where} tile_ceiling requires pixels_covered at or above budget"
                    )
                if text_span_recovered < text_span_budget:
                    raise InputError(
                        f"{where} tile_ceiling requires text_span_recovered at or above budget"
                    )
        entry: dict[str, Any] = {
            "tile_id": tile_id,
            "pixels_budget": pixels_budget,
            "pixels_covered": pixels_covered,
            "text_span_budget": text_span_budget,
            "text_span_recovered": text_span_recovered,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tiles.append(entry)
    if passed_seen != tiles_passed:
        raise InputError(
            "deepseek ocr portable summary tiles_passed must match passed tile rows"
        )
    expected_shortfall = tile_count - tiles_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "deepseek ocr portable summary coverage_shortfall_count must equal failed tiles"
        )
    should_fail = tiles_passed != tile_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "deepseek ocr portable summary gate_verdict pass requires every document tile read"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("deepseek ocr portable summary gate_verdict fail requires read gaps")
    return {
        "run_id": run_id.strip(),
        "doc_id": doc_id.strip(),
        "model_revision": model_revision.strip(),
        "tile_stride": tile_stride.strip(),
        "deepseek_ocr_schema": _DEEPSEEK_OCR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "text_span_recovered_ceiling": text_span_recovered_ceiling,
            "tile_count": tile_count,
            "tiles_passed": tiles_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "tile_results": tiles,
    }


def relai_audit_from_deepseek_ocr_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_deepseek_ocr_portable_summary(report)
    findings: list[dict[str, Any]] = []
    span_ceiling = validated["summary"]["text_span_recovered_ceiling"]
    for row in validated["tile_results"]:
        if row["passed"]:
            continue
        key = row["tile_id"]
        findings.append({
            "id": f"dseek_ocr_t{key}"[:80],
            "kind": "risk",
            "pattern": f"deepseek_ocr:{row['gap_verdict']}:t{key}",
            "confidence": "high",
            "mechanism": (
                "Portable deepseek_ocr.tile_rollup/v1 from deepseek-ai/DeepSeek-OCR "
                "document tiling VLM reads; no live DeepSeek-OCR GPU traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "deepseek_ocr_tile_read_gap",
                "redacted_text": (
                    f"doc={validated['doc_id']}; rev={validated['model_revision'][:24]}; "
                    f"stride={validated['tile_stride'][:16]}; "
                    f"px={row['pixels_covered']}/{row['pixels_budget']}; "
                    f"span={row['text_span_recovered']}/{row['text_span_budget']}/"
                    f"{span_ceiling}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.deepseek-ocr-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"deepseek ocr portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.deepseek-ocr-discover-import",
        "benchmark_id": (
            f"deepseek_ocr:{validated['doc_id']}:{validated['model_revision']}:"
            f"{validated['tile_stride']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest DeepSeek-OCR per-document-tile VLM read coverage before ship; "
            "each tile needs pixel coverage floor, text-span recovery floor, and "
            "text-span ceiling — not olmOCR whole-page tokens or Nougat block kinds."
        ),
        "findings": findings,
    }