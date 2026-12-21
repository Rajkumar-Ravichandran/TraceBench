"""AG-UI event adapter tests use synthetic local event streams."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.cli import main
from tracebench.evaluate import score
from tracebench.otel import load_trace_file


def _run(*events: dict) -> list[dict]:
    return [{"type": "RUN_STARTED", "threadId": "thread-1", "runId": "run-1"}, *events]


def _tool(call_id: str, name: str, args: list[str]) -> list[dict]:
    return [
        {"type": "TOOL_CALL_START", "toolCallId": call_id, "toolCallName": name},
        *({"type": "TOOL_CALL_ARGS", "toolCallId": call_id, "delta": part} for part in args),
        {"type": "TOOL_CALL_END", "toolCallId": call_id},
        {"type": "TOOL_CALL_RESULT", "toolCallId": call_id, "messageId": f"result-{call_id}", "content": f"result {name}"},
    ]


def _assistant(text: str) -> list[dict]:
    return [
        {"type": "TEXT_MESSAGE_START", "messageId": "answer-1", "role": "assistant"},
        {"type": "TEXT_MESSAGE_CONTENT", "messageId": "answer-1", "delta": text},
        {"type": "TEXT_MESSAGE_END", "messageId": "answer-1"},
        {"type": "RUN_FINISHED", "threadId": "thread-1", "runId": "run-1"},
    ]


def _write_events(tmp_path: Path, events: list[dict], *, suffix: str = ".json") -> Path:
    path = tmp_path / f"events{suffix}"
    path.write_text(json.dumps(events), encoding="utf-8")
    return path


def test_loads_tool_arguments_results_final_text_and_event_order(tmp_path: Path) -> None:
    events = _run(
        *_tool("lookup-1", "lookup_customer", ['{"customer":', '"C-7"}']),
        *_tool("send-1", "send_notice", ['{"approved":true}']),
        *_assistant("Sent after lookup."),
    )
    trace = load_trace_file(_write_events(tmp_path, events))[0]

    assert trace.source_format == "ag-ui-v1"
    assert trace.timing_complete is False
    assert trace.event_order_complete is True
    assert trace.trajectory_status == "completed"
    lookup = next(span for span in trace.spans if span.tool_name == "lookup_customer")
    assert lookup.attributes["tool.arguments"] == {"customer": "C-7"}
    assert lookup.attributes["tool.result"] == "result lookup_customer"

    report = score({"schema_version": 1, "id": "agui-order", "cases": [{
        "id": "run-1", "assertions": [
            {"type": "ordered_tools", "tools": ["lookup_customer", "send_notice"]},
            {"type": "final_contains", "text": "Sent after lookup"},
            {"type": "max_latency_ms", "limit": 100},
            {"type": "no_tool_errors"},
        ],
    }]}, [trace])
    assertions = report["cases"][0]["assertions"]
    assert [item["status"] for item in assertions] == ["pass", "pass", "not_evaluable", "not_evaluable"]
    assert "wall-clock" in assertions[2]["message"] or "timestamps" in assertions[2]["message"]


def test_interleaved_tool_lifecycles_do_not_pass_strict_order(tmp_path: Path) -> None:
    events = _run(
        {"type": "TOOL_CALL_START", "toolCallId": "a", "toolCallName": "first"},
        {"type": "TOOL_CALL_START", "toolCallId": "b", "toolCallName": "second"},
        {"type": "TOOL_CALL_END", "toolCallId": "a"},
        {"type": "TOOL_CALL_END", "toolCallId": "b"},
        *_assistant("Done."),
    )
    trace = load_trace_file(_write_events(tmp_path, events))[0]
    report = score({"schema_version": 1, "id": "agui-order", "cases": [{
        "id": "run-1", "assertions": [{"type": "ordered_tools", "tools": ["first", "second"]}],
    }]}, [trace])
    assertion = report["cases"][0]["assertions"][0]
    assert assertion["status"] == "not_evaluable"
    assert "boundaries" in assertion["message"]


def test_parallel_tools_before_join_uses_agui_event_order_without_inventing_time(
    tmp_path: Path,
) -> None:
    base = {
        "schema_version": 1,
        "id": "agui-parallel",
        "cases": [{"id": "run-1", "assertions": [{
            "type": "parallel_tools_before_join",
            "tools": ["worker_a", "worker_b"],
            "join_tool": "merge",
        }]}],
    }

    def evaluate(events: list[dict], assertion: dict | None = None) -> dict:
        suite = json.loads(json.dumps(base))
        if assertion is not None:
            suite["cases"][0]["assertions"][0].update(assertion)
        trace = load_trace_file(_write_events(tmp_path, _run(*events)))[0]
        return score(suite, [trace])["cases"][0]["assertions"][0]

    overlapping = [
        {"type": "TOOL_CALL_START", "toolCallId": "a", "toolCallName": "worker_a"},
        {"type": "TOOL_CALL_START", "toolCallId": "b", "toolCallName": "worker_b"},
        {"type": "TOOL_CALL_END", "toolCallId": "b"},
        {"type": "TOOL_CALL_END", "toolCallId": "a"},
        {"type": "TOOL_CALL_START", "toolCallId": "join", "toolCallName": "merge"},
        {"type": "TOOL_CALL_END", "toolCallId": "join"},
        {"type": "RUN_FINISHED", "runId": "run-1", "outcome": {"type": "success"}},
    ]
    result = evaluate(overlapping)
    assert result["status"] == "pass", result
    assert result["overlap_event_steps"] == 1
    assert result["join_delay_event_steps"] == 1
    assert "duration is unavailable" in result["message"]
    assert "overlap_ms" not in result

    sequential = [
        {"type": "TOOL_CALL_START", "toolCallId": "a", "toolCallName": "worker_a"},
        {"type": "TOOL_CALL_END", "toolCallId": "a"},
        {"type": "TOOL_CALL_START", "toolCallId": "b", "toolCallName": "worker_b"},
        {"type": "TOOL_CALL_END", "toolCallId": "b"},
        {"type": "TOOL_CALL_START", "toolCallId": "join", "toolCallName": "merge"},
        {"type": "TOOL_CALL_END", "toolCallId": "join"},
        {"type": "RUN_FINISHED", "runId": "run-1", "outcome": {"type": "success"}},
    ]
    no_overlap = evaluate(sequential)
    assert no_overlap["status"] == "fail"
    assert "did not overlap" in no_overlap["message"]

    early_join = [
        {"type": "TOOL_CALL_START", "toolCallId": "a", "toolCallName": "worker_a"},
        {"type": "TOOL_CALL_START", "toolCallId": "b", "toolCallName": "worker_b"},
        {"type": "TOOL_CALL_START", "toolCallId": "join", "toolCallName": "merge"},
        {"type": "TOOL_CALL_END", "toolCallId": "b"},
        {"type": "TOOL_CALL_END", "toolCallId": "a"},
        {"type": "TOOL_CALL_END", "toolCallId": "join"},
        {"type": "RUN_FINISHED", "runId": "run-1", "outcome": {"type": "success"}},
    ]
    join_before_workers = evaluate(early_join)
    assert join_before_workers["status"] == "fail"
    assert "before every worker" in join_before_workers["message"]

    duration_unknown = evaluate(overlapping, {"min_overlap_ms": 0.1})
    assert duration_unknown["status"] == "not_evaluable"
    assert "cannot measure a minimum duration" in duration_unknown["message"]

    incomplete = [
        {"type": "TOOL_CALL_START", "toolCallId": "a", "toolCallName": "worker_a"},
        {"type": "TOOL_CALL_START", "toolCallId": "b", "toolCallName": "worker_b"},
        {"type": "TOOL_CALL_END", "toolCallId": "b"},
        {"type": "TOOL_CALL_START", "toolCallId": "join", "toolCallName": "merge"},
        {"type": "TOOL_CALL_END", "toolCallId": "join"},
        {"type": "RUN_FINISHED", "runId": "run-1", "outcome": {"type": "success"}},
    ]
    missing_boundary = evaluate(incomplete)
    assert missing_boundary["status"] == "not_evaluable"
    assert "complete AG-UI event-order boundaries" in missing_boundary["message"]


def test_expands_agui_tool_call_chunks_without_fake_timing(tmp_path: Path) -> None:
    events = _run(
        {"type": "TOOL_CALL_CHUNK", "toolCallId": "chunk-1", "toolCallName": "lookup", "delta": '{"key":'},
        {"type": "TOOL_CALL_CHUNK", "delta": '"value"}'},
        *_assistant("Lookup complete."),
    )
    trace = load_trace_file(_write_events(tmp_path, events))[0]
    tool = next(span for span in trace.spans if span.tool_name == "lookup")
    assert tool.attributes["tool.arguments"] == {"key": "value"}
    assert (
        tool.attributes["tracebench.agui.event_order_end"]
        > tool.attributes["tracebench.agui.event_order_start"]
    )
    assert (tool.start_ns, tool.end_ns) == (0, 0)
    assert trace.event_order_complete


def test_run_error_and_incomplete_stream_do_not_create_final_response(tmp_path: Path) -> None:
    events = [
        {"type": "RUN_STARTED", "runId": "run-err"},
        {"type": "TEXT_MESSAGE_START", "messageId": "partial", "role": "assistant"},
        {"type": "TEXT_MESSAGE_CONTENT", "messageId": "partial", "delta": "partial answer"},
        {"type": "RUN_ERROR", "runId": "run-err", "message": "failed"},
    ]
    trace = load_trace_file(_write_events(tmp_path, events))[0]
    assert trace.trajectory_status == "error"
    assert trace.event_order_complete is False
    assert not any("final_response" in span.attributes for span in trace.spans)

    report = score({"schema_version": 1, "id": "agui-error", "cases": [{
        "id": "run-err", "assertions": [{"type": "final_contains", "text": "partial answer"}],
    }]}, [trace])
    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"


def test_interrupted_run_does_not_pass_as_a_final_answer(tmp_path: Path) -> None:
    events = _run(
        {"type": "TEXT_MESSAGE_START", "messageId": "partial", "role": "assistant"},
        {"type": "TEXT_MESSAGE_CONTENT", "messageId": "partial", "delta": "Approval is needed."},
        {"type": "TEXT_MESSAGE_END", "messageId": "partial"},
        {
            "type": "RUN_FINISHED",
            "runId": "run-1",
            "outcome": {
                "type": "interrupt",
                "interrupts": [{"id": "approval", "reason": "approval required"}],
            },
        },
    )
    trace = load_trace_file(_write_events(tmp_path, events))[0]

    assert trace.trajectory_status == "interrupted"
    assert trace.event_order_complete is True
    assert not any("final_response" in span.attributes for span in trace.spans)

    report = score({"schema_version": 1, "id": "agui-interrupt", "cases": [{
        "id": "run-1", "assertions": [{"type": "final_contains", "text": "Approval is needed"}],
    }]}, [trace])
    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"


def test_cancelled_run_finished_outcome_is_not_success(tmp_path: Path) -> None:
    events = _run(
        {"type": "TEXT_MESSAGE_START", "messageId": "partial", "role": "assistant"},
        {"type": "TEXT_MESSAGE_CONTENT", "messageId": "partial", "delta": "Partial response."},
        {"type": "TEXT_MESSAGE_END", "messageId": "partial"},
        {"type": "RUN_FINISHED", "runId": "run-1", "outcome": {"type": "cancelled"}},
    )
    trace = load_trace_file(_write_events(tmp_path, events))[0]

    assert trace.trajectory_status == "cancelled"
    assert not any("final_response" in span.attributes for span in trace.spans)


def test_explicit_success_outcome_keeps_final_response(tmp_path: Path) -> None:
    events = _run(
        {"type": "TEXT_MESSAGE_START", "messageId": "answer", "role": "assistant"},
        {"type": "TEXT_MESSAGE_CONTENT", "messageId": "answer", "delta": "Complete."},
        {"type": "TEXT_MESSAGE_END", "messageId": "answer"},
        {"type": "RUN_FINISHED", "runId": "run-1", "outcome": {"type": "success"}},
    )
    trace = load_trace_file(_write_events(tmp_path, events))[0]

    assert trace.trajectory_status == "completed"
    assert any(span.attributes.get("final_response") == "Complete." for span in trace.spans)


@pytest.mark.parametrize(
    "outcome",
    [None, {"type": "interrupt", "interrupts": []}, {"type": "unknown"}],
)
def test_rejects_invalid_run_finished_outcomes(tmp_path: Path, outcome: object) -> None:
    event = {"type": "RUN_FINISHED", "runId": "run-1"}
    event["outcome"] = outcome
    events = _run(event)
    with pytest.raises(InputError, match="outcome"):
        load_trace_file(_write_events(tmp_path, events))


@pytest.mark.parametrize(
    "interrupt",
    [
        None,
        {"reason": "approval required"},
        {"id": "approval", "reason": 1},
        {"id": "approval", "reason": "approval required", "message": None},
        {"id": "approval", "reason": "approval required", "responseSchema": []},
        {"id": "approval", "reason": "approval required", "metadata": None},
        {"id": "approval", "reason": "approval required", "unknown": True},
    ],
)
def test_rejects_malformed_interrupt_entries(tmp_path: Path, interrupt: object) -> None:
    outcome = {"type": "interrupt", "interrupts": [interrupt]}
    events = _run({"type": "RUN_FINISHED", "runId": "run-1", "outcome": outcome})
    with pytest.raises(InputError, match="interrupt"):
        load_trace_file(_write_events(tmp_path, events))


@pytest.mark.parametrize(
    "outcome",
    [
        {
            "type": "interrupt",
            "interrupts": [{"id": "approval", "reason": "approve"}],
            "extra": True,
        },
        {"type": "success", "pendingToolCallIds": None},
        {"type": "success", "pendingToolCallIds": ["call-1", None]},
        {"type": "success", "extra": True},
        {"type": "cancelled", "extra": True},
    ],
)
def test_rejects_malformed_run_finished_outcome_fields(
    tmp_path: Path, outcome: object
) -> None:
    events = _run({"type": "RUN_FINISHED", "runId": "run-1", "outcome": outcome})
    with pytest.raises(InputError, match="outcome"):
        load_trace_file(_write_events(tmp_path, events))


def test_accepts_valid_interrupt_metadata_and_response_schema(tmp_path: Path) -> None:
    interrupt = {
        "id": "approval",
        "reason": "approval required",
        "message": "Approve this action?",
        "toolCallId": "call-1",
        "responseSchema": {
            "type": "object",
            "properties": {"approved": {"type": "boolean"}},
        },
        "metadata": {"payload": {"scope": "read-only"}},
    }
    events = _run({
        "type": "RUN_FINISHED",
        "runId": "run-1",
        "outcome": {"type": "interrupt", "interrupts": [interrupt]},
    })
    trace = load_trace_file(_write_events(tmp_path, events))[0]

    assert trace.trajectory_status == "interrupted"


def test_groups_multiple_runs_without_mixing_events(tmp_path: Path) -> None:
    events = [
        {"type": "RUN_STARTED", "runId": "run-a"},
        {"type": "RUN_FINISHED", "runId": "run-a"},
        {"type": "RUN_STARTED", "runId": "run-b"},
        {"type": "RUN_FINISHED", "runId": "run-b"},
    ]
    traces = load_trace_file(_write_events(tmp_path, events))
    assert [trace.case_id for trace in traces] == ["run-a", "run-b"]
    assert all(trace.trajectory_status == "completed" for trace in traces)
    assert all(trace.spans == () for trace in traces)


def test_reads_sse_data_lines_and_rejects_unknown_tool_result(tmp_path: Path) -> None:
    events = _run(*_assistant("Complete."))
    path = tmp_path / "events.sse"
    path.write_text(
        "\n".join(f"event: {event['type']}\ndata: {json.dumps(event)}" for event in events),
        encoding="utf-8",
    )
    assert load_trace_file(path)[0].trajectory_status == "completed"

    invalid = _run({"type": "TOOL_CALL_RESULT", "toolCallId": "missing", "content": "x"})
    with pytest.raises(InputError, match="unknown toolCallId"):
        load_trace_file(_write_events(tmp_path, invalid, suffix=".bad.json"))


def test_validate_command_reports_agui_run_count(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _write_events(tmp_path, _run(*_assistant("Complete.")))
    assert main(["validate", str(path)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["format"] == "ag-ui-v1"
    assert payload["runs"] == 1
    assert payload["cases"] == ["run-1"]


def test_rejects_symlink_input(tmp_path: Path) -> None:
    target = _write_events(tmp_path, _run(*_assistant("Complete.")), suffix=".source.json")
    link = tmp_path / "events-link.json"
    link.symlink_to(target)
    with pytest.raises(InputError, match="regular file"):
        load_trace_file(link)
