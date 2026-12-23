"""Import portable agent-strace session review rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AS_SCHEMA = "agentstrace.session_review_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_DIMENSIONS = frozenset({"rationale", "scope", "validation", "stewardship", "evidence"})
_STATUSES = frozenset({"present", "partial", "missing", "inconclusive"})
_CONFIDENCE = frozenset({"low", "medium", "high"})


def load_agentstrace_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agentstrace portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agentstrace portable summary schema_version must be 1")
    report_schema = value.get("as_schema", _AS_SCHEMA)
    if report_schema != _AS_SCHEMA:
        raise InputError(f"agentstrace portable summary as_schema must be {_AS_SCHEMA!r}")
    review_id = value.get("review_id")
    linked_branch = value.get("linked_branch")
    if not isinstance(review_id, str) or not review_id.strip():
        raise InputError("agentstrace portable summary review_id must be a non-empty string")
    if not isinstance(linked_branch, str) or not linked_branch.strip():
        raise InputError("agentstrace portable summary linked_branch must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agentstrace portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agentstrace portable summary summary.gate_verdict must be pass or fail")
    if type(summary.get("dimension_fail_count")) is not int or summary["dimension_fail_count"] < 0:
        raise InputError("agentstrace portable summary summary.dimension_fail_count must be a non-negative int")
    dim_fail_count = summary["dimension_fail_count"]
    raw_dims = value.get("dimensions")
    if not isinstance(raw_dims, list) or not raw_dims:
        raise InputError("agentstrace portable summary dimensions must be a non-empty array")
    dimensions: list[dict[str, Any]] = []
    seen: set[str] = set()
    fail_seen = 0
    for index, row in enumerate(raw_dims, start=1):
        where = f"agentstrace portable summary dimensions[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        name = row.get("name")
        status = row.get("status")
        confidence = row.get("confidence")
        fails_gate = row.get("fails_gate")
        failure_summary = row.get("failure_summary")
        if name not in _DIMENSIONS:
            raise InputError(f"{where} name must be one of {sorted(_DIMENSIONS)!r}")
        if name in seen:
            raise InputError(f"duplicate dimension name {name!r}")
        seen.add(name)
        if status not in _STATUSES:
            raise InputError(f"{where} status must be a review status")
        if confidence not in _CONFIDENCE:
            raise InputError(f"{where} confidence must be low, medium, or high")
        if type(fails_gate) is not bool:
            raise InputError(f"{where} fails_gate must be a boolean")
        entry: dict[str, Any] = {
            "name": name,
            "status": status,
            "confidence": confidence,
            "fails_gate": fails_gate,
        }
        if fails_gate:
            fail_seen += 1
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when fails_gate is true")
            entry["failure_summary"] = failure_summary.strip()
        elif failure_summary is not None:
            raise InputError(f"{where} failure_summary must be omitted when fails_gate is false")
        dimensions.append(entry)
    if fail_seen != dim_fail_count:
        raise InputError("agentstrace portable summary dimension_fail_count must match fails_gate rows")
    if gate_verdict == "pass" and (dim_fail_count > 0 or fail_seen > 0):
        raise InputError("agentstrace portable summary gate_verdict pass requires no failing dimensions")
    if gate_verdict == "fail" and dim_fail_count == 0 and fail_seen == 0:
        raise InputError("agentstrace portable summary gate_verdict fail requires dimension failures")
    return {
        "review_id": review_id.strip(),
        "linked_branch": linked_branch.strip(),
        "as_schema": _AS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "dimension_fail_count": dim_fail_count,
        },
        "dimensions": dimensions,
    }


def relai_audit_from_agentstrace_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agentstrace_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["dimensions"]:
        if not row["fails_gate"]:
            continue
        gap = f"{row['status']}_{row['name']}"
        findings.append({
            "id": f"as_{row['name']}_{row['status']}"[:80],
            "kind": "risk",
            "pattern": f"agentstrace:{row['name']}:{row['status']}",
            "confidence": row["confidence"],
            "mechanism": (
                "Portable agentstrace.session_review_rollup/v1 from agent-strace review distill; "
                "no agent-strace CLI or session files executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"branch={validated['linked_branch']}; {row['name']}/{row['status']}/"
                    f"{row['confidence']}: {row['failure_summary'][:120]}"
                )[:200],
            }],
            "source": "tracebench.agentstrace-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and summary["dimension_fail_count"] == 0 and not findings
    return {
        "schema_version": 1,
        "producer": "tracebench.agentstrace-discover-import",
        "benchmark_id": f"agentstrace:{validated['linked_branch']}:{validated['review_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest agent-strace PR session review before merge; pair with TraceBench "
            "context-pr-evidence for compression retention gates."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }