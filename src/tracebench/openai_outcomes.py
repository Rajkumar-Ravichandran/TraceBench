"""Summarize saved OpenAI Agents API outcome-evaluation events offline."""

from __future__ import annotations

import json
import os
import stat
from collections import Counter
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES

COMPLETED = "agent.session.outcome.evaluation.completed"
FAILED = "agent.session.outcome.evaluation.failed"
INTERRUPTED = "agent.session.outcome.evaluation.interrupted"
EVENT_STATUSES = {
    COMPLETED: "completed",
    FAILED: "failed",
    INTERRUPTED: "interrupted",
}
VERDICTS = {"pass", "needs_revision"}


def _read_events(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        path_info = source.lstat()
        if not stat.S_ISREG(path_info.st_mode):
            raise InputError("OpenAI outcome input must be a regular file")
        descriptor = os.open(source, flags)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or (info.st_dev, info.st_ino) != (path_info.st_dev, path_info.st_ino)
            ):
                raise InputError("OpenAI outcome input changed during open")
            if info.st_size > MAX_INPUT_BYTES:
                raise InputError(
                    f"OpenAI outcome input exceeds the {MAX_INPUT_BYTES}-byte limit"
                )
            raw = stream.read(MAX_INPUT_BYTES + 1)
            if len(raw) > MAX_INPUT_BYTES:
                raise InputError(
                    f"OpenAI outcome input exceeds the {MAX_INPUT_BYTES}-byte limit"
                )
        text = raw.decode("utf-8")
    except InputError:
        raise
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read OpenAI outcome input: {source}") from exc
    events: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            check_json_nesting(line)
            event = json.loads(
                line,
                object_pairs_hook=reject_duplicate_keys,
                parse_constant=lambda value: (_ for _ in ()).throw(
                    InputError(f"invalid JSON numeric constant: {value}")
                ),
            )
        except DuplicateJSONKeyError as exc:
            raise InputError(f"line {line_number} contains {exc}") from exc
        except JSONNestingError as exc:
            raise InputError(f"line {line_number} contains {exc}") from exc
        except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise InputError(f"line {line_number} is not valid UTF-8 JSON") from exc
        if not isinstance(event, dict):
            raise InputError(f"line {line_number} must contain a JSON object")
        events.append(event)
    return events


def summarize_openai_outcomes(path: str | Path) -> dict[str, Any]:
    """Summarize terminal outcome checks without feedback or task text."""
    raw_events = _read_events(path)
    attempts_by_outcome: dict[tuple[str | None, str], dict[int, dict[str, Any]]] = {}
    event_counts: Counter[str] = Counter()
    for event in raw_events:
        event_type = event.get("type")
        if not isinstance(event_type, str):
            raise InputError("OpenAI outcome event type must be a string")
        expected_status = EVENT_STATUSES.get(event_type)
        if expected_status is None:
            continue
        evaluation = event.get("evaluation")
        if not isinstance(evaluation, dict):
            raise InputError(
                "OpenAI outcome evaluation event must contain an evaluation object"
            )
        event_status = event_type.rsplit(".", 1)[-1]
        event_counts[event_status] += 1
        outcome_id = evaluation.get("outcome_id")
        evaluation_turn_id = evaluation.get("turn_id")
        event_turn_id = event.get("turn_id")
        if evaluation_turn_id and event_turn_id and evaluation_turn_id != event_turn_id:
            raise InputError("OpenAI outcome event and evaluation turn_id do not match")
        turn_id = evaluation_turn_id or event_turn_id
        iteration = evaluation.get("iteration")
        status = evaluation.get("status")
        verdict = evaluation.get("verdict")
        if not isinstance(outcome_id, str) or not outcome_id.strip():
            raise InputError("OpenAI outcome evaluation needs a non-empty outcome_id")
        if not isinstance(turn_id, str) or not turn_id.strip():
            raise InputError("OpenAI outcome evaluation needs a non-empty turn_id")
        if type(iteration) is not int or iteration < 0:
            raise InputError(
                "OpenAI outcome evaluation iteration must be a non-negative integer"
            )
        if status != expected_status:
            raise InputError("OpenAI outcome event and evaluation status do not match")
        if status == "completed" and (
            not isinstance(verdict, str) or verdict not in VERDICTS
        ):
            raise InputError(
                "completed OpenAI outcome evaluation verdict is not supported"
            )
        if verdict is not None and (
            not isinstance(verdict, str) or verdict not in VERDICTS
        ):
            raise InputError("OpenAI outcome evaluation verdict is not supported")
        evaluation_session_id = evaluation.get("session_id")
        event_session_id = event.get("session_id")
        if evaluation_session_id is not None and not isinstance(
            evaluation_session_id, str
        ):
            raise InputError("OpenAI outcome evaluation session_id must be a string")
        if event_session_id is not None and not isinstance(event_session_id, str):
            raise InputError("OpenAI outcome session_id must be a string")
        if (
            evaluation_session_id
            and event_session_id
            and evaluation_session_id.strip() != event_session_id.strip()
        ):
            raise InputError(
                "OpenAI outcome event and evaluation session_id do not match"
            )
        session_id = evaluation_session_id or event_session_id
        session_id = session_id.strip() if isinstance(session_id, str) else None
        key = (session_id or None, outcome_id.strip())
        attempts = attempts_by_outcome.setdefault(key, {})
        if iteration in attempts:
            raise InputError(
                "OpenAI outcome input has a duplicate outcome and iteration"
            )
        attempts[iteration] = {
            "iteration": iteration,
            "turn_id": turn_id.strip(),
            "status": status,
            "verdict": verdict,
        }

    outcome_rows = []
    verdict_counts: Counter[str] = Counter()
    revised_to_pass = 0
    incomplete_outcome_count = 0
    for (session_id, outcome_id), attempts in sorted(
        attempts_by_outcome.items(), key=lambda item: (item[0][0] or "", item[0][1])
    ):
        ordered = [attempt for _, attempt in sorted(attempts.items())]
        ordered_verdicts = [
            attempt["verdict"] for attempt in ordered if attempt["verdict"] is not None
        ]
        verdict_counts.update(ordered_verdicts)
        final_attempt = ordered[-1]
        if final_attempt["status"] != "completed":
            incomplete_outcome_count += 1
        if (
            final_attempt["status"] == "completed"
            and final_attempt["verdict"] == "pass"
            and "needs_revision" in ordered_verdicts[:-1]
        ):
            revised_to_pass += 1
        row = {
            "outcome_id": outcome_id,
            "iterations": len(ordered),
            "attempts": ordered,
            "final_status": final_attempt["status"],
            "final_verdict": final_attempt["verdict"],
        }
        if session_id is not None:
            row["session_id"] = session_id
        outcome_rows.append(row)

    return {
        "format": "openai-agents-outcome-evaluations",
        "evaluation_count": sum(map(len, attempts_by_outcome.values())),
        "outcome_count": len(outcome_rows),
        "incomplete_outcome_count": incomplete_outcome_count,
        "verdict_counts": dict(sorted(verdict_counts.items())),
        "outcomes_revised_to_pass": revised_to_pass,
        "failure_event_counts": {
            status: count
            for status, count in sorted(event_counts.items())
            if status != "completed"
        },
        "outcomes": outcome_rows,
        "limits": [
            "Summarizes saved OpenAI Agents API events only; it does not call an API or rerun an agent.",
            "A provider verdict is recorded as supplied and is not independently verified by TraceBench.",
            "Evaluator feedback and task content are omitted from the report.",
            "Failed or interrupted evaluations have no verdict and are counted separately.",
        ],
    }
