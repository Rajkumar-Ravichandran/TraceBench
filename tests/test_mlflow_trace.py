"""MLflow trace JSON and JSONL input stays local and uses synthetic values."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.evaluate import score
from tracebench.mlflow_trace import load_mlflow_trace
from tracebench.otel import load_trace_file


def _b64(value: str) -> str:
    return base64.b64encode(bytes.fromhex(value)).decode("ascii")


TRACE_ID = "0123456789abcdef0123456789abcdef"
ROOT_ID = "1111111111111111"
TOOL_ID = "2222222222222222"


def _span(span_id: str, name: str, start: int, *, parent: str | None = None) -> dict:
    return {
        "trace_id": _b64(TRACE_ID),
        "span_id": _b64(span_id),
        "parent_span_id": _b64(parent) if parent else None,
        "name": name,
        "kind": "SPAN_KIND_INTERNAL",
        "start_time_unix_nano": start,
        "end_time_unix_nano": start + 10,
        "events": [
            {
                "name": "logged",
                "time_unix_nano": start + 5,
                "attributes": {"n": json.dumps(1)},
            }
        ],
        "status": {"code": "STATUS_CODE_OK", "message": ""},
        "attributes": {
            "tracebench.case_id": json.dumps("case-1"),
            "tool.name": json.dumps(name),
        },
        "links": [],
    }


def _trace(*spans: dict) -> dict:
    return {
        "info": {"trace_id": "tr-example", "state": "OK"},
        "data": {"spans": list(spans)},
    }


def _write(tmp_path: Path, content: str, name: str = "trace.json") -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_mlflow_v3_json_and_preserves_trace_evidence(tmp_path: Path) -> None:
    root = _span(ROOT_ID, "workflow", 100)
    root["links"] = [
        {
            "trace_id": "tr-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "span_id": "bbbbbbbbbbbbbbbb",
            "attributes": {"relationship": json.dumps("retry")},
        }
    ]
    raw = _trace(
        root,
        _span(TOOL_ID, "lookup", 120, parent=ROOT_ID),
    )
    path = _write(tmp_path, json.dumps(raw))

    traces = load_trace_file(path)

    assert len(traces) == 1
    trace = traces[0]
    assert trace.source_format == "mlflow"
    assert trace.trace_id == TRACE_ID
    assert trace.case_id == "case-1"
    assert trace.timing_complete is True
    assert [(span.span_id, span.parent_span_id) for span in trace.spans] == [
        (ROOT_ID, None),
        (TOOL_ID, ROOT_ID),
    ]
    assert trace.spans[1].events == (
        {"name": "logged", "time_ns": 125, "attributes": {"n": 1}},
    )
    assert trace.spans[0].links[0]["attributes"] == {"relationship": "retry"}
    assert trace.spans[0].links[0]["trace_id"] == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def test_preserves_mlflow_location_on_linked_trace(tmp_path: Path) -> None:
    span = _span(ROOT_ID, "workflow", 100)
    span["links"] = [
        {
            "trace_id": "trace:/workspace-7/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "span_id": "bbbbbbbbbbbbbbbb",
            "attributes": {"relationship": json.dumps("handoff")},
        }
    ]

    trace = load_mlflow_trace(_write(tmp_path, json.dumps(_trace(span))))[0]

    assert trace.spans[0].links[0]["trace_id"] == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    assert trace.spans[0].links[0]["attributes"] == {
        "relationship": "handoff",
        "mlflow.trace_location": "workspace-7",
    }


def test_accepts_mlflow_link_with_no_attributes(tmp_path: Path) -> None:
    span = _span(ROOT_ID, "workflow", 100)
    span["links"] = [
        {
            "trace_id": "tr-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "span_id": "bbbbbbbbbbbbbbbb",
            "attributes": None,
        }
    ]

    trace = load_mlflow_trace(_write(tmp_path, json.dumps(_trace(span))))[0]

    assert trace.spans[0].links[0]["attributes"] == {}


def test_loads_mlflow_cli_json_array(tmp_path: Path) -> None:
    path = _write(tmp_path, json.dumps([_trace(_span(ROOT_ID, "workflow", 100))]))

    assert len(load_trace_file(path)) == 1


def test_loads_pretty_mlflow_trace_json(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        json.dumps(_trace(_span(ROOT_ID, "workflow", 100)), indent=2),
    )

    assert load_trace_file(path)[0].trace_id == TRACE_ID
    assert main(["validate", str(path)]) == 0


def test_loads_mlflow_cli_jsonl_and_scores_existing_suite(tmp_path: Path) -> None:
    first = _trace(
        _span(ROOT_ID, "workflow", 100), _span(TOOL_ID, "lookup", 120, parent=ROOT_ID)
    )
    second = _trace(_span("3333333333333333", "workflow", 200))
    path = _write(
        tmp_path, f"{json.dumps(first)}\n{json.dumps(second)}\n", "traces.jsonl"
    )

    traces = load_trace_file(path)
    result = score(
        {
            "schema_version": 1,
            "id": "mlflow-import",
            "cases": [
                {
                    "id": "case-1",
                    "assertions": [{"type": "ordered_tools", "tools": ["lookup"]}],
                }
            ],
        },
        traces[:1],
    )

    assert len(traces) == 2
    assert result["summary"]["passed"] == 1

    suite_path = _write(
        tmp_path,
        json.dumps(
            {
                "schema_version": 1,
                "id": "mlflow-cli",
                "cases": [
                    {
                        "id": "case-1",
                        "assertions": [
                            {"type": "ordered_tools", "tools": ["workflow", "lookup"]}
                        ],
                    }
                ],
            }
        ),
        "suite.json",
    )
    report_path = tmp_path / "report.json"
    cli_trace_path = _write(tmp_path, json.dumps(first), "cli-trace.json")
    assert (
        main(
            [
                "score",
                "--suite",
                str(suite_path),
                "--traces",
                str(cli_trace_path),
                "--json-out",
                str(report_path),
            ]
        )
        == 0
    )
    assert json.loads(report_path.read_text(encoding="utf-8"))["summary"]["passed"] == 1


def test_loads_mlflow_v2_span_schema(tmp_path: Path) -> None:
    span = {
        "context": {"trace_id": TRACE_ID, "span_id": ROOT_ID},
        "parent_id": None,
        "name": "legacy workflow",
        "start_time": 10,
        "end_time": 20,
        "status_code": "OK",
        "status_message": "",
        "attributes": {"tracebench.case_id": json.dumps("case-legacy")},
        "events": [{"name": "logged", "timestamp": 15, "attributes": {}}],
        "links": [],
    }
    path = _write(tmp_path, json.dumps(_trace(span)))

    trace = load_mlflow_trace(path)[0]

    assert trace.trace_id == TRACE_ID
    assert trace.spans[0].status == "OK"
    assert trace.spans[0].events[0]["time_ns"] == 15


def test_maps_explicit_mlflow_tool_span_name(tmp_path: Path) -> None:
    span = _span(TOOL_ID, "search_catalog", 100, parent=ROOT_ID)
    span["attributes"] = {
        "mlflow.spanType": json.dumps("TOOL"),
        "tracebench.case_id": json.dumps("case-1"),
    }

    trace = load_mlflow_trace(
        _write(tmp_path, json.dumps(_trace(_span(ROOT_ID, "workflow", 50), span)))
    )[0]

    tool = next(span for span in trace.spans if span.name == "search_catalog")
    assert tool.tool_name == "search_catalog"


def test_incomplete_span_timing_is_not_marked_complete(tmp_path: Path) -> None:
    span = _span(ROOT_ID, "workflow", 100)
    span["end_time_unix_nano"] = None
    trace = load_mlflow_trace(_write(tmp_path, json.dumps(_trace(span))))[0]

    assert trace.timing_complete is False
    assert trace.spans[0].end_ns == trace.spans[0].start_ns


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda span: span.update(span_id="not-an-id"), "span span_id"),
        (lambda span: span.update(start_time_unix_nano=True), "span start time"),
        (
            lambda span: span.update(status={"code": "STATUS_CODE_UNKNOWN"}),
            "unsupported MLflow span status",
        ),
        (lambda span: span.update(attributes=[]), "attributes must be an object"),
    ],
)
def test_rejects_invalid_v3_spans(tmp_path: Path, mutate, message: str) -> None:
    span = _span(ROOT_ID, "workflow", 100)
    mutate(span)

    with pytest.raises(InputError, match=message):
        load_mlflow_trace(_write(tmp_path, json.dumps(_trace(span))))


def test_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    content = '{"info":{"trace_id":"a"},"info":{"trace_id":"b"},"data":{"spans":[]}}'

    with pytest.raises(InputError, match="duplicate JSON key"):
        load_mlflow_trace(_write(tmp_path, content))


def test_rejects_duplicate_span_ids(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="duplicate span ID"):
        load_mlflow_trace(
            _write(
                tmp_path,
                json.dumps(
                    _trace(
                        _span(ROOT_ID, "one", 1),
                        _span(ROOT_ID, "two", 2),
                    )
                ),
            )
        )


def test_rejects_oversized_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tracebench import mlflow_trace

    monkeypatch.setattr(mlflow_trace, "MAX_INPUT_BYTES", 10)

    with pytest.raises(InputError, match="input limit"):
        load_mlflow_trace(_write(tmp_path, " " * 11))
