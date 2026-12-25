"""Import portable GraphRAG community-report rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_GRAPHRAG_SCHEMA = "graphrag.community_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "report_shortfall",
    "claim_overrun",
    "leakage_ceiling",
    "inconclusive",
})


def load_graphrag_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("graphrag portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("graphrag portable summary schema_version must be 1")
    report_schema = value.get("graphrag_schema", _GRAPHRAG_SCHEMA)
    if report_schema != _GRAPHRAG_SCHEMA:
        raise InputError(
            f"graphrag portable summary graphrag_schema must be {_GRAPHRAG_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    index_id = value.get("index_id")
    llm_profile = value.get("llm_profile")
    community_level = value.get("community_level")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("graphrag portable summary run_id must be a non-empty string")
    if not isinstance(index_id, str) or not index_id.strip():
        raise InputError("graphrag portable summary index_id must be a non-empty string")
    if not isinstance(llm_profile, str) or not llm_profile.strip():
        raise InputError("graphrag portable summary llm_profile must be a non-empty string")
    if type(community_level) is not int or community_level < 0:
        raise InputError("graphrag portable summary community_level must be a non-negative int")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("graphrag portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("graphrag portable summary summary.gate_verdict must be pass or fail")
    leakage_ceiling = summary.get("leakage_ceiling")
    if isinstance(leakage_ceiling, float):
        if not leakage_ceiling.is_integer() or leakage_ceiling < 0:
            raise InputError(
                "graphrag portable summary summary.leakage_ceiling must be a non-negative int"
            )
        leakage_ceiling = int(leakage_ceiling)
    if type(leakage_ceiling) is not int or leakage_ceiling < 0:
        raise InputError(
            "graphrag portable summary summary.leakage_ceiling must be a non-negative int"
        )
    for key in ("report_count", "reports_passed", "report_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"graphrag portable summary summary.{key} must be a non-negative int")
    report_count = summary["report_count"]
    reports_passed = summary["reports_passed"]
    shortfall_count = summary["report_shortfall_count"]
    raw_rows = value.get("report_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("graphrag portable summary report_results must be a non-empty array")
    if len(raw_rows) != report_count:
        raise InputError(
            "graphrag portable summary report_results length must match summary.report_count"
        )
    reports: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"graphrag portable summary report_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        report_key = row.get("report_key")
        reports_required = row.get("reports_required")
        reports_generated = row.get("reports_generated")
        claims_budget = row.get("claims_budget")
        claims_extracted = row.get("claims_extracted")
        claim_leakage = row.get("claim_leakage")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(report_key, str) or not report_key.strip():
            raise InputError(f"{where} report_key must be a non-empty string")
        if report_key in seen:
            raise InputError(f"duplicate report_key {report_key!r}")
        seen.add(report_key)
        if type(reports_required) is not int or reports_required < 1:
            raise InputError(f"{where} reports_required must be a positive int")
        if type(reports_generated) is not int or reports_generated < 0:
            raise InputError(f"{where} reports_generated must be a non-negative int")
        if type(claims_budget) is not int or claims_budget < 1:
            raise InputError(f"{where} claims_budget must be a positive int")
        if type(claims_extracted) is not int or claims_extracted < 0:
            raise InputError(f"{where} claims_extracted must be a non-negative int")
        if isinstance(claim_leakage, float):
            if not claim_leakage.is_integer() or claim_leakage < 0:
                raise InputError(f"{where} claim_leakage must be a non-negative int")
            claim_leakage = int(claim_leakage)
        if type(claim_leakage) is not int or claim_leakage < 0:
            raise InputError(f"{where} claim_leakage must be a non-negative int")
        if reports_generated > reports_required:
            raise InputError(f"{where} reports_generated cannot exceed reports_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            reports_generated == reports_required
            and claims_extracted <= claims_budget
            and claim_leakage <= leakage_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match GraphRAG community report contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed reports must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "report_shortfall" and reports_generated >= reports_required:
                raise InputError(
                    f"{where} report_shortfall requires reports_generated below reports_required"
                )
            if gap_verdict == "claim_overrun" and claims_extracted <= claims_budget:
                raise InputError(
                    f"{where} claim_overrun requires claims_extracted above claims_budget"
                )
            if gap_verdict == "leakage_ceiling" and claim_leakage <= leakage_ceiling:
                raise InputError(
                    f"{where} leakage_ceiling requires claim_leakage above ceiling"
                )
        entry: dict[str, Any] = {
            "report_key": report_key.strip(),
            "reports_required": reports_required,
            "reports_generated": reports_generated,
            "claims_budget": claims_budget,
            "claims_extracted": claims_extracted,
            "claim_leakage": claim_leakage,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        reports.append(entry)
    if passed_seen != reports_passed:
        raise InputError(
            "graphrag portable summary reports_passed must match passed report rows"
        )
    expected_shortfall = report_count - reports_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "graphrag portable summary report_shortfall_count must equal failed report rows"
        )
    should_fail = reports_passed != report_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "graphrag portable summary gate_verdict pass requires every community report covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("graphrag portable summary gate_verdict fail requires report gaps")
    return {
        "run_id": run_id.strip(),
        "index_id": index_id.strip(),
        "community_level": community_level,
        "llm_profile": llm_profile.strip(),
        "graphrag_schema": _GRAPHRAG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "leakage_ceiling": leakage_ceiling,
            "report_count": report_count,
            "reports_passed": reports_passed,
            "report_shortfall_count": shortfall_count,
        },
        "report_results": reports,
    }


def relai_audit_from_graphrag_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_graphrag_portable_summary(report)
    findings: list[dict[str, Any]] = []
    leakage_ceiling = validated["summary"]["leakage_ceiling"]
    for row in validated["report_results"]:
        if row["passed"]:
            continue
        key = row["report_key"]
        findings.append({
            "id": f"graphrag_{key}"[:80],
            "kind": "risk",
            "pattern": f"graphrag:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable graphrag.community_rollup/v1 from microsoft/graphrag community-summary "
                "index; no live GraphRAG API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "graphrag_community_report_gap",
                "redacted_text": (
                    f"index={validated['index_id'][:24]}; "
                    f"level={validated['community_level']}; "
                    f"llm={validated['llm_profile'][:24]}; "
                    f"reports={row['reports_generated']}/{row['reports_required']}; "
                    f"claims={row['claims_extracted']}/{row['claims_budget']}; "
                    f"leakage={row['claim_leakage']}/{leakage_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.graphrag-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"graphrag portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.graphrag-discover-import",
        "benchmark_id": (
            f"graphrag:{validated['index_id']}:{validated['community_level']}:"
            f"{validated['llm_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest GraphRAG per-community report coverage before ship; "
            "each community report needs full report generation, claims within budget, and "
            "claim leakage at ceiling — not LightRAG community vector hits."
        ),
        "findings": findings,
    }