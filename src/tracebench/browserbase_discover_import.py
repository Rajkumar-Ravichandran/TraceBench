"""Import portable Browserbase hosted-browser session rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_BROWSERBASE_SCHEMA = "browserbase.session_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "connect_latency_spike",
    "page_load_shortfall",
    "tab_ceiling",
    "inconclusive",
})


def load_browserbase_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("browserbase portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("browserbase portable summary schema_version must be 1")
    report_schema = value.get("browserbase_schema", _BROWSERBASE_SCHEMA)
    if report_schema != _BROWSERBASE_SCHEMA:
        raise InputError(
            f"browserbase portable summary browserbase_schema must be {_BROWSERBASE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    project_id = value.get("project_id")
    region_profile = value.get("region_profile")
    sdk_profile = value.get("sdk_profile")
    for label, field in (
        ("run_id", run_id),
        ("project_id", project_id),
        ("region_profile", region_profile),
        ("sdk_profile", sdk_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"browserbase portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("browserbase portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("browserbase portable summary summary.gate_verdict must be pass or fail")
    for key in ("session_count", "sessions_passed", "readiness_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"browserbase portable summary summary.{key} must be a non-negative int")
    session_count = summary["session_count"]
    sessions_passed = summary["sessions_passed"]
    shortfall_count = summary["readiness_shortfall_count"]
    raw_rows = value.get("session_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("browserbase portable summary session_results must be a non-empty array")
    if len(raw_rows) != session_count:
        raise InputError(
            "browserbase portable summary session_results length must match summary.session_count"
        )
    sessions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"browserbase portable summary session_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        session_key = row.get("session_key")
        connect_latency_ms = row.get("connect_latency_ms")
        connect_latency_budget_ms = row.get("connect_latency_budget_ms")
        page_load_ms = row.get("page_load_ms")
        page_load_budget_ms = row.get("page_load_budget_ms")
        concurrent_tabs = row.get("concurrent_tabs")
        tab_ceiling = row.get("tab_ceiling")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(session_key, str) or not session_key.strip():
            raise InputError(f"{where} session_key must be a non-empty string")
        if session_key in seen:
            raise InputError(f"duplicate session_key {session_key!r}")
        seen.add(session_key)
        if type(connect_latency_budget_ms) is not int or connect_latency_budget_ms < 1:
            raise InputError(f"{where} connect_latency_budget_ms must be a positive int")
        if type(connect_latency_ms) is not int or connect_latency_ms < 0:
            raise InputError(f"{where} connect_latency_ms must be a non-negative int")
        if type(page_load_budget_ms) is not int or page_load_budget_ms < 1:
            raise InputError(f"{where} page_load_budget_ms must be a positive int")
        if type(page_load_ms) is not int or page_load_ms < 0:
            raise InputError(f"{where} page_load_ms must be a non-negative int")
        if type(tab_ceiling) is not int or tab_ceiling < 1:
            raise InputError(f"{where} tab_ceiling must be a positive int")
        if type(concurrent_tabs) is not int or concurrent_tabs < 0:
            raise InputError(f"{where} concurrent_tabs must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        connect_ok = connect_latency_ms <= connect_latency_budget_ms
        page_load_ok = page_load_ms <= page_load_budget_ms
        tabs_ok = concurrent_tabs <= tab_ceiling
        should_pass = connect_ok and page_load_ok and tabs_ok
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Browserbase per-session hosted browser contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed session rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "connect_latency_spike" and connect_ok:
                raise InputError(
                    f"{where} connect_latency_spike requires connect_latency_ms above budget"
                )
            if gap_verdict == "page_load_shortfall" and not (
                connect_ok and page_load_ms > page_load_budget_ms
            ):
                raise InputError(
                    f"{where} page_load_shortfall requires connect budget met with "
                    "page_load_ms above page_load_budget_ms"
                )
            if gap_verdict == "tab_ceiling" and not (
                connect_ok and page_load_ok and concurrent_tabs > tab_ceiling
            ):
                raise InputError(
                    f"{where} tab_ceiling requires connect and page-load budgets met with "
                    "concurrent_tabs above tab_ceiling"
                )
        entry: dict[str, Any] = {
            "session_key": session_key.strip(),
            "connect_latency_ms": connect_latency_ms,
            "connect_latency_budget_ms": connect_latency_budget_ms,
            "page_load_ms": page_load_ms,
            "page_load_budget_ms": page_load_budget_ms,
            "concurrent_tabs": concurrent_tabs,
            "tab_ceiling": tab_ceiling,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        sessions.append(entry)
    if passed_seen != sessions_passed:
        raise InputError(
            "browserbase portable summary sessions_passed must match passed session rows"
        )
    expected_shortfall = session_count - sessions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "browserbase portable summary readiness_shortfall_count must equal failed sessions"
        )
    should_fail = sessions_passed != session_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "browserbase portable summary gate_verdict pass requires every session ready"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("browserbase portable summary gate_verdict fail requires session gaps")
    return {
        "run_id": run_id.strip(),
        "project_id": project_id.strip(),
        "region_profile": region_profile.strip(),
        "sdk_profile": sdk_profile.strip(),
        "browserbase_schema": _BROWSERBASE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "session_count": session_count,
            "sessions_passed": sessions_passed,
            "readiness_shortfall_count": shortfall_count,
        },
        "session_results": sessions,
    }


def relai_audit_from_browserbase_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_browserbase_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["session_results"]:
        if row["passed"]:
            continue
        key = row["session_key"]
        findings.append({
            "id": f"browserbase_{key}"[:80],
            "kind": "risk",
            "pattern": f"browserbase:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable browserbase.session_rollup/v1 from browserbase/mcp or "
                "browserbase/sdk hosted browser distill; no live Browserbase traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "browserbase_session_gap",
                "redacted_text": (
                    f"project={validated['project_id'][:20]}; "
                    f"region={validated['region_profile'][:16]}; "
                    f"sdk={validated['sdk_profile'][:24]}; "
                    f"connect_ms={row['connect_latency_ms']}/{row['connect_latency_budget_ms']}; "
                    f"page_load_ms={row['page_load_ms']}/{row['page_load_budget_ms']}; "
                    f"tabs={row['concurrent_tabs']}/{row['tab_ceiling']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.browserbase-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"browserbase portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.browserbase-discover-import",
        "benchmark_id": (
            f"browserbase:{validated['project_id']}:{validated['region_profile']}:"
            f"{validated['sdk_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Browserbase per-session connect latency, page load budget, and concurrent "
            "tab ceiling before ship — not Stagehand action rows, browser-use navigation steps, "
            "or Skyvern workflow step success budgets."
        ),
        "findings": findings,
    }