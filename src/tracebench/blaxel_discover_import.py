"""Import portable Blaxel per-sandbox isolation rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_BLAXEL_SCHEMA = "blaxel.sandbox_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "egress_budget_shortfall",
    "fs_quota_shortfall",
    "session_ttl_ceiling",
    "inconclusive",
})


def load_blaxel_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("blaxel portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("blaxel portable summary schema_version must be 1")
    report_schema = value.get("blaxel_schema", _BLAXEL_SCHEMA)
    if report_schema != _BLAXEL_SCHEMA:
        raise InputError(f"blaxel portable summary blaxel_schema must be {_BLAXEL_SCHEMA!r}")
    run_id = value.get("run_id")
    org_id = value.get("org_id")
    sandbox_pool_id = value.get("sandbox_pool_id")
    runtime_profile = value.get("runtime_profile")
    region = value.get("region")
    for label, field in (
        ("run_id", run_id),
        ("org_id", org_id),
        ("sandbox_pool_id", sandbox_pool_id),
        ("runtime_profile", runtime_profile),
        ("region", region),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"blaxel portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("blaxel portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("blaxel portable summary summary.gate_verdict must be pass or fail")
    for key in ("sandbox_count", "sandboxes_passed", "sandbox_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"blaxel portable summary summary.{key} must be a non-negative int")
    sandbox_count = summary["sandbox_count"]
    sandboxes_passed = summary["sandboxes_passed"]
    shortfall_count = summary["sandbox_shortfall_count"]
    raw_rows = value.get("sandbox_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("blaxel portable summary sandbox_results must be a non-empty array")
    if len(raw_rows) != sandbox_count:
        raise InputError(
            "blaxel portable summary sandbox_results length must match summary.sandbox_count"
        )
    sandboxes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"blaxel portable summary sandbox_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        sandbox_key = row.get("sandbox_key")
        egress_budget = row.get("egress_budget_mebi")
        egress_headroom = row.get("egress_headroom_mebi")
        fs_quota_budget = row.get("fs_quota_budget_mebi")
        fs_quota_headroom = row.get("fs_quota_headroom_mebi")
        session_ttl_ceiling = row.get("session_ttl_ceiling_ms")
        session_ttl = row.get("session_ttl_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(sandbox_key, str) or not sandbox_key.strip():
            raise InputError(f"{where} sandbox_key must be a non-empty string")
        if sandbox_key in seen:
            raise InputError(f"duplicate sandbox_key {sandbox_key!r}")
        seen.add(sandbox_key)
        if type(egress_budget) is not int or egress_budget < 1:
            raise InputError(f"{where} egress_budget_mebi must be a positive int")
        if type(egress_headroom) is not int or egress_headroom < 0:
            raise InputError(f"{where} egress_headroom_mebi must be a non-negative int")
        if type(fs_quota_budget) is not int or fs_quota_budget < 1:
            raise InputError(f"{where} fs_quota_budget_mebi must be a positive int")
        if type(fs_quota_headroom) is not int or fs_quota_headroom < 0:
            raise InputError(f"{where} fs_quota_headroom_mebi must be a non-negative int")
        if type(session_ttl_ceiling) is not int or session_ttl_ceiling < 1:
            raise InputError(f"{where} session_ttl_ceiling_ms must be a positive int")
        if type(session_ttl) is not int or session_ttl < 0:
            raise InputError(f"{where} session_ttl_ms must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            egress_headroom >= egress_budget
            and fs_quota_headroom >= fs_quota_budget
            and session_ttl <= session_ttl_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Blaxel per-sandbox isolation budget contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed sandbox rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "egress_budget_shortfall" and egress_headroom >= egress_budget:
                raise InputError(
                    f"{where} egress_budget_shortfall requires egress_headroom_mebi below budget"
                )
            if gap_verdict == "fs_quota_shortfall" and fs_quota_headroom >= fs_quota_budget:
                raise InputError(
                    f"{where} fs_quota_shortfall requires fs_quota_headroom_mebi below budget"
                )
            if gap_verdict == "session_ttl_ceiling" and not (
                egress_headroom >= egress_budget
                and fs_quota_headroom >= fs_quota_budget
                and session_ttl > session_ttl_ceiling
            ):
                raise InputError(
                    f"{where} session_ttl_ceiling requires egress and fs budgets met with "
                    "session_ttl_ms above session_ttl_ceiling_ms"
                )
        entry: dict[str, Any] = {
            "sandbox_key": sandbox_key.strip(),
            "egress_budget_mebi": egress_budget,
            "egress_headroom_mebi": egress_headroom,
            "fs_quota_budget_mebi": fs_quota_budget,
            "fs_quota_headroom_mebi": fs_quota_headroom,
            "session_ttl_ceiling_ms": session_ttl_ceiling,
            "session_ttl_ms": session_ttl,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        sandboxes.append(entry)
    if passed_seen != sandboxes_passed:
        raise InputError(
            "blaxel portable summary sandboxes_passed must match passed sandbox rows"
        )
    expected_shortfall = sandbox_count - sandboxes_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "blaxel portable summary sandbox_shortfall_count must equal failed sandboxes"
        )
    should_fail = sandboxes_passed != sandbox_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "blaxel portable summary gate_verdict pass requires every sandbox within budgets"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("blaxel portable summary gate_verdict fail requires sandbox gaps")
    return {
        "run_id": run_id.strip(),
        "org_id": org_id.strip(),
        "sandbox_pool_id": sandbox_pool_id.strip(),
        "runtime_profile": runtime_profile.strip(),
        "region": region.strip(),
        "blaxel_schema": _BLAXEL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "sandbox_count": sandbox_count,
            "sandboxes_passed": sandboxes_passed,
            "sandbox_shortfall_count": shortfall_count,
        },
        "sandbox_results": sandboxes,
    }


def relai_audit_from_blaxel_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_blaxel_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["sandbox_results"]:
        if row["passed"]:
            continue
        key = row["sandbox_key"]
        findings.append({
            "id": f"blaxel_{key}"[:80],
            "kind": "risk",
            "pattern": f"blaxel:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable blaxel.sandbox_rollup/v1 from blaxel-ai Blaxel agent-sandbox "
                "distill; no live Blaxel traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "blaxel_sandbox_gap",
                "redacted_text": (
                    f"pool={validated['sandbox_pool_id'][:20]}; "
                    f"runtime={validated['runtime_profile'][:24]}; "
                    f"org={validated['org_id'][:16]}; "
                    f"egress_mebi={row['egress_headroom_mebi']}/"
                    f"{row['egress_budget_mebi']}; "
                    f"fs_mebi={row['fs_quota_headroom_mebi']}/"
                    f"{row['fs_quota_budget_mebi']}; "
                    f"ttl_ms={row['session_ttl_ms']}/{row['session_ttl_ceiling_ms']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.blaxel-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"blaxel portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.blaxel-discover-import",
        "benchmark_id": (
            f"blaxel:{validated['org_id']}:{validated['sandbox_pool_id']}:"
            f"{validated['runtime_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Blaxel per-sandbox network egress budget, filesystem quota headroom, "
            "and session TTL ceiling before ship — not e2b resource-kind rollups, Daytona "
            "workspace ports, or Northflank service health rollups."
        ),
        "findings": findings,
    }