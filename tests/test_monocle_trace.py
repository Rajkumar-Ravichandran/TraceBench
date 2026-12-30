"""Monocle JSON trace support uses synthetic, offline OpenTelemetry spans."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.evaluate import load_suite, score
from tracebench.monocle_trace import load_monocle_trace, looks_like_monocle_export
from tracebench.otel import load_trace_file


EXAMPLE = Path(__file__).parents[1] / "examples" / "monocle" / "synthetic-trace.json"
TRACE_ID = "a" * 32
ROOT_ID = "1" * 16
TOOL_ID = "2" * 16


def _span(
    span_id: str = ROOT_ID,
    *,
    parent_id: str | None = None,
    trace_id: str = TRACE_ID,
    name: str = "workflow",
) -> dict:
    return {
        "name": name,
        "context": {"trace_id": f"0x{trace_id}", "span_id": f"0x{span_id}"},
        "parent_id": f"0x{parent_id}" if parent_id else None,
        "start_time": "2026-12-30T12:00:00.000000Z",
        "end_time": "2026-12-30T12:00:01.000000Z",
        "status": {"status_code": "OK"},
        "attributes": {"tracebench.case_id": "case-1"},
        "events": [],
        "links": [],
        "resource": {"attributes": {"service.name": "test-agent"}},
    }


def _write(tmp_path: Path, value: object) -> Path:
    path = tmp_path / "monocle.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_loads_documented_monocle_span_array_and_preserves_evidence() -> None:
    traces = load_monocle_trace(EXAMPLE)

    assert len(traces) == 1
    trace = traces[0]
    assert trace.source_format == "monocle"
    assert trace.trace_id == "a" * 32
    assert trace.case_id == "inventory-question"
    assert [(span.span_id, span.parent_span_id) for span in trace.spans] == [
        ("1" * 16, None),
        ("2" * 16, "1" * 16),
    ]
    assert trace.spans[0].events[0] == {
        "name": "input",
        "time_ns": 1_798_632_000_100_000_000,
        "attributes": {"question": "Which items need review?"},
    }
    assert trace.spans[1].tool_name == "inventory.search"
    assert trace.spans[0].resource == {"service.name": "synthetic-agent"}


def test_synthetic_monocle_example_passes_its_offline_suite() -> None:
    traces = load_trace_file(EXAMPLE)
    suite = load_suite(Path(__file__).parents[1] / "examples" / "monocle" / "demo-suite.json")

    report = score(suite, traces)

    assert report["summary"]["status"] == "pass"
    assert report["summary"]["passed"] == 2
    assert report["summary"]["not_evaluable"] == 0


def test_load_trace_file_detects_monocle_array_and_keeps_links(tmp_path: Path) -> None:
    root = _span()
    root["links"] = [{
        "context": {"trace_id": "0x" + "b" * 32, "span_id": "0x" + "3" * 16},
        "attributes": {"relationship": "handoff"},
    }]
    path = _write(tmp_path, [root])

    assert looks_like_monocle_export(path)
    trace = load_trace_file(path)[0]

    assert trace.source_format == "monocle"
    assert trace.spans[0].links == ({
        "trace_id": "b" * 32,
        "span_id": "3" * 16,
        "attributes": {"relationship": "handoff"},
    },)


def test_preserves_nanosecond_timestamp_precision(tmp_path: Path) -> None:
    row = _span()
    row["start_time"] = "2026-12-30T12:00:00.123456789Z"
    row["end_time"] = "2026-12-30T12:00:00.123456790Z"

    span = load_monocle_trace(_write(tmp_path, [row]))[0].spans[0]

    assert span.end_ns - span.start_ns == 1


def test_groups_interleaved_spans_by_trace(tmp_path: Path) -> None:
    first = _span(name="first")
    second = _span(trace_id="b" * 32, name="other")
    third = _span(TOOL_ID, parent_id=ROOT_ID, name="child")

    traces = load_monocle_trace(_write(tmp_path, [first, second, third]))

    assert [trace.trace_id for trace in traces] == ["a" * 32, "b" * 32]
    assert [span.name for span in traces[0].spans] == ["first", "child"]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda row: row.update(end_time="2026-12-30T11:59:59Z"), "ends before"),
        (lambda row: row.update(start_time="2026-12-30T12:00:00"), "timezone"),
        (lambda row: row["context"].update(span_id="not-an-id"), "span_id must be"),
        (
            lambda row: row.update(status={"status_code": "BROKEN"}),
            "unsupported Monocle span status",
        ),
    ],
)
def test_rejects_invalid_span_data(tmp_path: Path, mutate, message: str) -> None:
    row = _span()
    mutate(row)

    with pytest.raises(InputError, match=message):
        load_monocle_trace(_write(tmp_path, [row]))


def test_rejects_duplicate_span_identity(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="duplicate Monocle span_id"):
        load_monocle_trace(_write(tmp_path, [_span(), _span()]))


def test_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.json"
    path.write_text('[{"name":"first","name":"second"}]', encoding="utf-8")

    with pytest.raises(InputError, match="duplicate JSON key"):
        load_monocle_trace(path)


def test_rejects_conflicting_case_ids_in_one_trace(tmp_path: Path) -> None:
    root = _span()
    child = _span(TOOL_ID, parent_id=ROOT_ID)
    child["attributes"]["tracebench.case_id"] = "case-2"

    with pytest.raises(InputError, match="conflicting case IDs"):
        load_monocle_trace(_write(tmp_path, [root, child]))


def test_rejects_input_over_the_shared_size_limit(tmp_path: Path, monkeypatch) -> None:
    from tracebench import monocle_trace

    path = _write(tmp_path, [_span()])
    monkeypatch.setattr(monocle_trace, "MAX_INPUT_BYTES", 1)

    with pytest.raises(InputError, match="input limit"):
        load_monocle_trace(path)
