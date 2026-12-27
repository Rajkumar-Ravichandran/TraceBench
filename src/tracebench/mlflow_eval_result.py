"""Import a local MLflow GenAI EvaluationResult export without MLflow dependencies."""

from __future__ import annotations

import math
from typing import Any

from .errors import InputError

_SCHEMA = "tracebench.mlflow_genai_eval_export/v1"
_SOURCE_RUN_ID = "mlflow.assessment.sourceRunId"
_MAX_ROWS = 100_000
_MAX_ASSESSMENTS_PER_ROW = 10_000


def _text(value: Any, label: str, *, optional: bool = False) -> str | None:
    if optional and (value is None or value == ""):
        return None
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"MLflow evaluation export {label} must be a non-empty string")
    return value.strip()


def _json_value(value: Any, label: str) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if math.isfinite(value):
            return
        raise InputError(f"{label} must be finite")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _json_value(item, f"{label}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise InputError(f"{label} object keys must be strings")
            _json_value(item, f"{label}.{key}")
        return
    raise InputError(f"{label} must contain JSON values only")


def _feedback_rows(
    raw_assessments: Any,
    *,
    run_id: str,
    row_index: int,
    assessment_names: set[str],
    include_values: bool,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int], dict[str, int]]:
    if raw_assessments is None:
        raw_assessments = []
    if not isinstance(raw_assessments, list):
        raise InputError(f"rows[{row_index}].assessments must be an array")
    if len(raw_assessments) > _MAX_ASSESSMENTS_PER_ROW:
        raise InputError(f"rows[{row_index}].assessments exceeds the per-row limit")

    current: dict[str, list[dict[str, Any]]] = {}
    foreign_counts = {name: 0 for name in assessment_names}
    overridden_counts = {name: 0 for name in assessment_names}
    for assessment_index, assessment in enumerate(raw_assessments):
        where = f"rows[{row_index}].assessments[{assessment_index}]"
        if not isinstance(assessment, dict):
            raise InputError(f"{where} must be an object")
        feedback = assessment.get("feedback")
        if feedback is None:
            continue
        if not isinstance(feedback, dict):
            raise InputError(f"{where}.feedback must be an object")
        metadata = assessment.get("metadata", {})
        if not isinstance(metadata, dict):
            raise InputError(f"{where}.metadata must be an object")
        source_run_id = metadata.get(_SOURCE_RUN_ID)
        name = assessment.get("assessment_name", assessment.get("name"))
        if source_run_id == run_id and (
            not isinstance(name, str) or name not in assessment_names
        ):
            raise InputError(
                f"{where} has current-run feedback that is absent from assessment_names"
            )
        if not isinstance(name, str) or name not in assessment_names:
            continue
        if source_run_id != run_id:
            foreign_counts[name] += 1
            continue
        if "valid" in assessment and not isinstance(assessment["valid"], bool):
            raise InputError(f"{where}.valid must be a boolean when present")
        if assessment.get("valid") is False:
            overridden_counts[name] += 1
            continue
        rationale = assessment.get("rationale")
        if rationale is not None and not isinstance(rationale, str):
            raise InputError(f"{where}.rationale must be a string when present")

        error = feedback.get("error")
        if error is not None and not isinstance(error, dict):
            raise InputError(f"{where}.feedback.error must be an object when present")
        error_message = error.get("error_message") if error else None
        error_code = error.get("error_code") if error else None
        if error_message is not None and not isinstance(error_message, str):
            raise InputError(f"{where}.feedback.error.error_message must be a string")
        if error_code is not None and not isinstance(error_code, str):
            raise InputError(f"{where}.feedback.error.error_code must be a string")

        value_present = "value" in feedback and feedback["value"] is not None
        if value_present:
            _json_value(feedback["value"], f"{where}.feedback.value")
        if error_message or error_code:
            state = "scorer_error"
        elif value_present:
            state = "scored"
        else:
            state = "empty_feedback"

        outcome: dict[str, Any] = {
            "state": state,
            "rationale_present": bool(rationale and rationale.strip()),
        }
        assessment_id = assessment.get("assessment_id")
        if assessment_id is not None:
            outcome["assessment_id"] = _text(assessment_id, f"{where}.assessment_id")
        if error_code:
            outcome["error_code"] = error_code
        if include_values and value_present:
            outcome["value"] = feedback["value"]
        current.setdefault(name, []).append(outcome)

    return current, foreign_counts, overridden_counts


