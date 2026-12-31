from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.dsh_session import load_dsh_session, looks_like_dsh_session
from tracebench.errors import InputError
from tracebench.evaluate import score
from tracebench.otel import load_trace_file

EXAMPLE = Path(__file__).parents[1] / "examples" / "deepseek-harness" / "session.jsonl"


def _write(tmp_path: Path, rows: list[dict]) -> Path:
    path = tmp_path / "session.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    return path


def _rows() -> list[dict]:
    return [
        {
            "type": "session",
            "version": 4,
            "id": "session-a",
            "createdAt": 1000,
            "isSeeded": False,
        },
        {"type": "turn/start", "seq": 0, "time": 1000, "data": {"turn": 1}},
        {
            "type": "tool/call",
            "seq": 1,
            "time": 1010,
            "data": {
                "turn": 1,
                "step": 1,
                "callId": "call-1",
                "name": "files.read",
                "arguments": "secret input",
            },
        },
        {
            "type": "tool/result",
            "seq": 2,
            "time": 1040,
            "data": {
                "turn": 1,
                "step": 1,
                "message": {
                    "id": "message-result-1",
                    "role": "user",
                    "source": {"kind": "tool", "callId": "call-1"},
                    "content": [
                        {
                            "type": "tool-result",
                            "toolCallId": "call-1",
                            "isError": True,
                            "content": [{"type": "text", "text": "secret output"}],
                        }
                    ],
                },
            },
        },
        {
            "type": "turn/end",
            "seq": 3,
            "time": 1050,
            "data": {"turn": 1, "reason": {"kind": "error"}},
        },
    ]


def test_imports_native_dsh_tool_lifecycle_without_copying_payloads() -> None:
    trace = load_dsh_session(EXAMPLE)[0]

    assert trace.source_format == "deepseek-harness-session"
    assert trace.session_id == "synthetic-session-001"
    assert trace.case_id == "synthetic-session-001"
    assert trace.event_order_complete is True
    assert trace.timing_complete is True
    tool = next(span for span in trace.spans if span.tool_name == "inventory.search")
    assert tool.status == "OK"
    assert tool.end_ns - tool.start_ns == 200_000_000
    assert tool.attributes["dsh.call_seq"] == 1
    assert tool.attributes["dsh.result_seq"] == 2
    evidence = json.dumps([span.evidence() for span in trace.spans])
    assert "private example omitted from reports" not in evidence
    assert "private result omitted from reports" not in evidence


def test_dispatches_dsh_log_and_reports_tool_failure(tmp_path: Path) -> None:
    path = _write(tmp_path, _rows())

    assert looks_like_dsh_session(path)
    trace = load_trace_file(path)[0]

    assert trace.source_format == "deepseek-harness-session"
    assert (
        next(span for span in trace.spans if span.tool_name == "files.read").status
        == "ERROR"
    )
    root = next(span for span in trace.spans if span.parent_span_id is None)
    assert root.attributes["dsh.last_turn_end_reason"] == "error"
    report = score(
        {
            "schema_version": 1,
            "id": "dsh-error",
            "cases": [
                {
                    "id": "session-a",
                    "assertions": [
                        {
                            "id": "no-errors",
                            "type": "no_tool_errors",
                        }
                    ],
                }
            ],
        },
        [trace],
    )
    assert report["cases"][0]["assertions"][0]["status"] == "fail"


def test_dispatches_compressed_dsh_suffix_without_text_decoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tracebench import dsh_session

    path = tmp_path / "session.jsonl.zstd"
    path.write_bytes(b"compressed fixture")
    payload = EXAMPLE.read_bytes()
    monkeypatch.setattr(dsh_session, "_decode_zstd", lambda _: payload)

    trace = load_trace_file(path)[0]

    assert trace.source_format == "deepseek-harness-session"
    assert trace.session_id == "synthetic-session-001"


def test_incomplete_tool_call_is_preserved_as_unknown_not_success(
    tmp_path: Path,
) -> None:
    rows = _rows()[:3]
    trace = load_dsh_session(_write(tmp_path, rows))[0]
    tool = next(span for span in trace.spans if span.tool_name)

    assert tool.status == "UNSET"
    assert tool.attributes["dsh.result_missing"] is True
    assert tool.start_ns == tool.end_ns


