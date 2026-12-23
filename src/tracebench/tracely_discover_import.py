"""Import portable Tracely CI regression gate manifests into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_STATUSES = frozenset({"PASS", "FAIL", "ERROR", "NO_COVERAGE", "INCOMPLETE"})
_BLOCKING_VERDICTS = frozenset({"FAIL", "ERROR", "UNGRADED"})
_HIGH_CONFIDENCE_VERDICTS = frozenset({"FAIL"})


def _case_reason(detail: dict[str, Any]) -> str:
    if not detail:
        return ""
    bits: list[str] = []
    reason = detail.get("reason")
    if isinstance(reason, str) and reason.strip():
        bits.append(reason.strip())
    for check in detail.get("checks") or []:
        if not isinstance(check, dict):
            continue
        name = check.get("name")
        status = check.get("status")
        if not isinstance(name, str) or not isinstance(status, str):
            continue
        if status == "FAIL":
            extra = ""
            q = check.get("quality_reason")
            if isinstance(q, str) and q.strip():
                extra = f": {q.strip()}"
            bits.append(f"check {name} failed{extra}")
    return "; ".join(bits)


def load_tracely_portable_gate(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("tracely portable gate must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("tracely portable gate schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("tracely portable gate run_id must be a non-empty string")
    sdk = value.get("tracely_sdk_version")
    if not isinstance(sdk, str) or not sdk.strip():
        raise InputError("tracely portable gate tracely_sdk_version must be a non-empty string")
    agent = value.get("agent")
    if not isinstance(agent, str) or not agent.strip():
        raise InputError("tracely portable gate agent must be a non-empty string")
    env = value.get("env", "ci")
    if not isinstance(env, str) or not env.strip():
        raise InputError("tracely portable gate env must be a non-empty string when provided")
    status = value.get("status")
    if not isinstance(status, str) or status not in _STATUSES:
        raise InputError(f"tracely portable gate status must be one of {sorted(_STATUSES)}")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("tracely portable gate summary must be an object")
    for key in ("passed", "failed", "skipped"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"tracely portable gate summary.{key} must be a non-negative int")
    total = summary.get("total")
    if total is not None:
        if type(total) is not int or total < 0:
            raise InputError("tracely portable gate summary.total must be non-negative when provided")
    cases = value.get("cases")
    if not isinstance(cases, list):
        raise InputError("tracely portable gate cases must be an array")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(cases, start=1):
        where = f"tracely portable gate case {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        case_id = row.get("case_id")
        title = row.get("title")
        verdict = row.get("verdict")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{where} case_id must be a non-empty string")
        if case_id in seen:
            raise InputError(f"duplicate case_id {case_id!r}")
        seen.add(case_id)
        if not isinstance(title, str) or not title.strip():
            raise InputError(f"{where} title must be a non-empty string")
        if not isinstance(verdict, str) or not verdict.strip():
            raise InputError(f"{where} verdict must be a non-empty string")
        detail = row.get("detail")
        if detail is not None and not isinstance(detail, dict):
            raise InputError(f"{where} detail must be an object when provided")
        normalized.append({
            "case_id": case_id,
            "title": title,
            "verdict": verdict.upper(),
            "detail": detail or {},
        })
    warnings = value.get("warnings")
    if warnings is not None:
        if not isinstance(warnings, list) or not all(isinstance(w, str) for w in warnings):
            raise InputError("tracely portable gate warnings must be an array of strings when provided")
    return {
        "run_id": run_id,
        "tracely_sdk_version": sdk,
        "agent": agent,
        "env": env,
        "status": status,
        "summary": summary,
        "cases": normalized,
        "warnings": warnings or [],
    }


def relai_audit_from_tracely_gate(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_tracely_portable_gate(report)
    findings: list[dict[str, Any]] = []
    if validated["status"] in ("NO_COVERAGE", "INCOMPLETE"):
        findings.append({
            "id": f"gate_status_{validated['status'].lower()}",
            "kind": "risk",
            "pattern": f"tracely:{validated['tracely_sdk_version']}:gate:{validated['status']}",
            "confidence": "high",
            "mechanism": (
                "Portable Tracely regression gate manifest (offline); "
                "run-level blocking status without live /api/gate."
            ),
            "excerpts": [{
                "role": "gate_status",
                "redacted_text": (
                    f"status={validated['status']}; agent={validated['agent']}; "
                    f"env={validated['env']}; run={validated['run_id']}"
                ),
            }],
            "source": "tracebench.tracely-discover-import",
        })
    for row in validated["cases"]:
        verdict = row["verdict"]
        if verdict not in _BLOCKING_VERDICTS:
            continue
        detail = row["detail"]
        reason = _case_reason(detail) or f"verdict={verdict}"
        promoted = detail.get("promoted_regression") is True
        findings.append({
            "id": row["case_id"].replace("/", "_")[:80],
            "kind": "risk",
            "pattern": (
                f"tracely:{validated['tracely_sdk_version']}:case:{verdict}"
                + (":promoted_regression" if promoted else "")
            ),
            "confidence": "high" if verdict in _HIGH_CONFIDENCE_VERDICTS and promoted else "medium",
            "mechanism": (
                "Portable Tracely promoted-case gate row; "
                "pairs harness-eval / verdict discover gates on CI regressions."
            ),
            "excerpts": [{
                "role": "case_verdict",
                "redacted_text": (
                    f"case={row['case_id']}; title={row['title'][:64]}; "
                    f"agent={validated['agent']}; {reason[:96]}"
                ),
            }],
            "source": "tracebench.tracely-discover-import",
        })
        if len(findings) >= _MAX_FINDINGS:
            break
    gate_status = "pass" if validated["status"] == "PASS" else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.tracely-discover-import",
        "benchmark_id": f"tracely:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Save the Tracely /api/gate JSON (or CLI JSON) after replay+gate; "
            "full trace replay stays on Tracely CI, not in TraceBench."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }