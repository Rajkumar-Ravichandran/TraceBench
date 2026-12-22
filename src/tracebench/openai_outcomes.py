"""Summarize saved OpenAI Agents API outcome-evaluation events offline."""

from __future__ import annotations

import json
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
EVENT_TYPES = {COMPLETED, FAILED, INTERRUPTED}
VERDICTS = {"pass", "needs_revision"}


def _read_events(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise InputError(
                "OpenAI outcome input must be a regular file, not a symlink"
            )
        if source.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"OpenAI outcome input exceeds the {MAX_INPUT_BYTES}-byte limit"
            )
        text = source.read_text(encoding="utf-8")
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
    """Summarize completed, failed, and interrupted outcome checks without feedback text."""
    raw_events = _read_events(path)
    completed: dict[tuple[str | None, str], dict[int, tuple[str, str]]] = {}
    failures: Counter[str] = Counter()
    for event in raw_events:
        event_type = event.get("type")
        if not isinstance(event_type, str):
            raise InputError("OpenAI outcome event type must be a string")
        if event_type not in EVENT_TYPES:
            continue
        if event_type in (FAILED, INTERRUPTED):
            failures[event_type.rsplit(".", 1)[-1]] += 1
            continue
        evaluation = event.get("evaluation")
        if not isinstance(evaluation, dict):
            raise InputError(
                "completed OpenAI outcome event must contain an evaluation object"
            )
        outcome_id = evaluation.get("outcome_id")
        turn_id = evaluation.get("turn_id")
        iteration = evaluation.get("iteration")
        status = evaluation.get("status")
        verdict = evaluation.get("verdict")
        if not isinstance(outcome_id, str) or not outcome_id.strip():
            raise InputError(
                "completed OpenAI outcome evaluation needs a non-empty outcome_id"
            )
        if not isinstance(turn_id, str) or not turn_id.strip():
            raise InputError(
                "completed OpenAI outcome evaluation needs a non-empty turn_id"
            )
        if type(iteration) is not int or iteration < 1:
            raise InputError(
                "completed OpenAI outcome evaluation iteration must be a positive integer"
            )
        if status != "completed":
            raise InputError(
                "completed OpenAI outcome event must have completed status"
            )
        if not isinstance(verdict, str) or verdict not in VERDICTS:
            raise InputError(
                "completed OpenAI outcome evaluation verdict is not supported"
            )
        session_id = event.get("session_id", "")
        if not isinstance(session_id, str):
            raise InputError("OpenAI outcome session_id must be a string")
        key = (session_id.strip() or None, outcome_id.strip())
        attempts = completed.setdefault(key, {})
        if iteration in attempts:
            raise InputError(
                "OpenAI outcome input has a duplicate outcome and iteration"
            )
        attempts[iteration] = (verdict, turn_id.strip())

    session_ids_by_outcome: dict[str, set[str]] = {}
    for session_id, outcome_id in completed:
        if session_id:
            session_ids_by_outcome.setdefault(outcome_id, set()).add(session_id)
    for (session_id, outcome_id), attempts in list(completed.items()):
        if session_id is not None:
            continue
        sessions = session_ids_by_outcome.get(outcome_id, set())
        if len(sessions) > 1:
            raise InputError(
                "OpenAI outcome events without session_id are ambiguous across sessions"
            )
        if not sessions:
            continue
        inferred_key = (next(iter(sessions)), outcome_id)
        target = completed.setdefault(inferred_key, {})
        if set(target).intersection(attempts):
            raise InputError(
                "OpenAI outcome input has a duplicate outcome and iteration"
            )
        target.update(attempts)
        del completed[(session_id, outcome_id)]

    outcome_rows = []
    verdict_counts: Counter[str] = Counter()
    revised_to_pass = 0
    for (session_id, outcome_id), attempts in sorted(completed.items()):
        ordered_attempts = [attempt for _, attempt in sorted(attempts.items())]
        ordered = [verdict for verdict, _ in ordered_attempts]
        verdict_counts.update(ordered)
        if (
            len(ordered) > 1
            and ordered[-1] == "pass"
            and "needs_revision" in ordered[:-1]
        ):
            revised_to_pass += 1
        row = {
            "outcome_id": outcome_id,
            "iterations": len(ordered),
            "verdicts": ordered,
            "final_verdict": ordered[-1],
            "turn_ids": [turn_id for _, turn_id in ordered_attempts],
        }
        if session_id is not None:
            row["session_id"] = session_id
        outcome_rows.append(row)

    return {
        "format": "openai-agents-outcome-evaluations",
        "evaluation_count": sum(map(len, completed.values())),
        "outcome_count": len(outcome_rows),
        "verdict_counts": dict(sorted(verdict_counts.items())),
        "outcomes_revised_to_pass": revised_to_pass,
        "failure_event_counts": dict(sorted(failures.items())),
        "outcomes": outcome_rows,
        "limits": [
            "Summarizes saved OpenAI Agents API events only; it does not call an API or rerun an agent.",
            "A provider verdict is recorded as supplied and is not independently verified by TraceBench.",
            "Evaluator feedback and task content are omitted from the report.",
            "Failed or interrupted evaluations have no verdict and are counted separately.",
        ],
    }
