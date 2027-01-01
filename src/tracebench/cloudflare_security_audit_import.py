"""Import Cloudflare security-audit ``findings.json`` into RELAI discover shape."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any

from .errors import InputError

_MAX_FINDINGS = 500
MAX_REPORT_BYTES = 8 * 1024 * 1024
_VERDICTS = frozenset({"confirmed", "needs_validation", "rejected"})
_FINGERPRINT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,255}$")
_SEVERITIES = frozenset({"informational", "low", "medium", "high", "critical"})
_CONFIDENCE = frozenset({"low", "medium", "high"})
_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}


def _text(row: dict[str, Any], key: str, where: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where} {key} must be a non-empty string")
    return value.strip()


def _locations(value: Any, where: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise InputError(f"{where} must be a non-empty array")
    if len(value) > 100:
        raise InputError(f"{where} must contain at most 100 locations")
    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for index, location in enumerate(value, start=1):
        item_where = f"{where} item {index}"
        if not isinstance(location, dict):
            raise InputError(f"{item_where} must be an object")
        file_name = _text(location, "file", item_where)
        path = PurePosixPath(file_name)
        if (
            len(file_name) > 512
            or "\\" in file_name
            or any(ord(char) < 32 or ord(char) == 127 for char in file_name)
            or path.is_absolute()
            or any(part in {"", ".", ".."} for part in file_name.split("/"))
        ):
            raise InputError(
                f"{item_where} file must be a safe repository-relative path"
            )
        line = location.get("line")
        if type(line) is not int or line < 1:
            raise InputError(f"{item_where} line must be a positive integer")
        pair = (file_name, line)
        if pair in seen:
            raise InputError(f"duplicate source location {file_name}:{line}")
        seen.add(pair)
        normalized.append({"file": file_name, "line": line})
    return normalized


def load_cloudflare_security_findings(value: Any) -> list[dict[str, Any]]:
    """Validate the fields used from Cloudflare's findings.json contract.

    The importer deliberately does not retain descriptive text, payloads, or source
    excerpts. It validates the verdict-specific shape used for classification and
    the evidence locations used for the local audit report.
    """
    if not isinstance(value, list):
        raise InputError("Cloudflare security findings must be a JSON array")
    if len(value) > _MAX_FINDINGS:
        raise InputError(
            f"Cloudflare security findings may contain at most {_MAX_FINDINGS} items"
        )

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(value, start=1):
        where = f"Cloudflare security finding {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        verdict = row.get("verdict")
        if not isinstance(verdict, str) or verdict not in _VERDICTS:
            raise InputError(f"{where} verdict must be one of {sorted(_VERDICTS)}")
        fingerprint = _text(row, "fingerprint", where)
        if not _FINGERPRINT.fullmatch(fingerprint):
            raise InputError(
                f"{where} fingerprint has unsupported characters or length"
            )
        if fingerprint in seen:
            raise InputError(f"duplicate finding fingerprint {fingerprint!r}")
        seen.add(fingerprint)
        _text(row, "title", where)
        _text(row, "description", where)
        if verdict == "confirmed":
            _text(row, "root_cause", where)
            _text(row, "intended_behavior", where)
            severity = row.get("severity")
            if not isinstance(severity, dict):
                raise InputError(f"{where} severity must be an object")
            overall_severity = severity.get("overall_severity")
            if (
                not isinstance(overall_severity, str)
                or overall_severity not in _SEVERITIES
            ):
                raise InputError(f"{where} severity.overall_severity is unsupported")
            confidence = row.get("confidence")
            if (
                not isinstance(confidence, dict)
                or not isinstance(confidence.get("score"), str)
                or confidence["score"] not in _CONFIDENCE
            ):
                raise InputError(f"{where} confidence.score is unsupported")
            normalized_confidence = confidence["score"]
        elif verdict == "needs_validation":
            _text(row, "claimed_root_cause", where)
            blockers = row.get("blockers")
            if (
                not isinstance(blockers, list)
                or not blockers
                or any(
                    not isinstance(blocker, str) or not blocker.strip()
                    for blocker in blockers
                )
            ):
                raise InputError(f"{where} blockers must be a non-empty string array")
            overall_severity = "unknown"
            normalized_confidence = "low"
        else:
            _text(row, "claimed_root_cause", where)
            _text(row, "reason", where)
            overall_severity = "informational"
            normalized_confidence = "high"

        trace = _locations(row.get("trace"), f"{where} trace")
        evidence = _locations(row.get("evidence"), f"{where} evidence")
        normalized.append(
            {
                "verdict": verdict,
                "fingerprint": fingerprint,
                "severity": overall_severity,
                "confidence": normalized_confidence,
                "trace": trace,
                "evidence": evidence,
            }
        )
    return normalized


def relai_audit_from_cloudflare_security_findings(value: Any) -> dict[str, Any]:
    findings = load_cloudflare_security_findings(value)
    confirmed = [row for row in findings if row["verdict"] == "confirmed"]
    candidates = [row for row in findings if row["verdict"] == "needs_validation"]
    rejected = [row for row in findings if row["verdict"] == "rejected"]

    ordered = sorted(
        findings,
        key=lambda row: (
            {"confirmed": 0, "needs_validation": 1, "rejected": 2}[row["verdict"]],
            _SEVERITY_ORDER.get(row["severity"], 99),
            row["fingerprint"],
        ),
    )
    output_findings = []
    for row in ordered:
        fingerprint_hash = hashlib.sha256(
            row["fingerprint"].encode("utf-8")
        ).hexdigest()
        trace_locations = sorted({(loc["file"], loc["line"]) for loc in row["trace"]})
        evidence_locations = sorted(
            {(loc["file"], loc["line"]) for loc in row["evidence"]}
        )
        is_rejected = row["verdict"] == "rejected"
        location_text = (
            "trace: "
            + "; ".join(f"{file_name}:{line}" for file_name, line in trace_locations)
            + " | evidence: "
            + "; ".join(f"{file_name}:{line}" for file_name, line in evidence_locations)
        )
        output_findings.append(
            {
                "id": f"cloudflare_{fingerprint_hash[:20]}",
                "kind": "contrast" if is_rejected else "risk",
                "pattern": f"cloudflare-security-audit:{row['verdict']}",
                "confidence": row["confidence"],
                "mechanism": (
                    "Imported from Cloudflare security-audit findings.json. TraceBench did not "
                    "run the audit or independently validate the vulnerability."
                ),
                "excerpts": [
                    {
                        "role": "source_locations",
                        "redacted_text": location_text,
                    }
                ],
                "source": "tracebench.cloudflare-security-audit-import",
                "severity": row["severity"],
            }
        )

    confirmed_count = len(confirmed)
    candidate_count = len(candidates)
    # The source audit stores coverage in a separate ledger. Findings alone cannot
    # establish that the target was fully reviewed, including when the array is empty.
    gate_status = "fail" if confirmed_count else "unknown"
    benchmark_signature = [
        {
            "confidence": row["confidence"],
            "evidence": sorted((loc["file"], loc["line"]) for loc in row["evidence"]),
            "fingerprint": row["fingerprint"],
            "severity": row["severity"],
            "trace": sorted((loc["file"], loc["line"]) for loc in row["trace"]),
            "verdict": row["verdict"],
        }
        for row in sorted(findings, key=lambda item: item["fingerprint"])
    ]
    return {
        "schema_version": 1,
        "producer": "tracebench.cloudflare-security-audit-import",
        "benchmark_id": "cloudflare-security-audit:"
        + hashlib.sha256(
            json.dumps(
                benchmark_signature, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()[:20],
        "gate_status": gate_status,
        "coverage_assessment": {
            "status": "not_assessed",
            "reason": "The findings import does not include or validate the audit coverage ledger.",
        },
        "summary": {
            "confirmed": confirmed_count,
            "needs_validation": candidate_count,
            "rejected": len(rejected),
        },
        "relai_discover_hint": (
            "This is a local import of an external audit report. Review source evidence and "
            "validation state before acting. The import does not certify a codebase as safe."
        ),
        "findings": output_findings,
        "priority_shortlist": [
            item["id"] for item in output_findings if item["kind"] == "risk"
        ][:12],
        "open_questions": [
            f"Validate finding {hashlib.sha256(row['fingerprint'].encode('utf-8')).hexdigest()[:20]}."
            for row in sorted(candidates, key=lambda item: item["fingerprint"])
        ],
    }
