from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.otel_genai_metrics import (
    summarize_genai_metrics,
    summarize_genai_token_metrics,
)

COUNTER = "gen_ai.client.inference.usage.input_tokens"
HISTOGRAM = "gen_ai.client.inference.operation.input_tokens"
AGENT_INFERENCE_CALLS = "gen_ai.invoke_agent.inference_calls"
AGENT_TOOL_CALLS = "gen_ai.invoke_agent.tool_calls"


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


def _agent_call_histogram(name: str, unit: str, value: int, agent: str) -> dict:
    bounds = [1, 2, 4, 8, 16, 32, 64, 128]
    bucket_counts = [0] * (len(bounds) + 1)
    bucket_counts[next(index for index, bound in enumerate(bounds) if value <= bound)] = 1
    return {"name": name, "unit": unit, "histogram": {
        "aggregationTemporality": 2,
        "dataPoints": [{
            "startTimeUnixNano": "10", "timeUnixNano": "20", "count": "1",
            "sum": value, "explicitBounds": bounds, "bucketCounts": bucket_counts,
            "attributes": [
                _attribute("gen_ai.operation.name", "invoke_agent"),
                _attribute("gen_ai.agent.name", agent),
            ],
        }],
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


def test_original_public_function_name_remains_compatible(tmp_path: Path) -> None:
    source = _write(tmp_path, _export([_counter()]))
    assert summarize_genai_token_metrics(source) == summarize_genai_metrics(source)


def test_agent_call_histograms_keep_invocation_points_separate(tmp_path: Path) -> None:
    report = summarize_genai_token_metrics(_write(tmp_path, _export([
        _agent_call_histogram(AGENT_INFERENCE_CALLS, "{inference_call}", 3, "coordinator"),
        _agent_call_histogram(AGENT_INFERENCE_CALLS, "{inference_call}", 2, "researcher"),
        _agent_call_histogram(AGENT_TOOL_CALLS, "{tool_call}", 1, "coordinator"),
    ])))

    points = report["data_points"]
    assert report["recognized_metric_count"] == 3
    assert report["data_point_count"] == 3
    assert [point["name"] for point in points] == [
        AGENT_INFERENCE_CALLS, AGENT_INFERENCE_CALLS, AGENT_TOOL_CALLS
    ]
    assert [point["unit"] for point in points] == [
        "{inference_call}", "{inference_call}", "{tool_call}"
    ]
    assert [point["sum"] for point in points] == [3, 2, 1]
    assert [point["attributes"]["gen_ai.agent.name"] for point in points] == [
        "coordinator", "researcher", "coordinator"
    ]
    assert "per invocation" in " ".join(report["limits"])
    assert points[0]["aggregation_temporality"] == "cumulative"


def test_bundled_example_covers_token_and_agent_call_metrics() -> None:
    example = Path(__file__).parents[1] / "examples" / "genai-token-metrics.otlp.json"
    report = summarize_genai_metrics(example)
    assert report["recognized_metric_count"] == 4
    assert report["data_point_count"] == 5
    assert {point["name"] for point in report["data_points"]} >= {
        AGENT_INFERENCE_CALLS, AGENT_TOOL_CALLS,
    }


@pytest.mark.parametrize(("name", "unit"), [
    (AGENT_INFERENCE_CALLS, "{token}"),
    (AGENT_TOOL_CALLS, "{inference_call}"),
])
def test_agent_call_histograms_reject_wrong_unit(tmp_path: Path, name: str, unit: str) -> None:
    with pytest.raises(InputError, match="unit"):
        summarize_genai_token_metrics(_write(tmp_path, _export([
            _agent_call_histogram(name, unit, 1, "worker"),
        ])))


def test_agent_call_histograms_require_operation_name(tmp_path: Path) -> None:
    metric = _agent_call_histogram(AGENT_INFERENCE_CALLS, "{inference_call}", 1, "worker")
    metric["histogram"]["dataPoints"][0]["attributes"] = []
    with pytest.raises(InputError, match="gen_ai.operation.name"):
        summarize_genai_token_metrics(_write(tmp_path, _export([metric])))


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


def test_cli_genai_metrics_alias_writes_agent_call_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = _write(tmp_path, _export([
        _agent_call_histogram(AGENT_TOOL_CALLS, "{tool_call}", 2, "worker"),
    ]))
    assert main(["genai-metrics", str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["data_points"][0]["name"] == AGENT_TOOL_CALLS
