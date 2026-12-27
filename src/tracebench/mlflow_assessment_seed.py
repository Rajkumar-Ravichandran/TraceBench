"""Create review-only regression seeds from saved MLflow trace assessments."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .errors import InputError
from .mlflow_trace import _decode_document, _read, _trace


def _json_value(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_json_value(item) for item in value)
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _json_value(item) for key, item in value.items()
        )
    return False


def _provenance(assessment: dict[str, Any]) -> dict[str, Any]:
    """Keep MLflow fields that identify the assessment and its review history."""
    fields = (
        "assessment_id",
        "trace_id",
        "assessment_name",
        "name",
        "source",
        "run_id",
        "span_id",
        "valid",
        "overrides",
        "create_time",
        "last_update_time",
        "rationale",
        "metadata",
    )
    return {key: assessment[key] for key in fields if key in assessment}


def _assessment_row(
    trace_id: str,
    trace_index: int,
    index: int,
    assessment: Any,
    overridden_assessment_ids: set[str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if not isinstance(assessment, dict):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "reason": "assessment must be an object",
        }

    provenance = _provenance(assessment)
    name = assessment.get("assessment_name", assessment.get("name"))
    if not isinstance(name, str) or not name.strip():
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "assessment_name must be a non-empty string",
        }
    source = assessment.get("source")
    if (
        not isinstance(source, dict)
        or not isinstance(source.get("source_type"), str)
        or not source["source_type"].strip()
        or ("source_id" in source and not isinstance(source["source_id"], str))
    ):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "assessment source must have a non-empty source_type and optional string source_id",
        }
    identity = assessment.get("assessment_id")
    if identity is not None and (not isinstance(identity, str) or not identity.strip()):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "assessment_id must be a non-empty string when present",
        }
    if (
        "span_id" in assessment
        and assessment["span_id"] is not None
        and (
            not isinstance(assessment["span_id"], str)
            or not assessment["span_id"].strip()
        )
    ):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "span_id must be a non-empty string when present",
        }
    if (
        "overrides" in assessment
        and assessment["overrides"] is not None
        and (
            not isinstance(assessment["overrides"], str)
            or not assessment["overrides"].strip()
        )
    ):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "overrides must be a non-empty string when present",
        }
    metadata = assessment.get("metadata")
    if metadata is not None and (
        not isinstance(metadata, dict)
        or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in metadata.items()
        )
    ):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "metadata must be a string-to-string object when present",
        }
    if (
        "rationale" in assessment
        and assessment["rationale"] is not None
        and not isinstance(assessment["rationale"], str)
    ):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "rationale must be a string when present",
        }
    if "valid" in assessment and not isinstance(assessment["valid"], bool):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "valid must be a boolean when present",
        }
    assessment_trace_id = assessment.get("trace_id")
    if assessment_trace_id is not None and assessment_trace_id != trace_id:
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "assessment trace_id does not match its containing trace",
        }
    kind_fields = [
        key for key in ("expectation", "feedback", "issue") if key in assessment
    ]
    if len(kind_fields) != 1:
        return None, {
            "classification": "unsupported_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "assessment must contain exactly one of expectation, feedback, or issue",
        }

    kind = kind_fields[0]
    payload = assessment[kind]
    if kind == "expectation" and (
        assessment.get("valid") is False or identity in overridden_assessment_ids
    ):
        reason = (
            "MLflow marks this expectation invalid, so it was not used as a candidate"
            if assessment.get("valid") is False
            else "another assessment references this expectation in its overrides field"
        )
        return None, {
            "classification": "superseded_expectation",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": reason,
        }
    if not isinstance(payload, dict):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": f"{kind} must be an object",
        }

    if kind == "feedback":
        return None, {
            "classification": "feedback_only",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "feedback_value": payload.get("value"),
            "reason": "feedback is not an expected result and was not promoted to an oracle",
        }
    if kind == "issue":
        return None, {
            "classification": "unsupported_issue_reference",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "issue references do not define an expected result",
        }

    direct_value = "value" in payload
    serialized_value = payload.get("serialized_value")
    if direct_value and serialized_value is not None:
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "expectation must use value or serialized_value, not both",
        }
    if serialized_value is not None:
        if not isinstance(serialized_value, dict):
            return None, {
                "classification": "malformed_assessment",
                "trace_id": trace_id,
                "assessment_index": index,
                "provenance": provenance,
                "reason": "expectation serialized_value must be an object",
            }
        if serialized_value.get("serialization_format") != "JSON_FORMAT":
            return None, {
                "classification": "unsupported_assessment",
                "trace_id": trace_id,
                "assessment_index": index,
                "provenance": provenance,
                "reason": "expectation serialized_value format is not JSON_FORMAT",
            }
        encoded_value = serialized_value.get("value")
        if not isinstance(encoded_value, str):
            return None, {
                "classification": "malformed_assessment",
                "trace_id": trace_id,
                "assessment_index": index,
                "provenance": provenance,
                "reason": "expectation serialized_value.value must be a JSON string",
            }
        try:
            candidate_value = _decode_document(
                encoded_value, "expectation serialized_value"
            )
        except InputError as exc:
            return None, {
                "classification": "malformed_assessment",
                "trace_id": trace_id,
                "assessment_index": index,
                "provenance": provenance,
                "reason": str(exc),
            }
    elif direct_value:
        candidate_value = payload["value"]
    else:
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "expectation has no value field",
        }
    if not _json_value(candidate_value):
        return None, {
            "classification": "malformed_assessment",
            "trace_id": trace_id,
            "assessment_index": index,
            "provenance": provenance,
            "reason": "expectation value is not a finite JSON value",
        }
    stable_key = f"{identity or ''}\0trace:{trace_index}\0index:{index}"
    digest = hashlib.sha256(f"{trace_id}\0{stable_key}".encode()).hexdigest()[:16]
    return {
        "id": f"mlflow-{digest}",
        "source": {
            "format": "mlflow",
            "trace_id": trace_id,
            "trace_index": trace_index,
            "assessment_index": index,
            "assessment": provenance,
        },
        "candidate_expected_value": {
            "name": name,
            "value": candidate_value,
            "span_id": assessment.get("span_id"),
        },
        "review_status": "needs_human_review",
        "oracle_status": "not_approved",
    }, None


def mlflow_assessments_to_seed(
    path: str | Path, *, include_source_traces: bool = False
) -> dict[str, Any]:
    """Read MLflow JSON/JSONL and return a deterministic review artifact.

    Full span content is omitted unless ``include_source_traces`` is true.
    """
    source = Path(path)
    text = _read(source)
    try:
        raw = _decode_document(text, "trace file")
    except InputError:
        raw = []
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise
        for number, line in enumerate(lines, 1):
            try:
                raw.append(_decode_document(line, f"line {number}"))
            except InputError as exc:
                raise InputError(f"invalid MLflow JSONL line {number}: {exc}") from exc

    if isinstance(raw, dict):
        documents = [raw]
    elif isinstance(raw, list) and raw:
        documents = raw
    else:
        raise InputError(
            "MLflow trace export must be a trace object or non-empty array"
        )

    cases: list[dict[str, Any]] = []
    review_items: list[dict[str, Any]] = []
    source_traces: list[dict[str, Any]] = []
    trace_count = 0
    for trace_index, document in enumerate(documents):
        trace = _trace(document, trace_index)
        trace_count += 1
        info = document.get("info", {})
        trace_id = info.get("trace_id")
        if not isinstance(trace_id, str) or not trace_id.strip():
            trace_id = trace.trace_id
        assessments = info.get("assessments", [])
        if not isinstance(assessments, list):
            raise InputError(
                f"MLflow trace {trace_index}.info.assessments must be an array"
            )
        if assessments:
            source_reference: dict[str, Any] = {
                "trace_id": trace_id,
                "trace_index": trace_index,
                "trace_sha256": hashlib.sha256(
                    json.dumps(
                        document,
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                        allow_nan=False,
                    ).encode("utf-8")
                ).hexdigest(),
            }
            if include_source_traces:
                source_reference["trace"] = document
            source_traces.append(source_reference)
        overridden_assessment_ids = {
            assessment["overrides"]
            for assessment in assessments
            if isinstance(assessment, dict)
            and assessment.get("trace_id") in (None, trace_id)
            and isinstance(assessment.get("overrides"), str)
            and assessment["overrides"].strip()
        }
        for assessment_index, assessment in enumerate(assessments):
            case, review_item = _assessment_row(
                trace_id,
                trace_index,
                assessment_index,
                assessment,
                overridden_assessment_ids,
            )
            if case is not None:
                cases.append(case)
            if review_item is not None:
                review_item["trace_index"] = trace_index
                review_items.append(review_item)

    return {
        "schema": "tracebench.mlflow_assessment_seed",
        "schema_version": 1,
        "source_format": "mlflow_trace_export",
        "trace_count": trace_count,
        "source_trace_count": len(source_traces),
        "source_traces_included": include_source_traces,
        "case_count": len(cases),
        "review_item_count": len(review_items),
        "cases": cases,
        "review_items": review_items,
        "source_traces": source_traces,
        "review_notice": (
            "Candidate expectations are not approved test oracles. Human review is required."
        ),
    }
