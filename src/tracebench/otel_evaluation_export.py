"""Export a TraceBench score report as OTLP GenAI evaluation log events."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import InputError
from .evaluate import ASSERTION_CAPABILITIES
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES, _required_id

_STATUS_VALUES = {"pass", "fail", "not_evaluable"}


def _read_score_report(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        if source.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(f"score report exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = source.read_text(encoding="utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except DuplicateJSONKeyError as exc:
        raise InputError(f"score report contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"score report contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"cannot read TraceBench score report: {source}") from exc
    if not isinstance(value, dict):
        raise InputError("TraceBench score report must be a JSON object")
    return value


def score_report_to_otlp_logs(report: Any) -> dict[str, Any]:
    """Convert trace-level assertion results to privacy-minimized OTLP log records.

    Pass maps to 1.0, fail maps to 0.0, and not_evaluable has a label without a
    numeric score. The exporter does not copy messages, evidence, case IDs, or
    assertion IDs. A record carries a trace ID when the score report has one.
    """
    if not isinstance(report, dict):
        raise InputError("TraceBench score report must be a JSON object")
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        raise InputError("TraceBench score report schema_version must be 1")
    suite_id = report.get("suite_id")
    if not isinstance(suite_id, str) or not suite_id.strip():
        raise InputError("TraceBench score report suite_id must be a non-empty string")
    cases = report.get("cases")
    if not isinstance(cases, list):
        raise InputError("TraceBench score report cases must be an array")

    records: list[dict[str, Any]] = []
    for case_index, case in enumerate(cases):
        where = f"cases[{case_index}]"
        if not isinstance(case, dict):
            raise InputError(f"{where} must be an object")
        trace_id = case.get("trace_id")
        if trace_id is not None:
            trace_id = _required_id(trace_id, f"{where}.trace_id", 32)
        assertions = case.get("assertions")
        if not isinstance(assertions, list):
            raise InputError(f"{where}.assertions must be an array")
        for assertion_index, assertion in enumerate(assertions):
            assertion_where = f"{where}.assertions[{assertion_index}]"
            if not isinstance(assertion, dict):
                raise InputError(f"{assertion_where} must be an object")
            assertion_type = assertion.get("type")
            if not isinstance(assertion_type, str) or assertion_type not in ASSERTION_CAPABILITIES:
                raise InputError(f"{assertion_where}.type is not a supported assertion type")
            status = assertion.get("status")
            if not isinstance(status, str) or status not in _STATUS_VALUES:
                raise InputError(f"{assertion_where}.status is invalid")

            attributes = [
                {
                    "key": "gen_ai.evaluation.name",
                    "value": {"stringValue": f"tracebench.{assertion_type}"},
                },
                {
                    "key": "gen_ai.evaluation.score.label",
                    "value": {"stringValue": "not_evaluable" if status == "not_evaluable" else status},
                },
            ]
            if status != "not_evaluable":
                attributes.append({
                    "key": "gen_ai.evaluation.score.value",
                    "value": {"doubleValue": 1.0 if status == "pass" else 0.0},
                })
            record: dict[str, Any] = {
                "eventName": "gen_ai.evaluation.result",
                "severityNumber": 9,
                "severityText": "INFO",
                "attributes": attributes,
            }
            if trace_id is not None:
                record["traceId"] = trace_id
            records.append(record)

    return {
        "resourceLogs": [{
            "resource": {
                "attributes": [{
                    "key": "service.name",
                    "value": {"stringValue": "tracebench"},
                }],
            },
            "scopeLogs": [{
                "scope": {"name": "tracebench"},
                "logRecords": records,
            }],
        }],
    }


def export_score_report(path: str | Path) -> dict[str, Any]:
    """Read and convert one TraceBench score report."""
    return score_report_to_otlp_logs(_read_score_report(path))
