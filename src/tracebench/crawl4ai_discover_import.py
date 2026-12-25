"""Import portable Crawl4AI session URL rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CRAWL4AI_SCHEMA = "crawl4ai.session_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "crawl_shortfall",
    "md_overrun",
    "js_render_ceiling",
    "inconclusive",
})


def load_crawl4ai_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("crawl4ai portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("crawl4ai portable summary schema_version must be 1")
    report_schema = value.get("crawl4ai_schema", _CRAWL4AI_SCHEMA)
    if report_schema != _CRAWL4AI_SCHEMA:
        raise InputError(
            f"crawl4ai portable summary crawl4ai_schema must be {_CRAWL4AI_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    browser_profile = value.get("browser_profile")
    extract_profile = value.get("extract_profile")
    for label, field in (
        ("run_id", run_id),
        ("session_id", session_id),
        ("browser_profile", browser_profile),
        ("extract_profile", extract_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"crawl4ai portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("crawl4ai portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("crawl4ai portable summary summary.gate_verdict must be pass or fail")
    js_render_ceiling = summary.get("js_render_ceiling")
    if isinstance(js_render_ceiling, float):
        if not js_render_ceiling.is_integer() or js_render_ceiling < 0:
            raise InputError(
                "crawl4ai portable summary summary.js_render_ceiling must be a non-negative int"
            )
        js_render_ceiling = int(js_render_ceiling)
    if type(js_render_ceiling) is not int or js_render_ceiling < 0:
        raise InputError(
            "crawl4ai portable summary summary.js_render_ceiling must be a non-negative int"
        )
    for key in ("url_count", "urls_passed", "crawl_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"crawl4ai portable summary summary.{key} must be a non-negative int")
    url_count = summary["url_count"]
    urls_passed = summary["urls_passed"]
    shortfall_count = summary["crawl_shortfall_count"]
    raw_rows = value.get("url_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("crawl4ai portable summary url_results must be a non-empty array")
    if len(raw_rows) != url_count:
        raise InputError(
            "crawl4ai portable summary url_results length must match summary.url_count"
        )
    urls: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"crawl4ai portable summary url_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        url_key = row.get("url_key")
        urls_planned = row.get("urls_planned")
        urls_crawled = row.get("urls_crawled")
        md_tokens_budget = row.get("md_tokens_budget")
        md_tokens_extracted = row.get("md_tokens_extracted")
        js_render_depth = row.get("js_render_depth")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(url_key, str) or not url_key.strip():
            raise InputError(f"{where} url_key must be a non-empty string")
        if url_key in seen:
            raise InputError(f"duplicate url_key {url_key!r}")
        seen.add(url_key)
        if type(urls_planned) is not int or urls_planned < 1:
            raise InputError(f"{where} urls_planned must be a positive int")
        if type(urls_crawled) is not int or urls_crawled < 0:
            raise InputError(f"{where} urls_crawled must be a non-negative int")
        if type(md_tokens_budget) is not int or md_tokens_budget < 1:
            raise InputError(f"{where} md_tokens_budget must be a positive int")
        if type(md_tokens_extracted) is not int or md_tokens_extracted < 0:
            raise InputError(f"{where} md_tokens_extracted must be a non-negative int")
        if isinstance(js_render_depth, float):
            if not js_render_depth.is_integer() or js_render_depth < 0:
                raise InputError(f"{where} js_render_depth must be a non-negative int")
            js_render_depth = int(js_render_depth)
        if type(js_render_depth) is not int or js_render_depth < 0:
            raise InputError(f"{where} js_render_depth must be a non-negative int")
        if urls_crawled > urls_planned:
            raise InputError(f"{where} urls_crawled cannot exceed urls_planned")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            urls_crawled == urls_planned
            and md_tokens_extracted <= md_tokens_budget
            and js_render_depth <= js_render_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Crawl4AI crawl-URL contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed URLs must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "crawl_shortfall" and urls_crawled >= urls_planned:
                raise InputError(f"{where} crawl_shortfall requires urls_crawled below urls_planned")
            if gap_verdict == "md_overrun" and md_tokens_extracted <= md_tokens_budget:
                raise InputError(f"{where} md_overrun requires md_tokens_extracted above budget")
            if gap_verdict == "js_render_ceiling" and js_render_depth <= js_render_ceiling:
                raise InputError(
                    f"{where} js_render_ceiling requires js_render_depth above ceiling"
                )
        entry: dict[str, Any] = {
            "url_key": url_key.strip(),
            "urls_planned": urls_planned,
            "urls_crawled": urls_crawled,
            "md_tokens_budget": md_tokens_budget,
            "md_tokens_extracted": md_tokens_extracted,
            "js_render_depth": js_render_depth,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        urls.append(entry)
    if passed_seen != urls_passed:
        raise InputError("crawl4ai portable summary urls_passed must match passed url rows")
    expected_shortfall = url_count - urls_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "crawl4ai portable summary crawl_shortfall_count must equal failed url rows"
        )
    should_fail = urls_passed != url_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "crawl4ai portable summary gate_verdict pass requires every crawl URL covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("crawl4ai portable summary gate_verdict fail requires crawl URL gaps")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "browser_profile": browser_profile.strip(),
        "extract_profile": extract_profile.strip(),
        "crawl4ai_schema": _CRAWL4AI_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "js_render_ceiling": js_render_ceiling,
            "url_count": url_count,
            "urls_passed": urls_passed,
            "crawl_shortfall_count": shortfall_count,
        },
        "url_results": urls,
    }


def relai_audit_from_crawl4ai_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_crawl4ai_portable_summary(report)
    findings: list[dict[str, Any]] = []
    js_render_ceiling = validated["summary"]["js_render_ceiling"]
    for row in validated["url_results"]:
        if row["passed"]:
            continue
        key = row["url_key"]
        findings.append({
            "id": f"crawl4ai_{key}"[:80],
            "kind": "risk",
            "pattern": f"crawl4ai:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable crawl4ai.session_rollup/v1 from unclecode/crawl4ai async LLM-friendly "
                "web crawl; no live Crawl4AI browser traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "crawl4ai_url_gap",
                "redacted_text": (
                    f"session={validated['session_id'][:24]}; "
                    f"browser={validated['browser_profile'][:24]}; "
                    f"extract={validated['extract_profile'][:24]}; "
                    f"urls={row['urls_crawled']}/{row['urls_planned']}; "
                    f"md={row['md_tokens_extracted']}/{row['md_tokens_budget']}; "
                    f"js={row['js_render_depth']}/{js_render_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.crawl4ai-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"crawl4ai portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.crawl4ai-discover-import",
        "benchmark_id": (
            f"crawl4ai:{validated['session_id']}:{validated['browser_profile']}:"
            f"{validated['extract_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Crawl4AI per-crawl-URL session coverage before ship; "
            "each URL needs full crawl budget, markdown tokens within budget, and "
            "JS render depth at ceiling — not ScrapeGraphAI graph nodes."
        ),
        "findings": findings,
    }