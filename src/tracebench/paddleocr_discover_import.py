"""Import portable PaddleOCR per-text-line det+rec rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PADDLEOCR_SCHEMA = "paddleocr.line_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "char_shortfall",
    "low_conf_spike",
    "line_ceiling",
    "inconclusive",
})


def load_paddleocr_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("paddleocr portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("paddleocr portable summary schema_version must be 1")
    report_schema = value.get("paddleocr_schema", _PADDLEOCR_SCHEMA)
    if report_schema != _PADDLEOCR_SCHEMA:
        raise InputError(
            f"paddleocr portable summary paddleocr_schema must be {_PADDLEOCR_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    image_id = value.get("image_id")
    det_model = value.get("det_model")
    rec_model = value.get("rec_model")
    for label, field in (
        ("run_id", run_id),
        ("image_id", image_id),
        ("det_model", det_model),
        ("rec_model", rec_model),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"paddleocr portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("paddleocr portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("paddleocr portable summary summary.gate_verdict must be pass or fail")
    chars_recovered_ceiling = summary.get("chars_recovered_ceiling")
    if type(chars_recovered_ceiling) is not int or chars_recovered_ceiling < 1:
        raise InputError(
            "paddleocr portable summary summary.chars_recovered_ceiling must be a positive int"
        )
    for key in ("line_count", "lines_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"paddleocr portable summary summary.{key} must be a non-negative int")
    line_count = summary["line_count"]
    lines_passed = summary["lines_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("line_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("paddleocr portable summary line_results must be a non-empty array")
    if len(raw_rows) != line_count:
        raise InputError(
            "paddleocr portable summary line_results length must match summary.line_count"
        )
    lines: list[dict[str, Any]] = []
    seen: set[int] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"paddleocr portable summary line_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        line_index = row.get("line_index")
        chars_budget = row.get("chars_budget")
        chars_recovered = row.get("chars_recovered")
        low_conf_chars_budget = row.get("low_conf_chars_budget")
        low_conf_chars = row.get("low_conf_chars")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if type(line_index) is not int or line_index < 0:
            raise InputError(f"{where} line_index must be a non-negative int")
        if line_index in seen:
            raise InputError(f"duplicate line_index {line_index!r}")
        seen.add(line_index)
        if type(chars_budget) is not int or chars_budget < 1:
            raise InputError(f"{where} chars_budget must be a positive int")
        if type(chars_recovered) is not int or chars_recovered < 0:
            raise InputError(f"{where} chars_recovered must be a non-negative int")
        if type(low_conf_chars_budget) is not int or low_conf_chars_budget < 0:
            raise InputError(f"{where} low_conf_chars_budget must be a non-negative int")
        if type(low_conf_chars) is not int or low_conf_chars < 0:
            raise InputError(f"{where} low_conf_chars must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            chars_recovered >= chars_budget
            and low_conf_chars <= low_conf_chars_budget
            and chars_recovered <= chars_recovered_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match paddleocr per-line det+rec contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed lines must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "char_shortfall" and chars_recovered >= chars_budget:
                raise InputError(f"{where} char_shortfall requires chars_recovered below budget")
            if gap_verdict == "low_conf_spike" and low_conf_chars <= low_conf_chars_budget:
                raise InputError(
                    f"{where} low_conf_spike requires low_conf_chars above budget"
                )
            if gap_verdict == "low_conf_spike":
                if chars_recovered < chars_budget:
                    raise InputError(
                        f"{where} low_conf_spike requires chars_recovered at or above budget"
                    )
                if chars_recovered > chars_recovered_ceiling:
                    raise InputError(
                        f"{where} low_conf_spike requires chars_recovered at or below ceiling"
                    )
            if gap_verdict == "line_ceiling":
                if chars_recovered <= chars_recovered_ceiling:
                    raise InputError(
                        f"{where} line_ceiling requires chars_recovered above chars_recovered_ceiling"
                    )
                if chars_recovered < chars_budget:
                    raise InputError(
                        f"{where} line_ceiling requires chars_recovered at or above chars_budget"
                    )
                if low_conf_chars > low_conf_chars_budget:
                    raise InputError(
                        f"{where} line_ceiling requires low_conf_chars at or below budget"
                    )
        entry: dict[str, Any] = {
            "line_index": line_index,
            "chars_budget": chars_budget,
            "chars_recovered": chars_recovered,
            "low_conf_chars_budget": low_conf_chars_budget,
            "low_conf_chars": low_conf_chars,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        lines.append(entry)
    if passed_seen != lines_passed:
        raise InputError(
            "paddleocr portable summary lines_passed must match passed line rows"
        )
    expected_shortfall = line_count - lines_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "paddleocr portable summary coverage_shortfall_count must equal failed lines"
        )
    should_fail = lines_passed != line_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "paddleocr portable summary gate_verdict pass requires every line transcript covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("paddleocr portable summary gate_verdict fail requires transcript gaps")
    return {
        "run_id": run_id.strip(),
        "image_id": image_id.strip(),
        "det_model": det_model.strip(),
        "rec_model": rec_model.strip(),
        "paddleocr_schema": _PADDLEOCR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "chars_recovered_ceiling": chars_recovered_ceiling,
            "line_count": line_count,
            "lines_passed": lines_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "line_results": lines,
    }


def relai_audit_from_paddleocr_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_paddleocr_portable_summary(report)
    findings: list[dict[str, Any]] = []
    char_ceiling = validated["summary"]["chars_recovered_ceiling"]
    for row in validated["line_results"]:
        if row["passed"]:
            continue
        key = row["line_index"]
        findings.append({
            "id": f"paddleocr_l{key}"[:80],
            "kind": "risk",
            "pattern": f"paddleocr:{row['gap_verdict']}:l{key}",
            "confidence": "high",
            "mechanism": (
                "Portable paddleocr.line_rollup/v1 from PaddlePaddle/PaddleOCR det+rec "
                "stack runs; no live PaddleOCR GPU traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "paddleocr_line_transcript_gap",
                "redacted_text": (
                    f"image={validated['image_id']}; det={validated['det_model'][:16]}; "
                    f"rec={validated['rec_model'][:16]}; "
                    f"chars={row['chars_recovered']}/{row['chars_budget']}/{char_ceiling}; "
                    f"low_conf={row['low_conf_chars']}/{row['low_conf_chars_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.paddleocr-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"paddleocr portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.paddleocr-discover-import",
        "benchmark_id": (
            f"paddleocr:{validated['image_id']}:{validated['det_model']}:"
            f"{validated['rec_model']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest PaddleOCR per-text-line det+rec coverage before ship; "
            "each line needs char-recovery floor, low-confidence char ceiling, and chars-recovered ceiling — "
            "not olmOCR page VLM tokens or Surya layout region boxes."
        ),
        "findings": findings,
    }