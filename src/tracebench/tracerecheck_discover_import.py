"""Import portable TraceRecheck recheck verdicts into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_VERDICTS = frozenset({"match", "mismatch", "unknown"})


def load_tracerecheck_portable_recheck(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("tracerecheck portable recheck must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("tracerecheck portable recheck schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("tracerecheck portable recheck run_id must be a non-empty string")
    attempt_id = value.get("attempt_id")
    if not isinstance(attempt_id, str) or not attempt_id.strip():
        raise InputError("tracerecheck portable recheck attempt_id must be a non-empty string")
    claimed = value.get("claimed_version")
    if not isinstance(claimed, str) or not claimed.strip():
        raise InputError("tracerecheck portable recheck claimed_version must be a non-empty string")
    recheck = value.get("recheck")
    if not isinstance(recheck, dict):
        raise InputError("tracerecheck portable recheck recheck must be an object")
    verdict = recheck.get("verdict")
    if not isinstance(verdict, str) or verdict not in _VERDICTS:
        raise InputError(f"tracerecheck portable recheck verdict must be one of {sorted(_VERDICTS)}")
    reason = recheck.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise InputError("tracerecheck portable recheck reason must be a non-empty string")
    observed = recheck.get("observed")
    if observed is not None and (not isinstance(observed, str) or not observed.strip()):
        raise InputError("tracerecheck portable recheck observed must be a non-empty string when provided")
    digest = recheck.get("sha256")
    if not isinstance(digest, str) or len(digest) != 64:
        raise InputError("tracerecheck portable recheck sha256 must be a 64-character hex string")
    return {
        "run_id": run_id,
        "attempt_id": attempt_id,
        "claimed_version": claimed,
        "recheck": {
            "verdict": verdict,
            "reason": reason.strip(),
            "observed": observed,
            "sha256": digest,
        },
    }


def relai_audit_from_tracerecheck_recheck(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_tracerecheck_portable_recheck(report)
    recheck = validated["recheck"]
    verdict = recheck["verdict"]
    attempt = validated["attempt_id"]
    claimed = validated["claimed_version"]
    findings: list[dict[str, Any]] = []
    if verdict == "mismatch":
        observed = recheck.get("observed") or "?"
        findings.append({
            "id": f"tracerecheck_mismatch_{attempt}"[:80],
            "kind": "risk",
            "pattern": f"tracerecheck:release-claim:{attempt}",
            "confidence": "high",
            "mechanism": (
                "Portable TraceRecheck recheck import; agent claimed version does not match build manifest."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"attempt={attempt}; claimed={claimed}; observed={observed}; "
                    f"{recheck['reason'][:96]}"
                ),
            }],
            "source": "tracebench.tracerecheck-discover-import",
        })
    elif verdict == "unknown":
        findings.append({
            "id": f"tracerecheck_unknown_{attempt}"[:80],
            "kind": "risk",
            "pattern": f"tracerecheck:release-claim:{attempt}",
            "confidence": "medium",
            "mechanism": (
                "TraceRecheck could not corroborate the release claim from manifest evidence."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"attempt={attempt}; claimed={claimed}; {recheck['reason'][:120]}",
            }],
            "source": "tracebench.tracerecheck-discover-import",
        })
    gate_status = "pass" if verdict == "match" else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.tracerecheck-discover-import",
        "benchmark_id": f"tracerecheck:{attempt}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Map TraceRecheck release-manifest recheck JSON to discover; kernel record path stays outside CI."
        ),
        "findings": findings,
    }