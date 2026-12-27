from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.mlflow_eval_result import mlflow_evaluation_result_audit

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "mlflow" / "evaluation-result-export.json"


def _export() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _feedback(
    name: str,
    value: object | None,
    *,
    run_id: str = "run-eval-01",
    error: dict[str, str] | None = None,
    valid: bool = True,
    rationale: str | None = None,
) -> dict:
    feedback: dict = {}
    if value is not None:
        feedback["value"] = value
    if error is not None:
        feedback["error"] = error
    row = {
        "assessment_id": f"id-{name}",
        "assessment_name": name,
        "valid": valid,
        "metadata": {"mlflow.assessment.sourceRunId": run_id},
        "feedback": feedback,
    }
    if rationale is not None:
        row["rationale"] = rationale
    return row


def test_import_keeps_score_errors_and_unverified_feedback_separate() -> None:
    report = mlflow_evaluation_result_audit(_export())

    assert report["row_count"] == 4
    assert report["values_included"] is False
    assert report["assessment_summary"] == [
        {
            "assessment_name": "correctness",
            "rows_total": 4,
            "scored_rows": 1,
            "unscored_rows": 1,
            "scorer_error_rows": 1,
            "empty_feedback_rows": 0,
            "partial_feedback_rows": 0,
            "unverified_feedback_rows": 0,
            "overridden_rows": 1,
            "feedback_records": 2,
        },
        {
            "assessment_name": "safety",
            "rows_total": 4,
            "scored_rows": 1,
            "unscored_rows": 1,
            "scorer_error_rows": 0,
            "empty_feedback_rows": 1,
            "partial_feedback_rows": 0,
            "unverified_feedback_rows": 1,
            "overridden_rows": 0,
            "feedback_records": 2,
        },
    ]
    assert report["rows"][1]["scores"][0]["state"] == "scorer_error"
    assert report["rows"][1]["scores"][1] == {
        "assessment_name": "safety",
        "state": "unverified_feedback",
        "foreign_feedback_count": 1,
        "overridden_feedback_count": 0,
    }
    assert report["rows"][2]["scores"][0]["state"] == "unscored"
    assert report["rows"][3]["scores"][0]["state"] == "overridden_feedback"
    assert report["rows"][3]["scores"][1]["state"] == "empty_feedback"
    for assessment in report["assessment_summary"]:
        assert (
            sum(
                assessment[key]
                for key in (
                    "scored_rows",
                    "unscored_rows",
                    "scorer_error_rows",
                    "empty_feedback_rows",
                    "partial_feedback_rows",
                    "unverified_feedback_rows",
                    "overridden_rows",
                )
            )
            == assessment["rows_total"]
        )


def test_default_report_omits_prompts_outputs_rationales_and_error_text() -> None:
    report = mlflow_evaluation_result_audit(_export())
    text = json.dumps(report)

    for private_text in (
        "synthetic customer question",
        "synthetic assistant response",
        "private rationale",
        "judge timeout contains a secret",
    ):
        assert private_text not in text
    assert "rationale_present" in text
    assert "error_code" in text


def test_values_are_included_only_with_explicit_opt_in() -> None:
    report = mlflow_evaluation_result_audit(_export(), include_values=True)
    first = report["rows"][0]["scores"][0]["feedback_records"][0]
    assert first["value"] is True
    assert report["values_included"] is True


def test_duplicate_trace_ids_keep_distinct_source_row_indices() -> None:
    raw = _export()
    raw["rows"][1]["trace_id"] = raw["rows"][0]["trace_id"]

    report = mlflow_evaluation_result_audit(raw)

    assert report["rows"][0]["trace_id"] == report["rows"][1]["trace_id"]
    assert [row["row_index"] for row in report["rows"]] == [1, 2, 3, 4]


def test_current_run_feedback_name_must_be_declared() -> None:
    raw = _export()
    raw["rows"] = [{"assessments": [_feedback("undeclared", True)]}]

    with pytest.raises(InputError, match="absent from assessment_names"):
        mlflow_evaluation_result_audit(raw)


def test_missing_assessments_are_unscored_rows() -> None:
    raw = _export()
    raw["rows"] = [{"trace_id": "tr-no-feedback"}, {"assessments": None}]

    report = mlflow_evaluation_result_audit(raw)

    assert report["assessment_summary"][0]["unscored_rows"] == 2
    assert [row["scores"][0]["state"] for row in report["rows"]] == [
        "unscored",
        "unscored",
    ]


def test_multiple_feedback_records_keep_row_error_visible() -> None:
    raw = _export()
    raw["rows"] = [
        {
            "assessments": [
                _feedback("correctness", True),
                _feedback(
                    "correctness",
                    None,
                    error={"error_code": "JUDGE_TIMEOUT", "error_message": "private"},
                ),
            ]
        }
    ]

    report = mlflow_evaluation_result_audit(raw)

    row = report["rows"][0]["scores"][0]
    assert row["state"] == "scorer_error"
    assert len(row["feedback_records"]) == 2
    assert report["assessment_summary"][0]["scorer_error_rows"] == 1


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda x: x.update(schema_version=True), "schema_version"),
        (lambda x: x.update(run_id=" "), "run_id"),
        (
            lambda x: x.update(assessment_names=["same", "same"]),
            "duplicate assessment name",
        ),
        (
            lambda x: x.update(rows=[{"assessments": "bad"}]),
            "assessments must be an array",
        ),
        (
            lambda x: x["rows"][0]["assessments"].append(
                _feedback("correctness", float("nan"))
            ),
            "must be finite",
        ),
    ],
)
def test_rejects_malformed_exports(mutate, message: str) -> None:
    raw = _export()
    mutate(raw)
    with pytest.raises(InputError, match=message):
        mlflow_evaluation_result_audit(raw)


def test_cli_writes_a_deterministic_privacy_minimized_report(tmp_path: Path) -> None:
    output = tmp_path / "audit.json"
    args = ["mlflow-evaluation-import", str(EXAMPLE), "--json-out", str(output)]

    assert main(args) == 0
    first = output.read_bytes()
    assert main(args) == 0
    assert output.read_bytes() == first
    assert json.loads(first)["row_count"] == 4


def test_cli_rejects_output_that_would_overwrite_input(tmp_path: Path) -> None:
    assert (
        main(
            [
                "mlflow-evaluation-import",
                str(EXAMPLE),
                "--json-out",
                str(EXAMPLE),
            ]
        )
        == 2
    )


def test_cli_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    source = tmp_path / "bad.json"
    source.write_text('{"schema_version": 1, "schema_version": 1}', encoding="utf-8")
    assert (
        main(
            [
                "mlflow-evaluation-import",
                str(source),
                "--json-out",
                str(tmp_path / "out.json"),
            ]
        )
        == 2
    )
