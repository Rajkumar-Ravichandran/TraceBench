"""Import portable Surya per-region-type layout detection rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SURYA_SCHEMA = "surya.detection_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "detection_shortfall",
    "low_confidence_spike",
    "region_ceiling",
    "inconclusive",
})


def load_surya_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("surya portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("surya portable summary schema_version must be 1")
    report_schema = value.get("surya_schema", _SURYA_SCHEMA)
    if report_schema != _SURYA_SCHEMA:
        raise InputError(
            f"surya portable summary surya_schema must be {_SURYA_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    page_id = value.get("page_id")
    detector_profile = value.get("detector_profile")
    lang_profile = value.get("lang_profile")
    for label, field in (
        ("run_id", run_id),
        ("page_id", page_id),
        ("detector_profile", detector_profile),
        ("lang_profile", lang_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"surya portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("surya portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("surya portable summary summary.gate_verdict must be pass or fail")
    region_boxes_ceiling = summary.get("region_boxes_ceiling")
    if type(region_boxes_ceiling) is not int or region_boxes_ceiling < 1:
        raise InputError(
            "surya portable summary summary.region_boxes_ceiling must be a positive int"
        )
    for key in ("region_type_count", "region_types_passed", "detection_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"surya portable summary summary.{key} must be a non-negative int")
    region_type_count = summary["region_type_count"]
    region_types_passed = summary["region_types_passed"]
    shortfall_count = summary["detection_shortfall_count"]
    raw_rows = value.get("region_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("surya portable summary region_results must be a non-empty array")
    if len(raw_rows) != region_type_count:
        raise InputError(
            "surya portable summary region_results length must match summary.region_type_count"
        )
    regions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"surya portable summary region_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        region_type = row.get("region_type")
        boxes_budget = row.get("boxes_budget")
        boxes_detected = row.get("boxes_detected")
        confidence_floor = row.get("confidence_floor")
        confidence_floor_hits = row.get("confidence_floor_hits")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(region_type, str) or not region_type.strip():
            raise InputError(f"{where} region_type must be a non-empty string")
        if region_type in seen:
            raise InputError(f"duplicate region_type {region_type!r}")
        seen.add(region_type)
        if type(boxes_budget) is not int or boxes_budget < 1:
            raise InputError(f"{where} boxes_budget must be a positive int")
        if type(boxes_detected) is not int or boxes_detected < 0:
            raise InputError(f"{where} boxes_detected must be a non-negative int")
        if type(confidence_floor) is not int or confidence_floor < 1 or confidence_floor > 1000:
            raise InputError(f"{where} confidence_floor must be an int in 1..1000 (milli-scale)")
        if type(confidence_floor_hits) is not int or confidence_floor_hits < 0:
            raise InputError(f"{where} confidence_floor_hits must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            boxes_detected >= boxes_budget
            and confidence_floor_hits == 0
            and boxes_detected <= region_boxes_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match surya per-region detection contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed region types must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "detection_shortfall" and boxes_detected >= boxes_budget:
                raise InputError(f"{where} detection_shortfall requires boxes_detected below budget")
            if gap_verdict == "low_confidence_spike" and confidence_floor_hits < 1:
                raise InputError(f"{where} low_confidence_spike requires confidence_floor_hits >= 1")
            if gap_verdict == "low_confidence_spike":
                if boxes_detected < boxes_budget:
                    raise InputError(
                        f"{where} low_confidence_spike requires boxes_detected at or above budget"
                    )
                if boxes_detected > region_boxes_ceiling:
                    raise InputError(
                        f"{where} low_confidence_spike requires boxes_detected at or below ceiling"
                    )
            if gap_verdict == "region_ceiling":
                if boxes_detected <= region_boxes_ceiling:
                    raise InputError(
                        f"{where} region_ceiling requires boxes_detected above region_boxes_ceiling"
                    )
                if boxes_detected < boxes_budget:
                    raise InputError(
                        f"{where} region_ceiling requires boxes_detected at or above budget"
                    )
                if confidence_floor_hits != 0:
                    raise InputError(
                        f"{where} region_ceiling requires zero confidence_floor_hits"
                    )
        entry: dict[str, Any] = {
            "region_type": region_type.strip(),
            "boxes_budget": boxes_budget,
            "boxes_detected": boxes_detected,
            "confidence_floor": confidence_floor,
            "confidence_floor_hits": confidence_floor_hits,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        regions.append(entry)
    if passed_seen != region_types_passed:
        raise InputError(
            "surya portable summary region_types_passed must match passed region rows"
        )
    expected_shortfall = region_type_count - region_types_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "surya portable summary detection_shortfall_count must equal failed region types"
        )
    should_fail = region_types_passed != region_type_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "surya portable summary gate_verdict pass requires every region type covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("surya portable summary gate_verdict fail requires detection gaps")
    return {
        "run_id": run_id.strip(),
        "page_id": page_id.strip(),
        "detector_profile": detector_profile.strip(),
        "lang_profile": lang_profile.strip(),
        "surya_schema": _SURYA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "region_boxes_ceiling": region_boxes_ceiling,
            "region_type_count": region_type_count,
            "region_types_passed": region_types_passed,
            "detection_shortfall_count": shortfall_count,
        },
        "region_results": regions,
    }


def relai_audit_from_surya_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_surya_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["region_boxes_ceiling"]
    for row in validated["region_results"]:
        if row["passed"]:
            continue
        key = row["region_type"]
        findings.append({
            "id": f"surya_{key}"[:80],
            "kind": "risk",
            "pattern": f"surya:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable surya.detection_rollup/v1 from datalab-to/surya document OCR and "
                "layout detection runs; no live Surya GPU traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "surya_detection_gap",
                "redacted_text": (
                    f"page={validated['page_id']}; detector={validated['detector_profile'][:20]}; "
                    f"lang={validated['lang_profile'][:12]}; "
                    f"boxes={row['boxes_detected']}/{row['boxes_budget']}/{ceiling}; "
                    f"conf_hits={row['confidence_floor_hits']}@{row['confidence_floor']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.surya-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"surya portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.surya-discover-import",
        "benchmark_id": (
            f"surya:{validated['page_id']}:{validated['detector_profile']}:"
            f"{validated['lang_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Surya per-layout-region-type detection coverage before ship; "
            "each region type needs box-count floor, zero confidence-floor hits, and boxes ceiling — "
            "not Marker page line merges, MinerU content-block types, or Docling conversion stages."
        ),
        "findings": findings,
    }