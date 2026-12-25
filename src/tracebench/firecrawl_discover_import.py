"""Import portable Firecrawl crawl-page rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_FIRECRAWL_SCHEMA = "firecrawl.crawl_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "fetch_shortfall",
    "block_spike",
    "depth_ceiling",
    "inconclusive",
})


def load_firecrawl_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("firecrawl portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("firecrawl portable summary schema_version must be 1")
    report_schema = value.get("firecrawl_schema", _FIRECRAWL_SCHEMA)
    if report_schema != _FIRECRAWL_SCHEMA:
        raise InputError(
            f"firecrawl portable summary firecrawl_schema must be {_FIRECRAWL_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    crawl_id = value.get("crawl_id")
    site_profile = value.get("site_profile")
    render_profile = value.get("render_profile")
    for label, field in (
        ("run_id", run_id),
        ("crawl_id", crawl_id),
        ("site_profile", site_profile),
        ("render_profile", render_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"firecrawl portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("firecrawl portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("firecrawl portable summary summary.gate_verdict must be pass or fail")
    depth_ceiling = summary.get("depth_ceiling")
    if isinstance(depth_ceiling, float):
        if not depth_ceiling.is_integer() or depth_ceiling < 0:
            raise InputError(
                "firecrawl portable summary summary.depth_ceiling must be a non-negative int"
            )
        depth_ceiling = int(depth_ceiling)
    if type(depth_ceiling) is not int or depth_ceiling < 0:
        raise InputError(
            "firecrawl portable summary summary.depth_ceiling must be a non-negative int"
        )
    block_spike_ceiling = summary.get("block_spike_ceiling")
    if isinstance(block_spike_ceiling, float):
        if not block_spike_ceiling.is_integer() or block_spike_ceiling < 0:
            raise InputError(
                "firecrawl portable summary summary.block_spike_ceiling must be a non-negative int"
            )
        block_spike_ceiling = int(block_spike_ceiling)
    if type(block_spike_ceiling) is not int or block_spike_ceiling < 0:
        raise InputError(
            "firecrawl portable summary summary.block_spike_ceiling must be a non-negative int"
        )
    for key in ("page_count", "pages_passed", "fetch_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"firecrawl portable summary summary.{key} must be a non-negative int")
    page_count = summary["page_count"]
    pages_passed = summary["pages_passed"]
    shortfall_count = summary["fetch_shortfall_count"]
    raw_rows = value.get("page_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("firecrawl portable summary page_results must be a non-empty array")
    if len(raw_rows) != page_count:
        raise InputError(
            "firecrawl portable summary page_results length must match summary.page_count"
        )
    pages: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"firecrawl portable summary page_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        page_key = row.get("page_key")
        pages_budget = row.get("pages_budget")
        pages_fetched = row.get("pages_fetched")
        links_discovered = row.get("links_discovered")
        blocked_hits = row.get("blocked_hits")
        crawl_depth = row.get("crawl_depth")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(page_key, str) or not page_key.strip():
            raise InputError(f"{where} page_key must be a non-empty string")
        if page_key in seen:
            raise InputError(f"duplicate page_key {page_key!r}")
        seen.add(page_key)
        if type(pages_budget) is not int or pages_budget < 1:
            raise InputError(f"{where} pages_budget must be a positive int")
        if type(pages_fetched) is not int or pages_fetched < 0:
            raise InputError(f"{where} pages_fetched must be a non-negative int")
        if type(links_discovered) is not int or links_discovered < 0:
            raise InputError(f"{where} links_discovered must be a non-negative int")
        if type(blocked_hits) is not int or blocked_hits < 0:
            raise InputError(f"{where} blocked_hits must be a non-negative int")
        if isinstance(crawl_depth, float):
            if not crawl_depth.is_integer() or crawl_depth < 0:
                raise InputError(f"{where} crawl_depth must be a non-negative int")
            crawl_depth = int(crawl_depth)
        if type(crawl_depth) is not int or crawl_depth < 0:
            raise InputError(f"{where} crawl_depth must be a non-negative int")
        if pages_fetched > pages_budget:
            raise InputError(f"{where} pages_fetched cannot exceed pages_budget")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            pages_fetched == pages_budget
            and blocked_hits <= block_spike_ceiling
            and crawl_depth <= depth_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Firecrawl crawl-page contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed pages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "fetch_shortfall" and pages_fetched >= pages_budget:
                raise InputError(f"{where} fetch_shortfall requires pages_fetched below budget")
            if gap_verdict == "block_spike" and blocked_hits <= block_spike_ceiling:
                raise InputError(f"{where} block_spike requires blocked_hits above ceiling")
            if gap_verdict == "depth_ceiling" and crawl_depth <= depth_ceiling:
                raise InputError(f"{where} depth_ceiling requires crawl_depth above ceiling")
        entry: dict[str, Any] = {
            "page_key": page_key.strip(),
            "pages_budget": pages_budget,
            "pages_fetched": pages_fetched,
            "links_discovered": links_discovered,
            "blocked_hits": blocked_hits,
            "crawl_depth": crawl_depth,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        pages.append(entry)
    if passed_seen != pages_passed:
        raise InputError("firecrawl portable summary pages_passed must match passed page rows")
    expected_shortfall = page_count - pages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "firecrawl portable summary fetch_shortfall_count must equal failed page rows"
        )
    should_fail = pages_passed != page_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "firecrawl portable summary gate_verdict pass requires every crawl page covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("firecrawl portable summary gate_verdict fail requires crawl page gaps")
    return {
        "run_id": run_id.strip(),
        "crawl_id": crawl_id.strip(),
        "site_profile": site_profile.strip(),
        "render_profile": render_profile.strip(),
        "firecrawl_schema": _FIRECRAWL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "depth_ceiling": depth_ceiling,
            "block_spike_ceiling": block_spike_ceiling,
            "page_count": page_count,
            "pages_passed": pages_passed,
            "fetch_shortfall_count": shortfall_count,
        },
        "page_results": pages,
    }


def relai_audit_from_firecrawl_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_firecrawl_portable_summary(report)
    findings: list[dict[str, Any]] = []
    depth_ceiling = validated["summary"]["depth_ceiling"]
    block_ceiling = validated["summary"]["block_spike_ceiling"]
    for row in validated["page_results"]:
        if row["passed"]:
            continue
        key = row["page_key"]
        findings.append({
            "id": f"firecrawl_{key}"[:80],
            "kind": "risk",
            "pattern": f"firecrawl:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable firecrawl.crawl_rollup/v1 from mendableai/firecrawl web crawl/scrape; "
                "no live Firecrawl API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "firecrawl_page_gap",
                "redacted_text": (
                    f"crawl={validated['crawl_id'][:24]}; "
                    f"site={validated['site_profile'][:24]}; "
                    f"render={validated['render_profile'][:24]}; "
                    f"pages={row['pages_fetched']}/{row['pages_budget']}; "
                    f"links={row['links_discovered']}; "
                    f"blocks={row['blocked_hits']}/{block_ceiling}; "
                    f"depth={row['crawl_depth']}/{depth_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.firecrawl-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"firecrawl portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.firecrawl-discover-import",
        "benchmark_id": (
            f"firecrawl:{validated['crawl_id']}:{validated['site_profile']}:"
            f"{validated['render_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Firecrawl per-crawl-page coverage before ship; "
            "each page needs full fetch budget, blocked hits within spike ceiling, and "
            "crawl depth at ceiling — not Cognee ingest graph nodes."
        ),
        "findings": findings,
    }