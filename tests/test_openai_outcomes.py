from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.openai_outcomes import summarize_openai_outcomes


def _completed(
    iteration: object,
    verdict: str = "pass",
    *,
    outcome_id: str = "outcome-1",
    turn_id: str = "turn-1",
    feedback: str = "private evaluator feedback",
) -> dict:
    return {
        "type": "agent.session.outcome.evaluation.completed",
        "session_id": "session-1",
        "evaluation": {
            "outcome_id": outcome_id,
            "turn_id": turn_id,
            "iteration": iteration,
            "status": "completed",
            "verdict": verdict,
            "feedback": feedback,
        },
    }


def _write(path: Path, events: list[dict]) -> Path:
    path.write_text(
        "\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8"
    )
    return path


def test_groups_revisions_by_outcome_and_omits_feedback(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "events.jsonl",
        [
            {"type": "agent.session.outcome.set", "outcome_id": "outcome-1"},
            _completed(1, "needs_revision", turn_id="turn-1"),
            _completed(2, "pass", turn_id="turn-2"),
            {
                "type": "agent.session.outcome.evaluation.interrupted",
                "session_id": "session-1",
            },
        ],
    )

    report = summarize_openai_outcomes(path)

    assert report["evaluation_count"] == 2
    assert report["outcome_count"] == 1
    assert report["outcomes_revised_to_pass"] == 1
    assert report["verdict_counts"] == {"needs_revision": 1, "pass": 1}
    assert report["failure_event_counts"] == {"interrupted": 1}
    assert report["outcomes"][0]["turn_ids"] == ["turn-1", "turn-2"]
    assert "private evaluator feedback" not in json.dumps(report)


def test_cli_writes_report_without_overwriting_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events = _write(tmp_path / "events.jsonl", [_completed(1)])
    output = tmp_path / "summary.json"

    assert main(["openai-outcomes", str(events), "--json-out", str(output)]) == 0

    assert json.loads(output.read_text(encoding="utf-8"))["outcome_count"] == 1
    assert json.loads(capsys.readouterr().out)["status"] == "written"
    assert main(["openai-outcomes", str(events), "--json-out", str(events)]) == 2


@pytest.mark.parametrize(
    ("evaluation", "message"),
    [
        (
            {
                "outcome_id": "x",
                "turn_id": "t",
                "iteration": True,
                "status": "completed",
                "verdict": "pass",
            },
            "positive integer",
        ),
        (
            {
                "outcome_id": "x",
                "turn_id": "t",
                "iteration": 1,
                "status": "queued",
                "verdict": "pass",
            },
            "completed status",
        ),
        (
            {
                "outcome_id": "x",
                "turn_id": "t",
                "iteration": 1,
                "status": "completed",
                "verdict": "unknown",
            },
            "not supported",
        ),
    ],
)
def test_rejects_invalid_completed_evaluations(
    tmp_path: Path, evaluation: dict, message: str
) -> None:
    event = {
        "type": "agent.session.outcome.evaluation.completed",
        "evaluation": evaluation,
    }
    path = _write(tmp_path / "events.jsonl", [event])

    with pytest.raises(InputError, match=message):
        summarize_openai_outcomes(path)


def test_rejects_duplicate_iterations_for_one_outcome(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "events.jsonl",
        [
            _completed(1, turn_id="turn-1"),
            _completed(1, turn_id="turn-2"),
        ],
    )

    with pytest.raises(InputError, match="duplicate outcome and iteration"):
        summarize_openai_outcomes(path)


def test_groups_by_outcome_when_event_examples_omit_session_id(tmp_path: Path) -> None:
    first = _completed(1, "needs_revision", turn_id="turn-1")
    second = _completed(2, "pass", turn_id="turn-2")
    del first["session_id"]
    path = _write(tmp_path / "events.jsonl", [first, second])

    report = summarize_openai_outcomes(path)

    assert report["outcome_count"] == 1
    assert report["outcomes_revised_to_pass"] == 1
    assert report["outcomes"][0]["session_id"] == "session-1"


def test_separates_same_outcome_id_across_sessions(tmp_path: Path) -> None:
    first = _completed(1, "needs_revision", turn_id="turn-1")
    second = _completed(2, "pass", turn_id="turn-2")
    second["session_id"] = "session-2"
    path = _write(tmp_path / "events.jsonl", [first, second])

    report = summarize_openai_outcomes(path)

    assert report["outcome_count"] == 2
    assert [row["session_id"] for row in report["outcomes"]] == [
        "session-1",
        "session-2",
    ]


def test_rejects_sessionless_event_when_outcome_id_is_ambiguous(tmp_path: Path) -> None:
    sessionless = _completed(1, turn_id="turn-1")
    del sessionless["session_id"]
    first = _completed(2, turn_id="turn-2")
    second = _completed(3, turn_id="turn-3")
    second["session_id"] = "session-2"
    path = _write(tmp_path / "events.jsonl", [sessionless, first, second])

    with pytest.raises(InputError, match="ambiguous across sessions"):
        summarize_openai_outcomes(path)


def test_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    path.write_text('{"type":"ignored","type":"ignored"}\n', encoding="utf-8")

    with pytest.raises(InputError, match="duplicate JSON key"):
        summarize_openai_outcomes(path)


def test_rejects_non_string_event_types_and_verdicts(tmp_path: Path) -> None:
    bad_type = _write(tmp_path / "bad-type.jsonl", [{"type": []}])
    with pytest.raises(InputError, match="event type must be a string"):
        summarize_openai_outcomes(bad_type)

    evaluation = _completed(1)["evaluation"]
    evaluation["verdict"] = {"unexpected": "object"}
    bad_verdict = _write(
        tmp_path / "bad-verdict.jsonl",
        [
            {
                "type": "agent.session.outcome.evaluation.completed",
                "evaluation": evaluation,
            }
        ],
    )
    with pytest.raises(InputError, match="verdict is not supported"):
        summarize_openai_outcomes(bad_verdict)
