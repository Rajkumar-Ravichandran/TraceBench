from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.mlflow_assessment_seed import mlflow_assessments_to_seed

TRACE_ID = "tr-0123456789abcdef0123456789abcdef"


def _trace(assessments: list[object]) -> dict:
    return {
        "info": {"trace_id": TRACE_ID, "assessments": assessments},
        "data": {
            "spans": [
                {
                    "trace_id": "ASNFZ4mrze8BI0VniavN7w==",
                    "span_id": "ERERERERERE=",
                    "name": "root",
                    "start_time_unix_nano": 1,
                    "end_time_unix_nano": 2,
                    "status": {"code": "STATUS_CODE_OK"},
                    "attributes": {},
                    "events": [],
                    "links": [],
                }
            ]
        },
    }


def _write(tmp_path: Path, value: object, name: str = "traces.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_expectation_becomes_review_only_candidate_with_provenance(
    tmp_path: Path,
) -> None:
    source = _write(
        tmp_path,
        _trace(
            [
                {
                    "assessment_id": "asmt-1",
                    "assessment_name": "expected_answer",
                    "source": {"source_type": "HUMAN", "source_id": "reviewer-7"},
                    "span_id": "1111111111111111",
                    "valid": True,
                    "expectation": {"value": {"answer": 42}},
                }
            ]
        ),
    )

    seed = mlflow_assessments_to_seed(source)

    assert seed["case_count"] == 1
    assert seed["source_trace_count"] == 1
    source_reference = seed["source_traces"][0]
    assert source_reference["trace_id"] == TRACE_ID
    assert len(source_reference["trace_sha256"]) == 64
    assert "trace" not in source_reference
    assert seed["source_traces_included"] is False
    case = seed["cases"][0]
    assert case["source"]["trace_id"] == TRACE_ID
    assert case["source"]["assessment"]["assessment_id"] == "asmt-1"
    assert case["source"]["assessment"]["source"]["source_id"] == "reviewer-7"
    assert case["candidate_expected_value"] == {
        "name": "expected_answer",
        "value": {"answer": 42},
        "span_id": "1111111111111111",
    }
    assert case["review_status"] == "needs_human_review"
    assert case["oracle_status"] == "not_approved"


def test_reads_mlflow_json_format_serialized_expectation_value(tmp_path: Path) -> None:
    seed = mlflow_assessments_to_seed(
        _write(
            tmp_path,
            _trace(
                [
                    {
                        "assessment_name": "expected_tool_call",
                        "source": {"source_type": "HUMAN"},
                        "expectation": {
                            "serialized_value": {
                                "serialization_format": "JSON_FORMAT",
                                "value": '{"tool":"lookup","arguments":{"id":7}}',
                            }
                        },
                    }
                ]
            ),
        )
    )

    assert seed["cases"][0]["candidate_expected_value"]["value"] == {
        "tool": "lookup",
        "arguments": {"id": 7},
    }


def test_feedback_is_classified_and_never_becomes_candidate_oracle(
    tmp_path: Path,
) -> None:
    source = _write(
        tmp_path,
        _trace(
            [
                {
                    "assessment_id": "feedback-1",
                    "assessment_name": "correctness",
                    "source": {"source_type": "LLM_JUDGE", "source_id": "judge-x"},
                    "feedback": {"value": 0.9},
                }
            ]
        ),
    )

    seed = mlflow_assessments_to_seed(source)

    assert seed["cases"] == []
    assert seed["review_items"][0]["classification"] == "feedback_only"
    assert seed["review_items"][0]["trace_index"] == 0
    assert seed["review_items"][0]["feedback_value"] == 0.9
    assert "not an expected result" in seed["review_items"][0]["reason"]


def test_invalid_overridden_expectation_is_excluded_with_provenance(
    tmp_path: Path,
) -> None:
    seed = mlflow_assessments_to_seed(
        _write(
            tmp_path,
            _trace(
                [
                    {
                        "assessment_id": "old-expectation",
                        "assessment_name": "expected_answer",
                        "source": {"source_type": "HUMAN"},
                        "valid": False,
                        "overrides": "new-expectation",
                        "expectation": {"value": "old"},
                    }
                ]
            ),
        )
    )

    assert seed["cases"] == []
    assert seed["review_items"][0]["classification"] == "superseded_expectation"
    assert seed["review_items"][0]["provenance"]["overrides"] == "new-expectation"


def test_override_link_excludes_old_expectation_even_if_valid_flag_is_stale(
    tmp_path: Path,
) -> None:
    seed = mlflow_assessments_to_seed(
        _write(
            tmp_path,
            _trace(
                [
                    {
                        "assessment_id": "old-expectation",
                        "assessment_name": "expected_answer",
                        "source": {"source_type": "HUMAN"},
                        "valid": True,
                        "expectation": {"value": "old"},
                    },
                    {
                        "assessment_id": "new-expectation",
                        "assessment_name": "expected_answer",
                        "source": {"source_type": "HUMAN"},
                        "overrides": "old-expectation",
                        "expectation": {"value": "new"},
                    },
                ]
            ),
        )
    )

    assert [case["candidate_expected_value"]["value"] for case in seed["cases"]] == [
        "new"
    ]
    assert seed["review_items"][0]["classification"] == "superseded_expectation"
    assert "overrides field" in seed["review_items"][0]["reason"]


