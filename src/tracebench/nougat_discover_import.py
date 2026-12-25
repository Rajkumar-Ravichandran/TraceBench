"""Import portable Nougat per-academic-block-kind rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_NOUGAT_SCHEMA = "nougat.block_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "decode_shortfall",
    "equation_miss_spike",
    "block_ceiling",
    "inconclusive",
})


def load_nougat_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("nougat portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("nougat portable summary schema_version must be 1")
    report_schema = value.get("nougat_schema", _NOUGAT_SCHEMA)
    if report_schema != _NOUGAT_SCHEMA:
        raise InputError(
            f"nougat portable summary nougat_schema must be {_NOUGAT_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    paper_id = value.get("paper_id")
    checkpoint = value.get("checkpoint")
    page_crop_profile = value.get("page_crop_profile")
    for label, field in (
        ("run_id", run_id),
        ("paper_id", paper_id),
        ("checkpoint", checkpoint),
        ("page_crop_profile", page_crop_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"nougat portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("nougat portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("nougat portable summary summary.gate_verdict must be pass or fail")
    latex_token_recovered_ceiling = summary.get("latex_token_recovered_ceiling")
    if type(latex_token_recovered_ceiling) is not int or latex_token_recovered_ceiling < 1:
        raise InputError(
            "nougat portable summary summary.latex_token_recovered_ceiling must be a positive int"
        )
    for key in ("block_kind_count", "kinds_passed", "decode_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"nougat portable summary summary.{key} must be a non-negative int")
    block_kind_count = summary["block_kind_count"]
    kinds_passed = summary["kinds_passed"]
    shortfall_count = summary["decode_shortfall_count"]
    raw_rows = value.get("block_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("nougat portable summary block_results must be a non-empty array")
    if len(raw_rows) != block_kind_count:
        raise InputError(
            "nougat portable summary block_results length must match summary.block_kind_count"
        )
    blocks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"nougat portable summary block_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        block_kind = row.get("block_kind")
        blocks_budget = row.get("blocks_budget")
        blocks_decoded = row.get("blocks_decoded")
        latex_token_budget = row.get("latex_token_budget")
        latex_token_recovered = row.get("latex_token_recovered")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(block_kind, str) or not block_kind.strip():
            raise InputError(f"{where} block_kind must be a non-empty string")
        kind_key = block_kind.strip()
        if kind_key in seen:
            raise InputError(f"duplicate block_kind {kind_key!r}")
        seen.add(kind_key)
        if type(blocks_budget) is not int or blocks_budget < 1:
            raise InputError(f"{where} blocks_budget must be a positive int")
        if type(blocks_decoded) is not int or blocks_decoded < 0:
            raise InputError(f"{where} blocks_decoded must be a non-negative int")
        if type(latex_token_budget) is not int or latex_token_budget < 1:
            raise InputError(f"{where} latex_token_budget must be a positive int")
        if type(latex_token_recovered) is not int or latex_token_recovered < 0:
            raise InputError(f"{where} latex_token_recovered must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            blocks_decoded >= blocks_budget
            and latex_token_recovered >= latex_token_budget
            and latex_token_recovered <= latex_token_recovered_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match nougat per-block-kind decode contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed kinds must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "decode_shortfall" and blocks_decoded >= blocks_budget:
                raise InputError(f"{where} decode_shortfall requires blocks_decoded below budget")
            if gap_verdict == "equation_miss_spike" and latex_token_recovered >= latex_token_budget:
                raise InputError(
                    f"{where} equation_miss_spike requires latex_token_recovered below budget"
                )
            if gap_verdict == "equation_miss_spike":
                if blocks_decoded < blocks_budget:
                    raise InputError(
                        f"{where} equation_miss_spike requires blocks_decoded at or above budget"
                    )
                if latex_token_recovered > latex_token_recovered_ceiling:
                    raise InputError(
                        f"{where} equation_miss_spike requires latex_token_recovered at or below ceiling"
                    )
            if gap_verdict == "block_ceiling":
                if latex_token_recovered <= latex_token_recovered_ceiling:
                    raise InputError(
                        f"{where} block_ceiling requires latex_token_recovered above ceiling"
                    )
                if blocks_decoded < blocks_budget:
                    raise InputError(
                        f"{where} block_ceiling requires blocks_decoded at or above budget"
                    )
                if latex_token_recovered < latex_token_budget:
                    raise InputError(
                        f"{where} block_ceiling requires latex_token_recovered at or above budget"
                    )
        entry: dict[str, Any] = {
            "block_kind": kind_key,
            "blocks_budget": blocks_budget,
            "blocks_decoded": blocks_decoded,
            "latex_token_budget": latex_token_budget,
            "latex_token_recovered": latex_token_recovered,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        blocks.append(entry)
    if passed_seen != kinds_passed:
        raise InputError(
            "nougat portable summary kinds_passed must match passed block kind rows"
        )
    expected_shortfall = block_kind_count - kinds_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "nougat portable summary decode_shortfall_count must equal failed block kinds"
        )
    should_fail = kinds_passed != block_kind_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "nougat portable summary gate_verdict pass requires every block kind decoded"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("nougat portable summary gate_verdict fail requires decode gaps")
    return {
        "run_id": run_id.strip(),
        "paper_id": paper_id.strip(),
        "checkpoint": checkpoint.strip(),
        "page_crop_profile": page_crop_profile.strip(),
        "nougat_schema": _NOUGAT_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "latex_token_recovered_ceiling": latex_token_recovered_ceiling,
            "block_kind_count": block_kind_count,
            "kinds_passed": kinds_passed,
            "decode_shortfall_count": shortfall_count,
        },
        "block_results": blocks,
    }


def relai_audit_from_nougat_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_nougat_portable_summary(report)
    findings: list[dict[str, Any]] = []
    token_ceiling = validated["summary"]["latex_token_recovered_ceiling"]
    for row in validated["block_results"]:
        if row["passed"]:
            continue
        kind = row["block_kind"]
        findings.append({
            "id": f"nougat_{kind}"[:80],
            "kind": "risk",
            "pattern": f"nougat:{row['gap_verdict']}:{kind}",
            "confidence": "high",
            "mechanism": (
                "Portable nougat.block_rollup/v1 from facebookresearch/nougat academic "
                "PDF→markdown LaTeX runs; no live Nougat GPU traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "nougat_block_decode_gap",
                "redacted_text": (
                    f"paper={validated['paper_id']}; ckpt={validated['checkpoint'][:24]}; "
                    f"crop={validated['page_crop_profile'][:16]}; "
                    f"blocks={row['blocks_decoded']}/{row['blocks_budget']}; "
                    f"latex_tok={row['latex_token_recovered']}/{row['latex_token_budget']}/"
                    f"{token_ceiling}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.nougat-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"nougat portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.nougat-discover-import",
        "benchmark_id": (
            f"nougat:{validated['paper_id']}:{validated['checkpoint']}:"
            f"{validated['page_crop_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Nougat per-academic-block-kind decode coverage before ship; "
            "each kind needs block decode floor, LaTeX token recovery floor, and "
            "latex-token ceiling — not olmOCR page VLM tokens or PaddleOCR text lines."
        ),
        "findings": findings,
    }