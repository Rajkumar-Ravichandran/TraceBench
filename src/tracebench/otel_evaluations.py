"""Read standardized GenAI evaluation results from an OTLP JSON log export."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES, _attributes, _required_id, _timestamp

EVENT_NAME = "gen_ai.evaluation.result"


def _read(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        if source.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(f"log file exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = source.read_text(encoding="utf-8")
        check_json_nesting(text)
        data = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(
                InputError(f"invalid JSON numeric constant: {value}")
            ),
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"log file contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"log file contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid UTF-8 JSON log file: {source}") from exc
    if not isinstance(data, dict):
        raise InputError("OTLP export root must be an object")
    return data


def summarize_evaluation_events(path: str | Path) -> dict[str, Any]:
    """Summarize matching log events without exposing arbitrary event attributes."""
    raw = _read(path)
    resources = raw.get("resourceLogs")
    if not isinstance(resources, list):
        raise InputError("OTLP export must contain resourceLogs array")

    events: list[dict[str, Any]] = []
    for resource_block in resources:
        if not isinstance(resource_block, dict):
            raise InputError("each resourceLogs entry must be an object")
        scopes = resource_block.get("scopeLogs")
        if not isinstance(scopes, list):
            raise InputError("each resourceLogs entry must contain scopeLogs array")
        for scope in scopes:
            if not isinstance(scope, dict) or not isinstance(scope.get("logRecords"), list):
                raise InputError("each scopeLogs entry must contain logRecords array")
            for record in scope["logRecords"]:
                if not isinstance(record, dict):
                    raise InputError("each logRecord must be an object")
                name = record.get("eventName")
                if name != EVENT_NAME:
                    continue
                attributes = _attributes(record.get("attributes", []))
                metric = attributes.get("gen_ai.evaluation.name")
                if not isinstance(metric, str) or not metric.strip():
                    raise InputError("evaluation result must have a non-empty gen_ai.evaluation.name")
                score = attributes.get("gen_ai.evaluation.score.value")
                if score is not None and (
                    isinstance(score, bool) or not isinstance(score, (int, float))
                    or not math.isfinite(score)
                ):
                    raise InputError("gen_ai.evaluation.score.value must be a finite number")
                label = attributes.get("gen_ai.evaluation.score.label")
                if label is not None and not isinstance(label, str):
                    raise InputError("gen_ai.evaluation.score.label must be a string")
                response_id = attributes.get("gen_ai.response.id")
                if response_id is not None and (
                    not isinstance(response_id, str) or not response_id.strip()
                ):
                    raise InputError("gen_ai.response.id must be a non-empty string")
                trace_id = record.get("traceId")
                span_id = record.get("spanId")
                if trace_id not in (None, ""):
                    trace_id = _required_id(trace_id, "traceId", 32)
                else:
                    trace_id = None
                if span_id not in (None, ""):
                    span_id = _required_id(span_id, "spanId", 16)
                else:
                    span_id = None
                timestamp = record.get("timeUnixNano")
                events.append({
                    "evaluation_name": metric.strip(),
                    "score": score,
                    "label": label,
                    "trace_id": trace_id,
                    "span_id": span_id,
                    "response_id": response_id,
                    "time_unix_nano": _timestamp(timestamp, "timeUnixNano") if timestamp not in (None, "") else None,
                })

    grouped: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        grouped.setdefault(event["evaluation_name"], []).append(event)
    metrics = []
    for name, rows in sorted(grouped.items()):
        scores = [row["score"] for row in rows if row["score"] is not None]
        labels = Counter(row["label"] for row in rows if row["label"] is not None)
        metrics.append({
            "name": name,
            "event_count": len(rows),
            "numeric_score_count": len(scores),
            "mean_score": sum(scores) / len(scores) if scores else None,
            "min_score": min(scores) if scores else None,
            "max_score": max(scores) if scores else None,
            "label_counts": dict(sorted(labels.items())),
        })
    return {
        "format": "otlp-genai-evaluation-events",
        "event_name": EVENT_NAME,
        "event_semconv_status": "development",
        "event_count": len(events),
        "metrics": metrics,
        "events": events,
        "limits": [
            "Summarizes recorded events only; it does not run or judge an agent.",
            "Does not infer evaluation cases, runs, or comparisons.",
            "Does not include event bodies or arbitrary attributes.",
        ],
    }
