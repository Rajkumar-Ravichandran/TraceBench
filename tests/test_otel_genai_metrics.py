from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.otel_genai_metrics import summarize_genai_token_metrics

COUNTER = "gen_ai.client.inference.usage.input_tokens"
HISTOGRAM = "gen_ai.client.inference.operation.input_tokens"


def _attribute(key: str, value: str) -> dict:
    return {"key": key, "value": {"stringValue": value}}


def _export(metrics: list[dict]) -> dict:
    return {"resourceMetrics": [{
        "resource": {"attributes": [_attribute("service.name", "demo")]},
        "scopeMetrics": [{"metrics": metrics}],
    }]}


def _counter(value: str = "12", attrs: list[dict] | None = None) -> dict:
    return {"name": COUNTER, "sum": {
        "aggregationTemporality": 2,
        "isMonotonic": True,
        "dataPoints": [{"startTimeUnixNano": "10", "timeUnixNano": "20",
                        "asInt": value, "attributes": attrs or []}],
    }}


def _histogram() -> dict:
    return {"name": HISTOGRAM, "histogram": {
        "aggregationTemporality": 2,
        "dataPoints": [{"startTimeUnixNano": "10", "timeUnixNano": "20",
                        "count": "3", "sum": 12.0, "explicitBounds": [2, 8],
                        "bucketCounts": [1, 1, 1]}],
    }}


def _write(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "metrics.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_reports_points_without_aggregating_or_exposing_arbitrary_attributes(tmp_path: Path) -> None:
    metric = _counter(attrs=[
        _attribute("gen_ai.provider.name", "openai"),
        _attribute("gen_ai.request.model", "model sk-proj-abcdefgh12345678"),
        _attribute("gen_ai.input.messages", "private prompt text"),
    ])
    metric["sum"]["dataPoints"].append({"timeUnixNano": "30", "asInt": "19"})
    report = summarize_genai_token_metrics(_write(tmp_path, _export([metric, _histogram()])))
    assert report["data_point_count"] == 3
    assert [point.get("value") for point in report["data_points"][:2]] == [12, 19]
    assert report["data_points"][0]["attributes"] == {
        "gen_ai.provider.name": "openai",
        "gen_ai.request.model": "model [REDACTED]",
    }
    assert "private prompt text" not in json.dumps(report)
    assert report["data_points"][2]["bucket_counts"] == [1, 1, 1]
    assert report["semconv_status"] == "development"


def test_legacy_metrics_are_counted_but_not_interpreted(tmp_path: Path) -> None:
    report = summarize_genai_token_metrics(_write(tmp_path, _export([
        {"name": "gen_ai.client.token.usage", "sum": {"dataPoints": []}},
    ])))
    assert report["legacy_metric_count"] == 1
    assert report["recognized_metric_count"] == 0


@pytest.mark.parametrize("metric", [
    {"name": COUNTER, "sum": {"aggregationTemporality": 2, "isMonotonic": False, "dataPoints": []}},
    {"name": COUNTER, "sum": {"aggregationTemporality": True, "isMonotonic": True, "dataPoints": []}},
    {"name": COUNTER, "sum": {"aggregationTemporality": 2, "isMonotonic": True, "dataPoints": []},
     "histogram": {"dataPoints": []}},
    {"name": COUNTER, "sum": {"aggregationTemporality": 2, "isMonotonic": True,
                               "dataPoints": [{"timeUnixNano": "1", "asInt": "-1"}]}},
    {"name": COUNTER, "sum": {"aggregationTemporality": 2, "isMonotonic": True,
                               "dataPoints": [{"timeUnixNano": "1", "asInt": "18446744073709551616"}]}},
    {"name": HISTOGRAM, "histogram": {"aggregationTemporality": 2,
                                        "dataPoints": [{"timeUnixNano": "1", "count": "2",
                                                        "sum": 1, "explicitBounds": [2],
                                                        "bucketCounts": [1, 2]}]}},
])
def test_rejects_invalid_metric_data_points(tmp_path: Path, metric: dict) -> None:
    with pytest.raises(InputError):
        summarize_genai_token_metrics(_write(tmp_path, _export([metric])))


def test_cli_writes_json_and_rejects_input_overwrite(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = _write(tmp_path, _export([_counter()]))
    output = tmp_path / "summary.json"
    assert main(["genai-token-metrics", str(source), "--json-out", str(output)]) == 0
    assert json.loads(output.read_text())["data_point_count"] == 1
    assert json.loads(capsys.readouterr().out)["data_point_count"] == 1
    assert main(["genai-token-metrics", str(source), "--json-out", str(source)]) == 2
    assert "overwrite" in capsys.readouterr().err
