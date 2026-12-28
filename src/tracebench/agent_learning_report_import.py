"""Audit native Agent Learning Kit simulation-report artifacts without exposing content."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections import Counter
from datetime import datetime
from typing import Any

from .errors import InputError

_REPORT_SCHEMA = "futureagi.simulation-report.v1"
_MANIFEST_SCHEMA = "futureagi.artifact-manifest.v1"
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
_RUN_STATUSES = frozenset(
    {
        "created",
        "planning",
        "preparing",
        "ready",
        "running",
        "finalizing",
        "submitting",
        "completed",
        "failed",
        "canceled",
        "timed_out",
    }
)
_CASE_STATUSES = frozenset(
    {
        "created",
        "preparing",
        "ready",
        "running",
        "completed",
        "failed",
        "canceled",
        "timed_out",
        "agent_unavailable",
        "unsupported",
        "inconclusive",
    }
)
_CLEANUP_STATUSES = frozenset({"pending", "running", "completed", "failed"})
_FAILURE_CASE_STATUSES = frozenset({"failed", "timed_out", "agent_unavailable"})
_ARTIFACT_TYPES = frozenset(
    {"text", "image", "audio", "video", "screenshot", "browser_dom", "file", "json", "trace"}
)
_EVIDENCE_CLASSES = frozenset(
    {"caller_observed", "provider_reported", "agent_instrumented", "platform_verified"}
)
_MAX_CASES = 10_000


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"Agent Learning report {field} must be a non-empty string")
    return value.strip()


def _omit_none_fields(value: dict[str, Any], fields: frozenset[str]) -> dict[str, Any]:
    """Omit null Pydantic model fields while preserving nulls inside JSON data."""
    return {key: item for key, item in value.items() if not (key in fields and item is None)}


def _failure_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return _omit_none_fields(value, frozenset({"provider", "external_ref"}))


def _manifest_entry_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return _omit_none_fields(
        value,
        frozenset(
            {
                "test_case_id",
                "path",
                "uri",
                "mime_type",
                "codec",
                "sample_rate",
                "channels",
                "participant_id",
                "track_id",
                "leg_id",
                "start_time_ns",
                "end_time_ns",
            }
        ),
    )


def _manifest_payload(value: Any, *, omit_hash: bool = False) -> Any:
    if not isinstance(value, dict):
        return value
    payload = {
        key: item
        for key, item in value.items()
        if not (omit_hash and key == "manifest_hash")
    }
    entries = payload.get("entries")
    if isinstance(entries, list):
        payload["entries"] = [_manifest_entry_payload(entry) for entry in entries]
    return payload


def _persona_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    payload = _omit_none_fields(
        value,
        frozenset({"identity", "temperament", "behavior_policy", "attack", "provenance", "version"}),
    )
    if "identity" in payload and isinstance(payload["identity"], dict):
        payload["identity"] = _omit_none_fields(
            payload["identity"], frozenset({"name", "role", "summary", "language"})
        )
    if "provenance" in payload and isinstance(payload["provenance"], dict):
        payload["provenance"] = _omit_none_fields(
            payload["provenance"], frozenset({"calibration_ref", "source_format", "raw"})
        )
    return payload


def _artifact_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return _omit_none_fields(value, frozenset({"uri", "path", "data", "mime_type", "role"}))


def _event_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return _omit_none_fields(value, frozenset({"name", "timestamp_ms"}))


def _result_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    payload = _omit_none_fields(
        value,
        frozenset(
            {
                "evaluation",
                "audio_input_path",
                "audio_output_path",
                "audio_combined_path",
                "audio_stereo_path",
            }
        ),
    )
    if "persona" in payload:
        payload["persona"] = _persona_payload(payload["persona"])
    if isinstance(payload.get("artifacts"), list):
        payload["artifacts"] = [_artifact_payload(item) for item in payload["artifacts"]]
    if isinstance(payload.get("events"), list):
        payload["events"] = [_event_payload(item) for item in payload["events"]]
    return payload


def _case_payload(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    payload = _omit_none_fields(value, frozenset({"result", "failure", "started_at", "ended_at"}))
    if "persona" in payload:
        payload["persona"] = _persona_payload(payload["persona"])
    if "result" in payload:
        payload["result"] = _result_payload(payload["result"])
    if "failure" in payload:
        payload["failure"] = _failure_payload(payload["failure"])
    return payload


def _report_payload(value: dict[str, Any]) -> dict[str, Any]:
    payload = _omit_none_fields(
        {key: item for key, item in value.items() if key != "report_hash"},
        frozenset({"plan_id", "ended_at", "failure", "cleanup_failure"}),
    )
    if "failure" in payload:
        payload["failure"] = _failure_payload(payload["failure"])
    if "cleanup_failure" in payload:
        payload["cleanup_failure"] = _failure_payload(payload["cleanup_failure"])
    if "artifacts" in payload:
        payload["artifacts"] = _manifest_payload(payload["artifacts"])
    if isinstance(payload.get("test_cases"), list):
        payload["test_cases"] = [_case_payload(case) for case in payload["test_cases"]]
    return payload


def _content_hash(
    value: dict[str, Any],
    *,
    model: str,
) -> str:
    if model == "report":
        payload = _report_payload(value)
        cases = payload.get("test_cases")
        if not isinstance(cases, list):
            raise InputError("Agent Learning report test_cases must be an array")
        payload["test_cases"] = sorted(cases, key=lambda item: item["test_case_id"])
    elif model == "manifest":
        payload = _manifest_payload(value, omit_hash=True)
        entries = payload.get("entries")
        if not isinstance(entries, list):
            raise InputError("Agent Learning artifact manifest entries must be an array")
        payload["entries"] = sorted(entries, key=lambda item: item["artifact_id"])
    else:
        raise ValueError(f"unsupported Agent Learning hash model: {model}")
    try:
        encoded = json.dumps(
            payload,
            separators=(",", ":"),
            sort_keys=True,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise InputError("Agent Learning report must contain finite JSON values") from exc
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def audit_agent_learning_report(value: Any) -> dict[str, Any]:
    """Validate the native report hash and return status-only execution evidence.

    The input follows Agent Learning Kit's ``futureagi.simulation-report.v1``
    model. The output omits personas, prompts, transcripts, tool data, failure
    messages, and source IDs. It reports execution state only. It does not score
    agent quality or produce a release decision.
    """
    if not isinstance(value, dict):
        raise InputError("Agent Learning report must be a JSON object")
    if value.get("schema_version") != _REPORT_SCHEMA:
        raise InputError(f"Agent Learning report schema_version must be {_REPORT_SCHEMA!r}")

    run_id = _required_text(value.get("run_id"), "run_id")
    _required_text(value.get("spec_hash"), "spec_hash")
    status = value.get("status")
    if not isinstance(status, str) or status not in _RUN_STATUSES:
        raise InputError("Agent Learning report status is not supported")
    cleanup_status = value.get("cleanup_status")
    if not isinstance(cleanup_status, str) or cleanup_status not in _CLEANUP_STATUSES:
        raise InputError("Agent Learning report cleanup_status is not supported")
    started_at = value.get("started_at")
    if not isinstance(started_at, str) or not _valid_datetime(started_at):
        raise InputError("Agent Learning report started_at must be an ISO datetime")
    ended_at = value.get("ended_at")
    if ended_at is not None and (not isinstance(ended_at, str) or not _valid_datetime(ended_at)):
        raise InputError("Agent Learning report ended_at must be null or an ISO datetime")
    if status == "failed" and not isinstance(value.get("failure"), dict):
        raise InputError("failed Agent Learning report must include failure evidence")
    if value.get("failure") is not None:
        _validate_failure(value["failure"], "report failure")
    if value.get("cleanup_failure") is not None:
        _validate_failure(value["cleanup_failure"], "report cleanup_failure")
    if not isinstance(value.get("metadata"), dict):
        raise InputError("Agent Learning report metadata must be an object")

    manifest = value.get("artifacts")
    if not isinstance(manifest, dict):
        raise InputError("Agent Learning report artifacts must be an object")
    if manifest.get("schema_version") != _MANIFEST_SCHEMA:
        raise InputError("Agent Learning report artifact manifest schema is not supported")
    if manifest.get("run_id") != run_id:
        raise InputError("Agent Learning report and artifact manifest run_id values must match")
    entries = manifest.get("entries")
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise InputError("Agent Learning report artifact manifest entries must be objects")
    for index, entry in enumerate(entries, start=1):
        _validate_manifest_entry(entry, index)
    manifest_hash = manifest.get("manifest_hash")
    if not isinstance(manifest_hash, str) or _DIGEST.fullmatch(manifest_hash) is None:
        raise InputError("Agent Learning artifact manifest must include a sha256 manifest_hash")
    try:
        expected_manifest_hash = _content_hash(
            manifest, model="manifest"
        )
    except (KeyError, TypeError) as exc:
        raise InputError("Agent Learning artifact manifest entries are invalid") from exc
    if not hmac.compare_digest(manifest_hash, expected_manifest_hash):
        raise InputError("Agent Learning artifact manifest hash does not match its content")

    cases = value.get("test_cases")
    if not isinstance(cases, list) or len(cases) > _MAX_CASES:
        raise InputError(f"Agent Learning report test_cases must be an array of at most {_MAX_CASES} items")
    seen: set[str] = set()
    safe_cases: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        where = f"Agent Learning report test_cases[{index}]"
        if not isinstance(case, dict):
            raise InputError(f"{where} must be an object")
        case_id = _required_text(case.get("test_case_id"), f"test_cases[{index}].test_case_id")
        if case_id in seen:
            raise InputError("Agent Learning report test_case_id values must be unique")
        seen.add(case_id)
        case_status = case.get("status")
        if not isinstance(case_status, str) or case_status not in _CASE_STATUSES:
            raise InputError(f"{where} status is not supported")
        _validate_persona(case.get("persona"), f"{where} persona")
        if not isinstance(case.get("evidence"), list):
            raise InputError(f"{where} evidence must be an array")
        if not isinstance(case.get("artifact_ids"), list):
            raise InputError(f"{where} artifact_ids must be an array")
        if not isinstance(case.get("metadata"), dict):
            raise InputError(f"{where} metadata must be an object")
        if case_status == "completed" and not isinstance(case.get("result"), dict):
            raise InputError(f"{where} completed case must include a result object")
        if case_status in _FAILURE_CASE_STATUSES and not isinstance(case.get("failure"), dict):
            raise InputError(f"{where} failed case must include failure evidence")
        if case.get("failure") is not None:
            _validate_failure(case["failure"], f"{where} failure")
        if case.get("result") is not None:
            _validate_case_result(case["result"], f"{where} result")
        for datetime_field in ("started_at", "ended_at"):
            timestamp = case.get(datetime_field)
            if timestamp is not None and (
                not isinstance(timestamp, str) or not _valid_datetime(timestamp)
            ):
                raise InputError(f"{where} {datetime_field} must be null or an ISO datetime")
        safe_cases.append({"case_index": index, "status": case_status})

    report_hash = value.get("report_hash")
    if not isinstance(report_hash, str) or _DIGEST.fullmatch(report_hash) is None:
        raise InputError("Agent Learning report must include a sha256 report_hash")
    try:
        expected_report_hash = _content_hash(value, model="report")
    except (KeyError, TypeError) as exc:
        raise InputError("Agent Learning report test_cases are invalid") from exc
    if not hmac.compare_digest(report_hash, expected_report_hash):
        raise InputError("Agent Learning report hash does not match its content")

    status_counts = Counter(case["status"] for case in safe_cases)
    incomplete_cases = [case for case in safe_cases if case["status"] != "completed"]
    return {
        "schema_version": 1,
        "report_type": "tracebench.agent_learning_simulation_audit.v1",
        "producer": "tracebench.agent-learning-report-import",
        "source_schema": _REPORT_SCHEMA,
        "source_report_hash": report_hash,
        "integrity_verified": True,
        "run_status": status,
        "cleanup_status": cleanup_status,
        "case_count": len(safe_cases),
        "case_status_counts": dict(sorted(status_counts.items())),
        "case_results": safe_cases,
        "incomplete_case_count": len(incomplete_cases),
        "execution_complete": bool(safe_cases) and status == "completed" and not incomplete_cases,
        "quality_assessment": "not_evaluated_by_tracebench",
        "release_decision": "not_produced",
        "privacy": {
            "persona_content_included": False,
            "transcript_content_included": False,
            "failure_messages_included": False,
            "case_ids_included": False,
        },
    }


def _valid_datetime(value: str) -> bool:
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _validate_persona(value: Any, label: str) -> None:
    if not isinstance(value, dict) or not isinstance(value.get("persona"), dict):
        raise InputError(f"{label} must include a persona object")
    for field in ("situation", "outcome"):
        if not isinstance(value.get(field), str):
            raise InputError(f"{label} {field} must be a string")
    if not isinstance(value.get("knowledge"), list):
        raise InputError(f"{label} knowledge must be an array")


def _validate_failure(value: Any, label: str) -> None:
    if not isinstance(value, dict):
        raise InputError(f"Agent Learning {label} must be an object")
    if not isinstance(value.get("stage"), str) or value["stage"] not in {
        "planning",
        "preparing",
        "readiness",
        "running",
        "finalizing",
        "submitting",
        "cleanup",
    }:
        raise InputError(f"Agent Learning {label} stage is not supported")
    _required_text(value.get("code"), f"{label}.code")
    _required_text(value.get("message"), f"{label}.message")
    if not isinstance(value.get("retryable"), bool):
        raise InputError(f"Agent Learning {label}.retryable must be a boolean")
    if not isinstance(value.get("details"), dict):
        raise InputError(f"Agent Learning {label}.details must be an object")


def _validate_case_result(value: Any, label: str) -> None:
    if not isinstance(value, dict):
        raise InputError(f"Agent Learning {label} must be an object")
    _validate_persona(value.get("persona"), f"{label} persona")
    if not isinstance(value.get("transcript"), str):
        raise InputError(f"Agent Learning {label} transcript must be a string")
    for key in ("messages", "tool_calls", "artifacts", "events"):
        if not isinstance(value.get(key), list):
            raise InputError(f"Agent Learning {label} {key} must be an array")
    if not isinstance(value.get("metadata"), dict):
        raise InputError(f"Agent Learning {label} metadata must be an object")
    for key in ("evaluation",):
        if value.get(key) is not None and not isinstance(value[key], dict):
            raise InputError(f"Agent Learning {label} {key} must be an object")


def _validate_manifest_entry(value: dict[str, Any], index: int) -> None:
    label = f"Agent Learning artifact manifest entries[{index}]"
    _required_text(value.get("artifact_id"), f"{label}.artifact_id")
    artifact_type = _required_text(value.get("type"), f"{label}.type")
    if artifact_type not in _ARTIFACT_TYPES:
        raise InputError(f"{label}.type is not supported")
    evidence_class = _required_text(value.get("evidence_class"), f"{label}.evidence_class")
    if evidence_class not in _EVIDENCE_CLASSES:
        raise InputError(f"{label}.evidence_class is not supported")
    _required_text(value.get("evidence_source_id"), f"{label}.evidence_source_id")
    path, uri = value.get("path"), value.get("uri")
    if (path is not None and not isinstance(path, str)) or (uri is not None and not isinstance(uri, str)):
        raise InputError(f"{label} path and uri values must be strings")
    if bool(path) == bool(uri):
        raise InputError(f"{label} must include exactly one path or uri")
    checksum = _required_text(value.get("checksum"), f"{label}.checksum")
    if not checksum.startswith("sha256:"):
        raise InputError(f"{label}.checksum must use sha256:<digest>")
    size_bytes = value.get("size_bytes")
    if type(size_bytes) is not int or size_bytes < 0:
        raise InputError(f"{label}.size_bytes must be a non-negative integer")
    if not isinstance(value.get("redacted"), bool):
        raise InputError(f"{label}.redacted must be a boolean")
    if not isinstance(value.get("metadata"), dict):
        raise InputError(f"{label}.metadata must be an object")
