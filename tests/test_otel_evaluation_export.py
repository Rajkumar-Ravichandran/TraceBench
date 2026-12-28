from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.otel_evaluation_export import score_report_to_otlp_logs
from tracebench.otel_evaluations import summarize_evaluation_events


def _report() -> dict:
    return {
        "schema_version": 1,
        "suite_id": "private-suite-name",
        "cases": [
            {
                "id": "private-case-id",
                "trace_id": "a" * 32,
                "assertions": [
                    {
                        "id": "private-assertion-id",
                        "type": "required_tool",
                        "status": "pass",
                        "message": "private evidence text",
                        "evidence": [{"span_id": "b" * 16}],
                    },
                    {"id": "quality-check", "type": "final_contains", "status": "fail"},
                    {"id": "timing", "type": "max_latency_ms", "status": "not_evaluable"},
                ],
            },
            {
                "id": "missing-trace",
                "trace_id": None,
                "assertions": [
                    {"id": "control", "type": "no_tool_errors", "status": "pass"},
                ],
            },
        ],
    }


def test_exports_privacy_minimized_events_with_trace_context_and_status_mapping(
    tmp_path: Path,
) -> None:
    payload = score_report_to_otlp_logs(_report())
    records = payload["resourceLogs"][0]["scopeLogs"][0]["logRecords"]

    assert len(records) == 4
    assert records[0]["eventName"] == "gen_ai.evaluation.result"
    assert records[0]["traceId"] == "a" * 32
    assert "spanId" not in records[0]
    assert "timeUnixNano" not in records[0]
    values = {
        item["key"]: item["value"]
        for item in records[0]["attributes"]
    }
    assert values["gen_ai.evaluation.name"] == {"stringValue": "tracebench.required_tool"}
    assert values["gen_ai.evaluation.score.label"] == {"stringValue": "pass"}
    assert values["gen_ai.evaluation.score.value"] == {"doubleValue": 1.0}

    not_evaluable = records[2]
    not_evaluable_attributes = {
        item["key"]: item["value"] for item in not_evaluable["attributes"]
    }
    assert not_evaluable_attributes["gen_ai.evaluation.score.label"] == {
        "stringValue": "not_evaluable"
    }
    assert "gen_ai.evaluation.score.value" not in not_evaluable_attributes
    assert "traceId" not in records[3]
    encoded = json.dumps(payload)
    for private_value in ("private-suite-name", "private-case-id", "private-assertion-id", "private evidence text"):
        assert private_value not in encoded

    otlp_path = tmp_path / "events.json"
    otlp_path.write_text(json.dumps(payload), encoding="utf-8")
    summary = summarize_evaluation_events(otlp_path)
    assert summary["event_count"] == 4
    assert summary["metrics"] == [
        {
            "name": "tracebench.final_contains",
            "event_count": 1,
            "numeric_score_count": 1,
            "mean_score": 0.0,
            "min_score": 0.0,
            "max_score": 0.0,
            "label_counts": {"fail": 1},
        },
        {
            "name": "tracebench.max_latency_ms",
            "event_count": 1,
            "numeric_score_count": 0,
            "mean_score": None,
            "min_score": None,
            "max_score": None,
            "label_counts": {"not_evaluable": 1},
        },
        {
            "name": "tracebench.no_tool_errors",
            "event_count": 1,
            "numeric_score_count": 1,
            "mean_score": 1.0,
            "min_score": 1.0,
            "max_score": 1.0,
            "label_counts": {"pass": 1},
        },
        {
            "name": "tracebench.required_tool",
            "event_count": 1,
            "numeric_score_count": 1,
            "mean_score": 1.0,
            "min_score": 1.0,
            "max_score": 1.0,
            "label_counts": {"pass": 1},
        },
    ]


def test_cli_writes_otlp_export_and_blocks_input_overwrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report_path = tmp_path / "score.json"
    report_path.write_text(json.dumps(_report()), encoding="utf-8")
    output_path = tmp_path / "events.json"

    assert main([
        "evaluation-events-export",
        str(report_path),
        "--otlp-out",
        str(output_path),
    ]) == 0
    assert json.loads(output_path.read_text(encoding="utf-8"))["resourceLogs"]
    assert json.loads(capsys.readouterr().out)["event_count"] == 4

    assert main([
        "evaluation-events-export",
        str(report_path),
        "--otlp-out",
        str(report_path),
    ]) == 2
    assert json.loads(report_path.read_text(encoding="utf-8"))["suite_id"] == "private-suite-name"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda report: report.update(schema_version=True), "schema_version"),
        (lambda report: report["cases"][0].update(trace_id="bad-id"), "trace_id"),
        (lambda report: report["cases"][0]["assertions"][0].update(type="private_type"), "type"),
        (lambda report: report["cases"][0]["assertions"][0].update(status=[]), "status"),
        (lambda report: report["cases"][0].update(assertions=None), "assertions"),
    ],
)
def test_rejects_invalid_score_report_fields(change, message: str) -> None:
    report = _report()
    change(report)
    with pytest.raises(InputError, match=message):
        score_report_to_otlp_logs(report)
