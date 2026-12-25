"""Import portable Jina Reader fetch-chunk rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_JINA_SCHEMA = "jina.reader_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "chunk_shortfall",
    "token_overrun",
    "render_ceiling",
    "inconclusive",
})


def load_jina_reader_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("jina reader portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("jina reader portable summary schema_version must be 1")
    report_schema = value.get("jina_schema", _JINA_SCHEMA)
    if report_schema != _JINA_SCHEMA:
        raise InputError(
            f"jina reader portable summary jina_schema must be {_JINA_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    fetch_id = value.get("fetch_id")
    url_profile = value.get("url_profile")
    render_mode = value.get("render_mode")
    for label, field in (
        ("run_id", run_id),
        ("fetch_id", fetch_id),
        ("url_profile", url_profile),
        ("render_mode", render_mode),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"jina reader portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("jina reader portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("jina reader portable summary summary.gate_verdict must be pass or fail")
    render_ceiling = summary.get("render_ceiling")
    if isinstance(render_ceiling, float):
        if not render_ceiling.is_integer() or render_ceiling < 1:
            raise InputError(
                "jina reader portable summary summary.render_ceiling must be a positive int"
            )
        render_ceiling = int(render_ceiling)
    if type(render_ceiling) is not int or render_ceiling < 1:
        raise InputError(
            "jina reader portable summary summary.render_ceiling must be a positive int"
        )
    for key in ("chunk_count", "chunks_passed", "chunk_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"jina reader portable summary summary.{key} must be a non-negative int")
    chunk_count = summary["chunk_count"]
    chunks_passed = summary["chunks_passed"]
    shortfall_count = summary["chunk_shortfall_count"]
    raw_rows = value.get("chunk_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("jina reader portable summary chunk_results must be a non-empty array")
    if len(raw_rows) != chunk_count:
        raise InputError(
            "jina reader portable summary chunk_results length must match summary.chunk_count"
        )
    chunks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"jina reader portable summary chunk_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        chunk_key = row.get("chunk_key")
        chunks_budget = row.get("chunks_budget")
        chunks_extracted = row.get("chunks_extracted")
        tokens_budget = row.get("tokens_budget")
        tokens_extracted = row.get("tokens_extracted")
        render_ms = row.get("render_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(chunk_key, str) or not chunk_key.strip():
            raise InputError(f"{where} chunk_key must be a non-empty string")
        if chunk_key in seen:
            raise InputError(f"duplicate chunk_key {chunk_key!r}")
        seen.add(chunk_key)
        if type(chunks_budget) is not int or chunks_budget < 1:
            raise InputError(f"{where} chunks_budget must be a positive int")
        if type(chunks_extracted) is not int or chunks_extracted < 0:
            raise InputError(f"{where} chunks_extracted must be a non-negative int")
        if type(tokens_budget) is not int or tokens_budget < 1:
            raise InputError(f"{where} tokens_budget must be a positive int")
        if type(tokens_extracted) is not int or tokens_extracted < 0:
            raise InputError(f"{where} tokens_extracted must be a non-negative int")
        if type(render_ms) is not int or render_ms < 0:
            raise InputError(f"{where} render_ms must be a non-negative int")
        if chunks_extracted > chunks_budget:
            raise InputError(f"{where} chunks_extracted cannot exceed chunks_budget")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            chunks_extracted == chunks_budget
            and tokens_extracted <= tokens_budget
            and render_ms <= render_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Jina Reader fetch-chunk contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed chunks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "chunk_shortfall" and chunks_extracted >= chunks_budget:
                raise InputError(
                    f"{where} chunk_shortfall requires chunks_extracted below chunks_budget"
                )
            if gap_verdict == "token_overrun" and tokens_extracted <= tokens_budget:
                raise InputError(f"{where} token_overrun requires tokens_extracted above tokens_budget")
            if gap_verdict == "render_ceiling" and render_ms <= render_ceiling:
                raise InputError(f"{where} render_ceiling requires render_ms above ceiling")
        entry: dict[str, Any] = {
            "chunk_key": chunk_key.strip(),
            "chunks_budget": chunks_budget,
            "chunks_extracted": chunks_extracted,
            "tokens_budget": tokens_budget,
            "tokens_extracted": tokens_extracted,
            "render_ms": render_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        chunks.append(entry)
    if passed_seen != chunks_passed:
        raise InputError("jina reader portable summary chunks_passed must match passed chunk rows")
    expected_shortfall = chunk_count - chunks_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "jina reader portable summary chunk_shortfall_count must equal failed chunks"
        )
    should_fail = chunks_passed != chunk_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "jina reader portable summary gate_verdict pass requires every fetch chunk covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("jina reader portable summary gate_verdict fail requires chunk gaps")
    return {
        "run_id": run_id.strip(),
        "fetch_id": fetch_id.strip(),
        "url_profile": url_profile.strip(),
        "render_mode": render_mode.strip(),
        "jina_schema": _JINA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "render_ceiling": render_ceiling,
            "chunk_count": chunk_count,
            "chunks_passed": chunks_passed,
            "chunk_shortfall_count": shortfall_count,
        },
        "chunk_results": chunks,
    }


def relai_audit_from_jina_reader_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_jina_reader_portable_summary(report)
    findings: list[dict[str, Any]] = []
    render_ceiling = validated["summary"]["render_ceiling"]
    for row in validated["chunk_results"]:
        if row["passed"]:
            continue
        key = row["chunk_key"]
        findings.append({
            "id": f"jina_reader_{key}"[:80],
            "kind": "risk",
            "pattern": f"jina_reader:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable jina.reader_rollup/v1 from jina-ai/Reader URL-to-markdown fetch; "
                "no live r.jina.ai traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "jina_reader_chunk_gap",
                "redacted_text": (
                    f"fetch={validated['fetch_id'][:24]}; "
                    f"url={validated['url_profile'][:24]}; "
                    f"render={validated['render_mode'][:24]}; "
                    f"chunks={row['chunks_extracted']}/{row['chunks_budget']}; "
                    f"tokens={row['tokens_extracted']}/{row['tokens_budget']}; "
                    f"render_ms={row['render_ms']}/{render_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.jina-reader-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"jina reader portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.jina-reader-discover-import",
        "benchmark_id": (
            f"jina_reader:{validated['fetch_id']}:{validated['url_profile']}:"
            f"{validated['render_mode']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Jina Reader per-fetch-chunk coverage before ship; "
            "each chunk needs full extraction budget, tokens within budget, and "
            "render time at ceiling — not Firecrawl multi-page crawl rows."
        ),
        "findings": findings,
    }