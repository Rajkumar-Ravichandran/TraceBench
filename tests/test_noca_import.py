"""NOCA event conversion tests use synthetic, local-only input."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.atif import load_atif_text
from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.evaluate import evaluate_file, score
from tracebench.noca_import import noca_to_atif

EXAMPLE = Path(__file__).parents[1] / "examples" / "noca-events-demo.json"
PRIVATE = "synthetic private canary"


def _events() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, raw: object, name: str = "events.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def _result(
    tmp_path: Path,
    status: object = "succeeded",
    task_id: str = "synthetic-noca-task-001",
) -> Path:
    return _write(
        tmp_path,
        {
            "command": "result",
            "task_id": task_id,
            "ok": True,
            "data": {
                "task_id": task_id,
                "status": status,
                "query": PRIVATE,
                "final": {"conclusion": PRIVATE},
            },
        },
        "result.json",
    )


def test_conversion_preserves_tool_order_timing_and_parallel_overlap_without_content() -> (
    None
):
    payload = noca_to_atif(EXAMPLE, case_id="safe-desktop-task")
    trace = load_atif_text(payload)[0]

    actions = [span for span in trace.spans if span.tool_name]
    assert [span.tool_name for span in actions] == ["browser", "computer"]
    assert trace.source_format == "atif-v2"
    assert trace.case_id == "safe-desktop-task"
    assert trace.timing_complete is True
    assert actions[0].start_ns < actions[1].start_ns < actions[0].end_ns
    assert all(span.status == "OK" for span in actions)
    assert PRIVATE not in payload
    assert "private.example.test" not in payload
    assert "synthetic-noca-task-001" not in payload


def test_cli_writes_atif_that_existing_tracebench_validation_reads(
    tmp_path: Path,
) -> None:
    output = tmp_path / "converted" / "noca.atif.jsonl"
    assert (
        main(
            [
                "noca-import",
                str(EXAMPLE),
                "--case-id",
                "safe-desktop-task",
                "--atif-out",
                str(output),
            ]
        )
        == 0
    )
    assert main(["validate", str(output)]) == 0
    assert len(load_atif_text(output.read_text(encoding="utf-8"))) == 1


def test_cli_imports_optional_task_result_status(tmp_path: Path) -> None:
    output = tmp_path / "noca-with-result.atif.jsonl"
    assert (
        main(
            [
                "noca-import",
                str(EXAMPLE),
                "--case-id",
                "safe-task-outcome",
                "--result",
                str(_result(tmp_path)),
                "--atif-out",
                str(output),
            ]
        )
        == 0
    )
    assert (
        load_atif_text(output.read_text(encoding="utf-8"))[0].trajectory_status
        == "completed"
    )


def test_noca_demo_passes_existing_deterministic_suite(tmp_path: Path) -> None:
    output = tmp_path / "noca.atif.jsonl"
    payload = noca_to_atif(EXAMPLE, case_id="computer-use-demo")
    output.write_text(payload, encoding="utf-8")
    trace = load_atif_text(payload)[0]
    assert trace.atif_final_input_tokens == 350
    assert trace.atif_final_output_tokens == 35
    assert PRIVATE not in payload
    report = evaluate_file(
        Path(__file__).parents[1] / "examples" / "noca-demo-suite.json",
        output,
    )
    assert report["summary"]["status"] == "pass"
    assert report["summary"]["passed"] == 4


def test_incomplete_model_response_usage_does_not_emit_partial_totals(
    tmp_path: Path,
) -> None:
    raw = _events()
    raw["data"]["events"][0]["data"].pop("usage")

    trace = load_atif_text(
        noca_to_atif(_write(tmp_path, raw), case_id="partial-usage")
    )[0]

    assert trace.atif_final_input_tokens is None
    assert trace.atif_final_output_tokens is None


def test_failed_tool_event_becomes_atif_error_without_copying_error_text(
    tmp_path: Path,
) -> None:
    raw = _events()
    terminal = raw["data"]["events"][3]["data"]
    terminal["event"] = "tool_error"
    terminal["error"] = "synthetic private canary"
    trace = load_atif_text(noca_to_atif(_write(tmp_path, raw), case_id="failed-task"))[
        0
    ]
    tool = next(span for span in trace.spans if span.tool_name == "computer")

    assert tool.status == "ERROR"
    assert "synthetic private canary" not in json.dumps(tool.evidence())


def test_tool_validation_error_is_recorded_as_failed_attempt_without_timing(
    tmp_path: Path,
) -> None:
    raw = {
        "events": [
            {
                "seq": 1,
                "kind": "audit",
                "data": {
                    "event": "tool_validation_error",
                    "timestamp": "2026-12-20T12:00:00Z",
                    "call_id": "rejected-call",
                    "tool": "terminal",
                    "error": "synthetic private canary",
                },
            }
        ]
    }
    trace = load_atif_text(
        noca_to_atif(_write(tmp_path, raw), case_id="rejected-tool")
    )[0]
    tool = next(span for span in trace.spans if span.tool_name)
    assert tool.status == "ERROR"
    assert trace.timing_complete is False
    assert "synthetic private canary" not in json.dumps(tool.evidence())


def test_accepts_raw_agent_events_shape(tmp_path: Path) -> None:
    raw = _events()["data"]
    trace = load_atif_text(noca_to_atif(_write(tmp_path, raw), case_id="raw-events"))[0]
    assert len([span for span in trace.spans if span.tool_name]) == 2


@pytest.mark.parametrize(
    ("noca_status", "atif_status"),
    [("succeeded", "completed"), ("failed", "failed"), ("stopped", "cancelled")],
)
def test_optional_task_result_adds_only_mapped_terminal_status(
    tmp_path: Path, noca_status: str, atif_status: str
) -> None:
    payload = noca_to_atif(
        EXAMPLE,
        case_id="safe-task-outcome",
        result_path=_result(tmp_path, noca_status),
    )
    trace = load_atif_text(payload)[0]

    assert trace.trajectory_status == atif_status
    assert PRIVATE not in payload
    assert "synthetic-noca-task-001" not in payload
    if atif_status == "completed":
        report = score(
            {
                "schema_version": 1,
                "id": "noca-result-status",
                "cases": [
                    {
                        "id": "safe-task-outcome",
                        "assertions": [
                            {"type": "atif_trajectory_status", "equals": "completed"}
                        ],
                    }
                ],
            },
            [trace],
        )
        assert report["summary"]["status"] == "pass"


def test_optional_task_result_keeps_status_absent_without_result_file() -> None:
    trace = load_atif_text(noca_to_atif(EXAMPLE, case_id="status-not-inferred"))[0]
    assert trace.trajectory_status is None


@pytest.mark.parametrize("status", ["running", "paused", "interrupted", None, [], {}])
def test_rejects_nonterminal_or_invalid_task_result_status(
    tmp_path: Path, status: object
) -> None:
    with pytest.raises(InputError, match="status must be terminal"):
        noca_to_atif(
            EXAMPLE,
            case_id="nonterminal-task",
            result_path=_result(tmp_path, status),
        )


def test_rejects_task_result_for_another_event_export(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="does not match the event export"):
        noca_to_atif(
            EXAMPLE,
            case_id="different-task",
            result_path=_result(tmp_path, task_id="other-task"),
        )


def test_rejects_task_result_with_mismatched_envelope_and_data_ids(
    tmp_path: Path,
) -> None:
    result = {
        "command": "result",
        "task_id": "outer-task",
        "ok": True,
        "data": {"task_id": "inner-task", "status": "succeeded"},
    }
    with pytest.raises(InputError, match="does not match its envelope"):
        noca_to_atif(
            EXAMPLE,
            case_id="envelope-mismatch",
            result_path=_write(tmp_path, result, "mismatch.json"),
        )


def test_rejects_task_id_mismatch(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="does not match"):
        noca_to_atif(EXAMPLE, case_id="case-a", task_id="another-task")


def test_rejects_case_id_that_repeats_source_task_id() -> None:
    for case_id in (
        "synthetic-noca-task-001",
        "SYNTHETIC-NOCA-TASK-001",
        "demo-synthetic-noca-task-001-retry",
    ):
        with pytest.raises(InputError, match="must not contain the NOCA task_id"):
            noca_to_atif(EXAMPLE, case_id=case_id)


def test_rejects_case_id_that_is_not_a_safe_label() -> None:
    with pytest.raises(InputError, match="safe label"):
        noca_to_atif(EXAMPLE, case_id="person@example.test")


def test_rejects_failed_cli_envelope(tmp_path: Path) -> None:
    raw = _events()
    raw["ok"] = False
    with pytest.raises(InputError, match="command failed"):
        noca_to_atif(_write(tmp_path, raw), case_id="failed-export")


@pytest.mark.parametrize(
    "mutation, message",
    [
        ("sequence", "positive, unique, and ascending"),
        ("missing_completion", "without a completion event"),
        ("unmatched_completion", "has no start"),
        ("changed_tool", "name changed"),
        ("validation_conflict", "both a validation failure and a completion"),
        ("bad_time", "RFC 3339"),
        ("reverse_time", "ends before it starts"),
        ("no_tools", "no supported tool audit events"),
    ],
)
def test_rejects_incomplete_or_ambiguous_event_logs(
    tmp_path: Path,
    mutation: str,
    message: str,
) -> None:
    raw = _events()
    events = raw["data"]["events"]
    if mutation == "sequence":
        events[1]["seq"] = events[0]["seq"]
    elif mutation == "missing_completion":
        del events[3]
    elif mutation == "unmatched_completion":
        events[3]["data"]["call_id"] = "unknown-call"
    elif mutation == "changed_tool":
        events[3]["data"]["tool"] = "shell"
    elif mutation == "validation_conflict":
        events[1]["data"]["event"] = "tool_validation_error"
    elif mutation == "bad_time":
        events[1]["data"]["timestamp"] = "2026-12-20 12:00:00"
    elif mutation == "reverse_time":
        events[3]["data"]["timestamp"] = "2026-12-20T11:00:00Z"
    elif mutation == "no_tools":
        raw["data"]["events"] = [
            {"seq": 1, "kind": "progress", "data": {"status": "succeeded"}}
        ]

    with pytest.raises(InputError, match=message):
        noca_to_atif(_write(tmp_path, raw), case_id="invalid-case")


def test_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    source = tmp_path / "duplicate.json"
    source.write_text('{"events":[],"events":[]}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate JSON key"):
        noca_to_atif(source, case_id="duplicate-case")


def test_rejects_symlink_input(tmp_path: Path) -> None:
    link = tmp_path / "events-link.json"
    link.symlink_to(EXAMPLE)
    with pytest.raises(InputError, match="regular file, not a symlink"):
        noca_to_atif(link, case_id="symlink-case")