def test_full_source_traces_require_explicit_opt_in(tmp_path: Path) -> None:
    source = _write(
        tmp_path,
        _trace(
            [
                {
                    "assessment_name": "expected_answer",
                    "source": {"source_type": "HUMAN"},
                    "expectation": {"value": "safe"},
                }
            ]
        ),
    )

    seed = mlflow_assessments_to_seed(source, include_source_traces=True)

    assert seed["source_traces_included"] is True
    assert seed["source_traces"][0]["trace"]["info"]["trace_id"] == TRACE_ID


@pytest.mark.parametrize(
    ("assessment", "classification", "reason"),
    [
        ("bad", "malformed_assessment", "must be an object"),
        (
            {
                "assessment_name": "answer",
                "source": {"source_type": "HUMAN"},
                "expectation": "bad",
            },
            "malformed_assessment",
            "must be an object",
        ),
        (
            {
                "assessment_name": "answer",
                "source": {"source_type": "HUMAN"},
                "expectation": {},
            },
            "malformed_assessment",
            "no value field",
        ),
        (
            {"assessment_name": "answer", "expectation": {"value": 1}},
            "malformed_assessment",
            "source_type",
        ),
        (
            {
                "assessment_name": "answer",
                "source": {"source_type": "HUMAN"},
                "expectation": {
                    "serialized_value": {
                        "serialization_format": "XML_FORMAT",
                        "value": "<answer />",
                    }
                },
            },
            "unsupported_assessment",
            "not JSON_FORMAT",
        ),
        (
            {
                "assessment_name": "answer",
                "source": {"source_type": "HUMAN"},
                "expectation": {
                    "serialized_value": {
                        "serialization_format": "JSON_FORMAT",
                        "value": "{bad json}",
                    }
                },
            },
            "malformed_assessment",
            "invalid JSON",
        ),
        (
            {
                "assessment_name": "answer",
                "source": {"source_type": "HUMAN", "source_id": 5},
                "expectation": {"value": 1},
            },
            "malformed_assessment",
            "source_type",
        ),
        (
            {
                "assessment_name": "answer",
                "source": {"source_type": "HUMAN"},
                "expectation": {"value": "x"},
                "feedback": {"value": True},
            },
            "unsupported_assessment",
            "exactly one",
        ),
        (
            {
                "assessment_name": "issue-1",
                "source": {"source_type": "LLM_JUDGE"},
                "issue": {"issue_name": "quality issue"},
            },
            "unsupported_issue_reference",
            "do not define",
        ),
    ],
)
def test_unsupported_and_malformed_assessments_are_classified(
    tmp_path: Path, assessment: object, classification: str, reason: str
) -> None:
    seed = mlflow_assessments_to_seed(_write(tmp_path, _trace([assessment])))

    assert seed["cases"] == []
    assert seed["review_items"][0]["classification"] == classification
    assert reason in seed["review_items"][0]["reason"]


def test_jsonl_import_is_deterministic(tmp_path: Path) -> None:
    assessment = {
        "assessment_id": "asmt-2",
        "assessment_name": "expected_label",
        "source": {"source_type": "HUMAN"},
        "expectation": {"value": "safe"},
    }
    path = tmp_path / "traces.jsonl"
    line = json.dumps(_trace([assessment]))
    path.write_text(f"{line}\n{line}\n", encoding="utf-8")

    first = mlflow_assessments_to_seed(path)
    second = mlflow_assessments_to_seed(path)

    assert first == second
    assert first["trace_count"] == 2
    assert first["case_count"] == 2
    assert first["cases"][0]["id"] != first["cases"][1]["id"]
    assert [case["source"]["trace_index"] for case in first["cases"]] == [0, 1]


def test_cli_writes_seed_and_blocks_input_overwrite(tmp_path: Path, capsys) -> None:
    source = _write(
        tmp_path,
        _trace(
            [
                {
                    "assessment_name": "expected_answer",
                    "source": {"source_type": "HUMAN"},
                    "expectation": {"value": {"token": "keep-this-literal-value"}},
                }
            ]
        ),
    )
    output = tmp_path / "seed.json"

    assert main(["mlflow-assessment-seed", str(source), "--json-out", str(output)]) == 0
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["case_count"] == 1
    assert written["source_traces_included"] is False
    assert (
        written["cases"][0]["candidate_expected_value"]["value"]["token"]
        == "keep-this-literal-value"
    )
    assert '"status": "ok"' in capsys.readouterr().out

    assert main(["mlflow-assessment-seed", str(source), "--json-out", str(source)]) == 2
    assert "would overwrite input" in capsys.readouterr().err

    full_output = tmp_path / "seed-with-traces.json"
    assert (
        main(
            [
                "mlflow-assessment-seed",
                str(source),
                "--json-out",
                str(full_output),
                "--include-source-traces",
            ]
        )
        == 0
    )
    full_written = json.loads(full_output.read_text(encoding="utf-8"))
    assert full_written["source_traces_included"] is True
    assert full_written["source_traces"][0]["trace"]["info"]["trace_id"] == TRACE_ID


def test_assessments_field_must_be_an_array(tmp_path: Path) -> None:
    source = _write(tmp_path, _trace({"expectation": {"value": 1}}))

    with pytest.raises(InputError, match="assessments must be an array"):
        mlflow_assessments_to_seed(source)
