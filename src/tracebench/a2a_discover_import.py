"""Import portable A2A exchange rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_A2A_SCHEMA = "a2a.exchange_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "delivery_shortfall",
    "payload_miss_spike",
    "session_ceiling",
    "inconclusive",
})


def load_a2a_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("a2a portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("a2a portable summary schema_version must be 1")
    report_schema = value.get("a2a_schema", _A2A_SCHEMA)
    if report_schema != _A2A_SCHEMA:
        raise InputError(f"a2a portable summary a2a_schema must be {_A2A_SCHEMA!r}")
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    transport_profile = value.get("transport_profile")
    auth_profile = value.get("auth_profile")
    for label, field in (
        ("run_id", run_id),
        ("session_id", session_id),
        ("transport_profile", transport_profile),
        ("auth_profile", auth_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"a2a portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("a2a portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("a2a portable summary summary.gate_verdict must be pass or fail")
    messages_delivered_ceiling = summary.get("messages_delivered_ceiling")
    if type(messages_delivered_ceiling) is not int or messages_delivered_ceiling < 1:
        raise InputError(
            "a2a portable summary summary.messages_delivered_ceiling must be a positive int"
        )
    for key in ("message_count", "messages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"a2a portable summary summary.{key} must be a non-negative int")
    message_count = summary["message_count"]
    messages_passed = summary["messages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("message_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("a2a portable summary message_results must be a non-empty array")
    if len(raw_rows) != message_count:
        raise InputError(
            "a2a portable summary message_results length must match summary.message_count"
        )
    messages: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"a2a portable summary message_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        message_kind = row.get("message_kind")
        messages_budget = row.get("messages_budget")
        messages_delivered = row.get("messages_delivered")
        payload_fields_budget = row.get("payload_fields_budget")
        payload_fields_validated = row.get("payload_fields_validated")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(message_kind, str) or not message_kind.strip():
            raise InputError(f"{where} message_kind must be a non-empty string")
        if message_kind in seen:
            raise InputError(f"duplicate message_kind {message_kind!r}")
        seen.add(message_kind)
        if type(messages_budget) is not int or messages_budget < 1:
            raise InputError(f"{where} messages_budget must be a positive int")
        if type(messages_delivered) is not int or messages_delivered < 0:
            raise InputError(f"{where} messages_delivered must be a non-negative int")
        if type(payload_fields_budget) is not int or payload_fields_budget < 1:
            raise InputError(f"{where} payload_fields_budget must be a positive int")
        if type(payload_fields_validated) is not int or payload_fields_validated < 0:
            raise InputError(f"{where} payload_fields_validated must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            messages_delivered >= messages_budget
            and payload_fields_validated >= payload_fields_budget
            and messages_delivered <= messages_delivered_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match A2A per-message-kind delivery contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed message kinds must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "delivery_shortfall" and messages_delivered >= messages_budget:
                raise InputError(
                    f"{where} delivery_shortfall requires messages_delivered below budget"
                )
            if gap_verdict == "payload_miss_spike" and not (
                messages_delivered >= messages_budget
                and payload_fields_validated < payload_fields_budget
            ):
                raise InputError(
                    f"{where} payload_miss_spike requires delivery budget met with "
                    "payload_fields_validated below budget"
                )
            if gap_verdict == "session_ceiling" and not (
                messages_delivered > messages_delivered_ceiling
                and payload_fields_validated >= payload_fields_budget
                and messages_delivered >= messages_budget
            ):
                raise InputError(
                    f"{where} session_ceiling requires messages above ceiling with "
                    "delivery and payload budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "message_kind": message_kind.strip(),
            "messages_budget": messages_budget,
            "messages_delivered": messages_delivered,
            "payload_fields_budget": payload_fields_budget,
            "payload_fields_validated": payload_fields_validated,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        messages.append(entry)
    if passed_seen != messages_passed:
        raise InputError("a2a portable summary messages_passed must match passed message rows")
    expected_shortfall = message_count - messages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "a2a portable summary coverage_shortfall_count must equal failed message kinds"
        )
    should_fail = messages_passed != message_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "a2a portable summary gate_verdict pass requires every message kind delivered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("a2a portable summary gate_verdict fail requires message delivery gaps")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "transport_profile": transport_profile.strip(),
        "auth_profile": auth_profile.strip(),
        "a2a_schema": _A2A_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "messages_delivered_ceiling": messages_delivered_ceiling,
            "message_count": message_count,
            "messages_passed": messages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "message_results": messages,
    }


def relai_audit_from_a2a_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_a2a_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["messages_delivered_ceiling"]
    for row in validated["message_results"]:
        if row["passed"]:
            continue
        key = row["message_kind"]
        findings.append({
            "id": f"a2a_msg_{key}"[:80],
            "kind": "risk",
            "pattern": f"a2a:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable a2a.exchange_rollup/v1 from a2aproject/A2A inter-agent messaging "
                "per-message-kind delivery coverage — not CAMEL society-role turns or "
                "FastMCP registered-tool invocations."
            ),
            "excerpts": [{
                "role": "a2a_message_kind_gap",
                "redacted_text": (
                    f"session={validated['session_id']}; "
                    f"transport={validated['transport_profile'][:16]}; "
                    f"auth={validated['auth_profile'][:16]}; "
                    f"kind={key}; "
                    f"msgs={row['messages_delivered']}/{row['messages_budget']}/{ceiling}; "
                    f"payload={row['payload_fields_validated']}/{row['payload_fields_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.a2a-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"a2a portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.a2a-discover-import",
        "benchmark_id": (
            f"a2a:{validated['session_id']}:{validated['transport_profile']}:"
            f"{validated['auth_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest A2A per-message-kind delivery and payload-field validation before ship; "
            "each message kind needs delivery budget, payload-field budget, and session "
            "ceiling — not CAMEL role turns or FastMCP tool invocations."
        ),
        "findings": findings,
    }