def test_result_without_error_flag_is_not_reported_as_success(tmp_path: Path) -> None:
    rows = _rows()
    del rows[3]["data"]["message"]["content"][0]["isError"]
    trace = load_dsh_session(_write(tmp_path, rows))[0]
    tool = next(span for span in trace.spans if span.tool_name)

    assert tool.status == "UNSET"
    assert tool.attributes["dsh.result_status_unknown"] is True
    assert tool.attributes["dsh.result_seq"] == 2


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda rows: rows[0].update(version=5), "supports version 4"),
        (lambda rows: rows[0].update(isSeeded="false"), "boolean isSeeded"),
        (lambda rows: rows[2].update(seq=3), "contiguous from zero"),
        (lambda rows: rows[2]["data"].update(callId=""), "needs callId"),
        (lambda rows: rows[2]["data"].update(arguments={}), "needs string arguments"),
        (
            lambda rows: rows[3]["data"]["message"]["content"][0].update(
                toolCallId="other"
            ),
            "conflicting call IDs",
        ),
        (lambda rows: rows[3]["data"].update(step=2), "conflicting turn/step values"),
        (
            lambda rows: rows.append(
                {"type": "plugin/custom", "seq": 4, "time": 1060, "data": {}}
            ),
            "unsupported required",
        ),
    ],
)
def test_rejects_malformed_or_ambiguous_session_evidence(
    tmp_path: Path, mutate, message: str
) -> None:
    rows = _rows()
    mutate(rows)

    with pytest.raises(InputError, match=message):
        load_dsh_session(_write(tmp_path, rows))


def test_unknown_ignorable_events_are_skipped_but_sequence_is_checked(
    tmp_path: Path,
) -> None:
    rows = _rows()
    rows.insert(
        2,
        {
            "type": "plugin/annotation",
            "seq": 1,
            "time": 1020,
            "data": {"secret": "not retained"},
            "ignorable": True,
        },
    )
    rows[3]["seq"] = 2
    rows[4]["seq"] = 3
    rows[5]["seq"] = 4
    trace = load_dsh_session(_write(tmp_path, rows))[0]

    evidence = json.dumps([span.evidence() for span in trace.spans])
    assert "not retained" not in evidence
    assert (
        next(span for span in trace.spans if span.tool_name).attributes[
            "dsh.result_seq"
        ]
        == 3
    )


def test_ordered_tools_uses_event_sequence_when_timestamps_share_a_millisecond(
    tmp_path: Path,
) -> None:
    rows = [
        {
            "type": "session",
            "version": 4,
            "id": "session-order",
            "createdAt": 1000,
            "isSeeded": False,
        },
        {
            "type": "tool/call",
            "seq": 0,
            "time": 1000,
            "data": {
                "turn": 1,
                "step": 1,
                "callId": "call-a",
                "name": "tool.a",
                "arguments": "{}",
            },
        },
        {
            "type": "tool/result",
            "seq": 1,
            "time": 1000,
            "data": {
                "turn": 1,
                "step": 1,
                "message": {
                    "id": "message-result-a",
                    "role": "user",
                    "source": {"kind": "tool", "callId": "call-a"},
                    "content": [
                        {
                            "type": "tool-result",
                            "toolCallId": "call-a",
                            "isError": False,
                            "content": [],
                        },
                    ],
                },
            },
        },
        {
            "type": "tool/call",
            "seq": 2,
            "time": 1000,
            "data": {
                "turn": 1,
                "step": 2,
                "callId": "call-b",
                "name": "tool.b",
                "arguments": "{}",
            },
        },
        {
            "type": "tool/result",
            "seq": 3,
            "time": 1000,
            "data": {
                "turn": 1,
                "step": 2,
                "message": {
                    "id": "message-result-b",
                    "role": "user",
                    "source": {"kind": "tool", "callId": "call-b"},
                    "content": [
                        {
                            "type": "tool-result",
                            "toolCallId": "call-b",
                            "isError": False,
                            "content": [],
                        },
                    ],
                },
            },
        },
    ]
    suite = {
        "schema_version": 1,
        "id": "dsh-sequence",
        "cases": [
            {
                "id": "session-order",
                "assertions": [
                    {
                        "id": "strict-order",
                        "type": "ordered_tools",
                        "tools": ["tool.a", "tool.b"],
                    }
                ],
            }
        ],
    }

    report = score(suite, load_dsh_session(_write(tmp_path, rows)))

    assert report["cases"][0]["assertions"][0]["status"] == "pass"


def test_ordered_tools_does_not_assume_an_unfinished_call_has_completed(
    tmp_path: Path,
) -> None:
    rows = [
        {
            "type": "session",
            "version": 4,
            "id": "session-open",
            "createdAt": 1000,
            "isSeeded": False,
        },
        {
            "type": "tool/call",
            "seq": 0,
            "time": 1000,
            "data": {
                "turn": 1,
                "step": 1,
                "callId": "call-a",
                "name": "tool.a",
                "arguments": "{}",
            },
        },
        {
            "type": "tool/call",
            "seq": 1,
            "time": 1000,
            "data": {
                "turn": 1,
                "step": 2,
                "callId": "call-b",
                "name": "tool.b",
                "arguments": "{}",
            },
        },
    ]
    suite = {
        "schema_version": 1,
        "id": "dsh-open-call-order",
        "cases": [
            {
                "id": "session-open",
                "assertions": [
                    {
                        "id": "strict-order",
                        "type": "ordered_tools",
                        "tools": ["tool.a", "tool.b"],
                    }
                ],
            }
        ],
    }

    report = score(suite, load_dsh_session(_write(tmp_path, rows)))

    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"
