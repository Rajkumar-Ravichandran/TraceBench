from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.otel_evaluations import summarize_evaluation_events


def _record(name: str, *, score: object = 0.5, attrs: list[dict] | None = None) -> dict:
    attributes = [
        {"key": "gen_ai.evaluation.name", "value": {"stringValue": name}},
    ]
    if score is not None:
        value = {"doubleValue": score} if isinstance(score, (int, float)) else score
        attributes.append({"key": "gen_ai.evaluation.score.value", "value": value})
    return {"eventName": "gen_ai.evaluation.result", "attributes": attributes if attrs is None else attrs}


def _write(tmp_path: Path, records: list[dict]) -> Path:
    path = tmp_path / "logs.json"
    path.write_text(json.dumps({"resourceLogs": [{"scopeLogs": [{"logRecords": records}]}]}), encoding="utf-8")
    return path


def test_summarizes_only_target_events_and_omits_private_attributes(tmp_path: Path) -> None:
    record = _record("quality", score=0.5)
    record["attributes"].append({"key": "gen_ai.evaluation.explanation", "value": {"stringValue": "private words"}})
    path = _write(tmp_path, [record, _record("quality", score=1.0), {"eventName": "other", "attributes": []}])
    report = summarize_evaluation_events(path)
    assert report["event_count"] == 2
    assert report["metrics"] == [{
        "name": "quality", "event_count": 2, "numeric_score_count": 2,
        "mean_score": 0.75, "min_score": 0.5, "max_score": 1.0, "label_counts": {},
    }]
    assert "private words" not in json.dumps(report)
    assert report["event_semconv_status"] == "development"


def test_supports_label_only_events_and_cli_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _write(tmp_path, [_record("safety", score=None, attrs=[
        {"key": "gen_ai.evaluation.name", "value": {"stringValue": "safety"}},
        {"key": "gen_ai.evaluation.score.label", "value": {"stringValue": "passed"}},
    ])])
    out = tmp_path / "report.json"
    assert main(["evaluation-events", str(path), "--json-out", str(out)]) == 0
    assert json.loads(out.read_text())["metrics"][0]["label_counts"] == {"passed": 1}
    assert json.loads(capsys.readouterr().out)["event_count"] == 1


def test_preserves_response_id_when_no_span_context_is_available(tmp_path: Path) -> None:
    path = _write(tmp_path, [_record("quality", attrs=[
        {"key": "gen_ai.evaluation.name", "value": {"stringValue": "quality"}},
        {"key": "gen_ai.response.id", "value": {"stringValue": "response-17"}},
    ])])
    event = summarize_evaluation_events(path)["events"][0]
    assert event["trace_id"] is None
    assert event["span_id"] is None
    assert event["response_id"] == "response-17"


@pytest.mark.parametrize("score", [True, float("inf"), "0.5"])
def test_rejects_invalid_scores(tmp_path: Path, score: object) -> None:
    if score == float("inf"):
        path = tmp_path / "logs.json"
        path.write_text('{"resourceLogs":[{"scopeLogs":[{"logRecords":[{"eventName":"gen_ai.evaluation.result","attributes":[{"key":"gen_ai.evaluation.name","value":{"stringValue":"x"}},{"key":"gen_ai.evaluation.score","value":{"doubleValue":NaN}}]}]}]}]}')
    else:
        path = _write(tmp_path, [_record("x", score=score)])
    with pytest.raises(InputError):
        summarize_evaluation_events(path)


def test_rejects_duplicate_attribute_keys_and_missing_name(tmp_path: Path) -> None:
    duplicate = _write(tmp_path, [_record("x", attrs=[
        {"key": "gen_ai.evaluation.name", "value": {"stringValue": "x"}},
        {"key": "gen_ai.evaluation.name", "value": {"stringValue": "y"}},
    ])])
    with pytest.raises(InputError, match="duplicate OTLP attribute key"):
        summarize_evaluation_events(duplicate)
    missing = _write(tmp_path, [_record("x", attrs=[])])
    with pytest.raises(InputError, match="evaluation.name"):
        summarize_evaluation_events(missing)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("traceId", "0" * 32, "traceId must not be all zeroes"),
        ("spanId", "bad", "spanId must be 16 hexadecimal characters"),
        ("timeUnixNano", "not-a-time", "timeUnixNano must be an integer"),
    ],
)
def test_rejects_invalid_context_fields(tmp_path: Path, field: str, value: str, message: str) -> None:
    record = _record("quality")
    record[field] = value
    with pytest.raises(InputError, match=message):
        summarize_evaluation_events(_write(tmp_path, [record]))


def test_empty_export_has_stable_empty_summary(tmp_path: Path) -> None:
    path = tmp_path / "empty.json"
    path.write_text('{"resourceLogs":[]}', encoding="utf-8")
    report = summarize_evaluation_events(path)
    assert report["event_count"] == 0
    assert report["metrics"] == []
    assert report["events"] == []
