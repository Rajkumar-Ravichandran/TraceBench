"""Import portable RAG-Anything modality-bundle rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RAG_ANYTHING_SCHEMA = "rag_anything.modality_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "modality_shortfall",
    "cross_modal_miss",
    "fusion_ceiling",
    "inconclusive",
})


def _non_neg_int(value: Any, label: str) -> int:
    if isinstance(value, float):
        if not value.is_integer() or value < 0:
            raise InputError(f"{label} must be a non-negative int")
        return int(value)
    if type(value) is not int or value < 0:
        raise InputError(f"{label} must be a non-negative int")
    return value


def _classify_gap(
    bundles_required: int,
    bundles_aligned: int,
    cross_modal_links_budget: int,
    cross_modal_links_matched: int,
    fusion_link_ceiling: int,
) -> str:
    if bundles_aligned < bundles_required:
        return "modality_shortfall"
    if cross_modal_links_matched >= cross_modal_links_budget:
        return "inconclusive"
    if (
        cross_modal_links_budget > fusion_link_ceiling
        and cross_modal_links_matched >= fusion_link_ceiling
    ):
        return "fusion_ceiling"
    return "cross_modal_miss"


def load_rag_anything_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("rag-anything portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("rag-anything portable summary schema_version must be 1")
    report_schema = value.get("rag_anything_schema", _RAG_ANYTHING_SCHEMA)
    if report_schema != _RAG_ANYTHING_SCHEMA:
        raise InputError(
            f"rag-anything portable summary rag_anything_schema must be {_RAG_ANYTHING_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    corpus_id = value.get("corpus_id")
    fusion_profile = value.get("fusion_profile")
    embed_profile = value.get("embed_profile")
    for label, field in (
        ("run_id", run_id),
        ("corpus_id", corpus_id),
        ("fusion_profile", fusion_profile),
        ("embed_profile", embed_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"rag-anything portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("rag-anything portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("rag-anything portable summary summary.gate_verdict must be pass or fail")
    fusion_link_ceiling = _non_neg_int(
        summary.get("fusion_link_ceiling"),
        "rag-anything portable summary summary.fusion_link_ceiling",
    )
    for key in ("modality_count", "modalities_passed", "modality_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"rag-anything portable summary summary.{key} must be a non-negative int")
    modality_count = summary["modality_count"]
    modalities_passed = summary["modalities_passed"]
    shortfall_count = summary["modality_shortfall_count"]
    raw_rows = value.get("modality_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("rag-anything portable summary modality_results must be a non-empty array")
    if len(raw_rows) != modality_count:
        raise InputError(
            "rag-anything portable summary modality_results length must match summary.modality_count"
        )
    modalities: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"rag-anything portable summary modality_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        modality_key = row.get("modality_key")
        bundles_required = row.get("bundles_required")
        bundles_aligned = row.get("bundles_aligned")
        cross_modal_links_budget = row.get("cross_modal_links_budget")
        cross_modal_links_matched = row.get("cross_modal_links_matched")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(modality_key, str) or not modality_key.strip():
            raise InputError(f"{where} modality_key must be a non-empty string")
        if modality_key in seen:
            raise InputError(f"duplicate modality_key {modality_key!r}")
        seen.add(modality_key)
        if type(bundles_required) is not int or bundles_required < 1:
            raise InputError(f"{where} bundles_required must be a positive int")
        if type(bundles_aligned) is not int or bundles_aligned < 0:
            raise InputError(f"{where} bundles_aligned must be a non-negative int")
        cross_modal_links_budget = _non_neg_int(
            cross_modal_links_budget, f"{where} cross_modal_links_budget"
        )
        cross_modal_links_matched = _non_neg_int(
            cross_modal_links_matched, f"{where} cross_modal_links_matched"
        )
        if bundles_aligned > bundles_required:
            raise InputError(f"{where} bundles_aligned cannot exceed bundles_required")
        if cross_modal_links_matched > cross_modal_links_budget:
            raise InputError(f"{where} cross_modal_links_matched cannot exceed cross_modal_links_budget")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            bundles_aligned == bundles_required
            and cross_modal_links_matched >= cross_modal_links_budget
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match RAG-Anything modality bundle contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed modalities must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            expected_gap = _classify_gap(
                bundles_required,
                bundles_aligned,
                cross_modal_links_budget,
                cross_modal_links_matched,
                fusion_link_ceiling,
            )
            if gap_verdict != expected_gap:
                raise InputError(f"{where} gap_verdict must be {expected_gap!r} for row metrics")
            if gap_verdict == "modality_shortfall" and bundles_aligned >= bundles_required:
                raise InputError(f"{where} modality_shortfall requires bundles_aligned below required")
            if gap_verdict == "cross_modal_miss" and (
                bundles_aligned < bundles_required
                or cross_modal_links_matched >= cross_modal_links_budget
            ):
                raise InputError(
                    f"{where} cross_modal_miss requires full bundles and links below budget"
                )
            if gap_verdict == "fusion_ceiling" and (
                bundles_aligned < bundles_required
                or cross_modal_links_matched >= cross_modal_links_budget
                or cross_modal_links_budget <= fusion_link_ceiling
                or cross_modal_links_matched < fusion_link_ceiling
            ):
                raise InputError(
                    f"{where} fusion_ceiling requires aligned bundles, "
                    "links below budget at fusion_link_ceiling"
                )
        entry: dict[str, Any] = {
            "modality_key": modality_key.strip(),
            "bundles_required": bundles_required,
            "bundles_aligned": bundles_aligned,
            "cross_modal_links_budget": cross_modal_links_budget,
            "cross_modal_links_matched": cross_modal_links_matched,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        modalities.append(entry)
    if passed_seen != modalities_passed:
        raise InputError(
            "rag-anything portable summary modalities_passed must match passed modality rows"
        )
    expected_shortfall = modality_count - modalities_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "rag-anything portable summary modality_shortfall_count must equal failed modalities"
        )
    should_fail = modalities_passed != modality_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "rag-anything portable summary gate_verdict pass requires every modality bundle covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("rag-anything portable summary gate_verdict fail requires modality gaps")
    return {
        "run_id": run_id.strip(),
        "corpus_id": corpus_id.strip(),
        "fusion_profile": fusion_profile.strip(),
        "embed_profile": embed_profile.strip(),
        "rag_anything_schema": _RAG_ANYTHING_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "fusion_link_ceiling": fusion_link_ceiling,
            "modality_count": modality_count,
            "modalities_passed": modalities_passed,
            "modality_shortfall_count": shortfall_count,
        },
        "modality_results": modalities,
    }


def relai_audit_from_rag_anything_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_rag_anything_portable_summary(report)
    findings: list[dict[str, Any]] = []
    fusion_ceiling = validated["summary"]["fusion_link_ceiling"]
    for row in validated["modality_results"]:
        if row["passed"]:
            continue
        key = row["modality_key"]
        findings.append({
            "id": f"rag_anything_{key}"[:80],
            "kind": "risk",
            "pattern": f"rag_anything:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable rag_anything.modality_rollup/v1 from HKUDS/RAG-Anything multimodal "
                "text/image/table pipeline; no live RAG-Anything API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "rag_anything_modality_gap",
                "redacted_text": (
                    f"corpus={validated['corpus_id'][:24]}; "
                    f"fusion={validated['fusion_profile'][:24]}; "
                    f"embed={validated['embed_profile'][:24]}; "
                    f"bundles={row['bundles_aligned']}/{row['bundles_required']}; "
                    f"links={row['cross_modal_links_matched']}/"
                    f"{row['cross_modal_links_budget']}; "
                    f"fusion_ceiling={fusion_ceiling}; "
                    f"{row['failure_summary'][:48]}"
                )[:200],
            }],
            "source": "tracebench.rag-anything-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            "rag-anything portable summary produced more than "
            f"{_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.rag-anything-discover-import",
        "benchmark_id": (
            f"rag_anything:{validated['corpus_id']}:{validated['fusion_profile']}:"
            f"{validated['embed_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest RAG-Anything per-modality bundle coverage before ship; each modality needs "
            "full bundle alignment and cross-modal links within budget — not MinerU block types "
            "or LightRAG community clusters."
        ),
        "findings": findings,
    }