def mlflow_evaluation_result_audit(
    value: Any, *, include_values: bool = False
) -> dict[str, Any]:
    """Create a privacy-minimized row coverage audit from an MLflow result export.

    The importer only counts Feedback assessments that carry the current MLflow run ID.
    It does not infer pass/fail semantics for scorer values.
    """
    if not isinstance(value, dict):
        raise InputError("MLflow evaluation export must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("MLflow evaluation export schema_version must be 1")
    if value.get("ml_schema") != _SCHEMA:
        raise InputError(f"MLflow evaluation export ml_schema must be {_SCHEMA!r}")

    run_id = _text(value.get("run_id"), "run_id")
    assert run_id is not None
    metadata: dict[str, str] = {"run_id": run_id}
    for key in (
        "experiment_id",
        "experiment_name",
        "run_name",
        "model_id",
        "mlflow_version",
    ):
        if key in value:
            parsed = _text(value[key], key, optional=True)
            if parsed is not None:
                metadata[key] = parsed

    names = value.get("assessment_names")
    if not isinstance(names, list) or not names:
        raise InputError(
            "MLflow evaluation export assessment_names must be a non-empty array"
        )
    assessment_names: list[str] = []
    seen_names: set[str] = set()
    for index, name in enumerate(names):
        parsed = _text(name, f"assessment_names[{index}]")
        assert parsed is not None
        if parsed in seen_names:
            raise InputError(f"duplicate assessment name {parsed!r}")
        seen_names.add(parsed)
        assessment_names.append(parsed)

    metrics = value.get("metrics", {})
    if not isinstance(metrics, dict):
        raise InputError("MLflow evaluation export metrics must be an object")
    for key, metric in metrics.items():
        if (
            not isinstance(key, str)
            or isinstance(metric, bool)
            or not isinstance(metric, (int, float))
        ):
            raise InputError(
                "MLflow evaluation export metrics must map strings to numbers"
            )
        if not math.isfinite(metric):
            raise InputError(f"MLflow evaluation export metric {key!r} must be finite")

    raw_rows = value.get("rows")
    if not isinstance(raw_rows, list):
        raise InputError("MLflow evaluation export rows must be an array")
    if len(raw_rows) > _MAX_ROWS:
        raise InputError(f"MLflow evaluation export exceeds {_MAX_ROWS} rows")

    rows: list[dict[str, Any]] = []
    totals = {
        name: {
            "rows_total": len(raw_rows),
            "scored_rows": 0,
            "unscored_rows": 0,
            "scorer_error_rows": 0,
            "empty_feedback_rows": 0,
            "partial_feedback_rows": 0,
            "unverified_feedback_rows": 0,
            "overridden_rows": 0,
            "feedback_records": 0,
        }
        for name in assessment_names
    }
    for index, raw_row in enumerate(raw_rows):
        if not isinstance(raw_row, dict):
            raise InputError(f"rows[{index}] must be an object")
        row: dict[str, Any] = {"row_index": index + 1}
        for id_key in ("trace_id", "request_id"):
            if id_key in raw_row:
                parsed_id = _text(
                    raw_row[id_key], f"rows[{index}].{id_key}", optional=True
                )
                if parsed_id is not None:
                    row[id_key] = parsed_id

        current, foreign_counts, overridden_counts = _feedback_rows(
            raw_row.get("assessments"),
            run_id=run_id,
            row_index=index,
            assessment_names=seen_names,
            include_values=include_values,
        )
        scores: list[dict[str, Any]] = []
        for name in assessment_names:
            outcomes = current.get(name, [])
            foreign_count = foreign_counts[name]
            overridden_count = overridden_counts[name]
            if not outcomes:
                if overridden_count:
                    state = "overridden_feedback"
                    totals[name]["overridden_rows"] += 1
                elif foreign_count:
                    state = "unverified_feedback"
                    totals[name]["unverified_feedback_rows"] += 1
                else:
                    state = "unscored"
                    totals[name]["unscored_rows"] += 1
                scores.append(
                    {
                        "assessment_name": name,
                        "state": state,
                        "foreign_feedback_count": foreign_count,
                        "overridden_feedback_count": overridden_count,
                    }
                )
                continue

            states = {outcome["state"] for outcome in outcomes}
            if states == {"scored"}:
                row_state = "scored"
                totals[name]["scored_rows"] += 1
            elif "scorer_error" in states:
                row_state = "scorer_error"
                totals[name]["scorer_error_rows"] += 1
            elif "scored" in states:
                row_state = "partial_feedback"
                totals[name]["partial_feedback_rows"] += 1
            else:
                row_state = "empty_feedback"
                totals[name]["empty_feedback_rows"] += 1
            totals[name]["feedback_records"] += len(outcomes)
            scores.append(
                {
                    "assessment_name": name,
                    "state": row_state,
                    "feedback_records": outcomes,
                }
            )
        row["scores"] = scores
        rows.append(row)

    return {
        "schema_version": "1.0.0",
        "report_type": "mlflow_genai_evaluation_row_audit",
        "source": {"product": "mlflow.genai.evaluate", **metadata},
        "row_count": len(rows),
        "assessment_summary": [
            {"assessment_name": name, **totals[name]} for name in assessment_names
        ],
        "mlflow_metrics": metrics,
        "rows": rows,
        "values_included": include_values,
        "limits": [
            "This report counts only feedback linked to the stated MLflow run ID.",
            "Missing feedback is not assigned a cause unless the export contains foreign-run feedback.",
            "The importer does not infer scorer pass/fail rules or certify MLflow run quality.",
            "Input, output, span, rationale, and error-message text are omitted from this report.",
            "Score values are omitted unless --include-values is used.",
        ],
    }
