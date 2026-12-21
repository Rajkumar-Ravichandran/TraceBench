"""Reader for saved AG-UI 1.0 event streams.

AG-UI carries event order, not a common wall-clock duration contract. This
adapter keeps order in attributes and leaves span timestamps at zero.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES, Span, Trace


def _read_events(path: Path) -> list[dict[str, Any]]:
    try:
        if path.is_symlink() or not path.is_file():
            raise InputError("AG-UI input must be a regular file, not a symlink")
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(f"AG-UI file exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputError(f"cannot read AG-UI file: {path}") from exc
    except UnicodeError as exc:
        raise InputError("AG-UI file is not valid UTF-8") from exc
    if len(text.encode("utf-8")) > MAX_INPUT_BYTES:
        raise InputError(f"AG-UI file exceeds the {MAX_INPUT_BYTES}-byte input limit")

    def decode(line: str, label: str) -> Any:
        try:
            check_json_nesting(line)
            return json.loads(line, object_pairs_hook=reject_duplicate_keys)
        except JSONNestingError as exc:
            raise InputError(f"AG-UI {label} contains {exc}") from exc
        except DuplicateJSONKeyError as exc:
            raise InputError(f"AG-UI {label} contains {exc}") from exc
        except (json.JSONDecodeError, RecursionError) as exc:
            raise InputError(f"invalid JSON in AG-UI {label}") from exc

    stripped = text.strip()
    if stripped.startswith("["):
        events = decode(stripped, "event array")
        if not isinstance(events, list):
            raise InputError("AG-UI event input must contain an array")
    else:
        events = []
        for number, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line or line.startswith((":", "event:", "id:", "retry:")):
                continue
            if line.startswith("data:"):
                line = line[5:].strip()
                if line == "[DONE]":
                    continue
            events.append(decode(line, f"line {number}"))
    if not events:
        raise InputError("AG-UI file must contain at least one event")
    if any(not isinstance(event, dict) for event in events):
        raise InputError("each AG-UI event must be a JSON object")
    return events


def _event_type(event: dict[str, Any]) -> str:
    value = event.get("type")
    if not isinstance(value, str) or not value:
        raise InputError("AG-UI event needs a non-empty type")
    return value.upper()


def _required_string(event: dict[str, Any], key: str, kind: str) -> str:
    value = event.get(key)
    if not isinstance(value, str) or not value:
        raise InputError(f"AG-UI {kind} event needs a non-empty {key}")
    return value


def _run_finished_status(event: dict[str, Any]) -> str:
    """Read the AG-UI 1.0 RunFinished outcome without treating stops as success."""
    if "outcome" not in event:
        return "completed"
    outcome = event["outcome"]
    if not isinstance(outcome, dict):
        raise InputError("AG-UI RUN_FINISHED outcome must be an object")
    outcome_type = outcome.get("type")
    if outcome_type == "success":
        if set(outcome) - {"type", "pendingToolCallIds"}:
            raise InputError("AG-UI success outcome contains unsupported fields")
        if "pendingToolCallIds" in outcome:
            pending = outcome["pendingToolCallIds"]
            if not isinstance(pending, list) or any(
                not isinstance(call_id, str) for call_id in pending
            ):
                raise InputError(
                    "AG-UI success outcome pendingToolCallIds must be an array of strings"
                )
        return "completed"
    if outcome_type == "cancelled":
        if set(outcome) != {"type"}:
            raise InputError("AG-UI cancelled outcome contains unsupported fields")
        return "cancelled"
    if outcome_type == "interrupt":
        if set(outcome) - {"type", "interrupts"}:
            raise InputError("AG-UI interrupt outcome contains unsupported fields")
        interrupts = outcome.get("interrupts")
        if not isinstance(interrupts, list) or not interrupts:
            raise InputError("AG-UI interrupt outcome needs a non-empty interrupts array")
        allowed_interrupt_fields = {
            "subagentRunId",
            "id",
            "reason",
            "message",
            "toolCallId",
            "responseSchema",
            "expiresAt",
            "metadata",
        }
        for index, interrupt in enumerate(interrupts, start=1):
            where = f"AG-UI interrupt {index}"
            if not isinstance(interrupt, dict):
                raise InputError(f"{where} must be an object")
            if set(interrupt) - allowed_interrupt_fields:
                raise InputError(f"{where} contains unsupported fields")
            for field in ("id", "reason"):
                if not isinstance(interrupt.get(field), str):
                    raise InputError(f"{where} needs a string {field}")
            for field in ("subagentRunId", "message", "toolCallId", "expiresAt"):
                if field in interrupt and not isinstance(interrupt[field], str):
                    raise InputError(f"{where} {field} must be a string")
            for field in ("responseSchema", "metadata"):
                if field in interrupt and not isinstance(interrupt[field], dict):
                    raise InputError(f"{where} {field} must be an object")
        return "interrupted"
    raise InputError("AG-UI RUN_FINISHED outcome type is not supported")


def _stable_id(value: str, size: int = 32) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:size]


def _arguments(raw: str) -> dict[str, Any] | str | None:
    if not raw:
        return None
    try:
        check_json_nesting(raw)
        value = json.loads(
            raw,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda constant: (_ for _ in ()).throw(ValueError(constant)),
        )
    except (
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        JSONNestingError,
        ValueError,
        RecursionError,
    ):
        return raw
    if isinstance(value, dict):
        return value
    return raw


def _trace(events: list[dict[str, Any]], run_id: str, thread_id: str | None) -> Trace:
    trace_id = _stable_id(f"ag-ui\0{run_id}")
    spans: list[Span] = []
    calls: dict[str, dict[str, Any]] = {}
    messages: dict[str, dict[str, Any]] = {}
    completed_messages: list[tuple[int, str]] = []
    order_complete = True
    terminal_type = ""
    terminal_status: str | None = None
    last_chunk_call_id: str | None = None

    for position, event in enumerate(events):
        kind = _event_type(event)
        if last_chunk_call_id is not None and kind != "TOOL_CALL_CHUNK":
            calls[last_chunk_call_id]["end"] = position
            last_chunk_call_id = None
        if kind == "TOOL_CALL_CHUNK":
            call_id = event.get("toolCallId")
            if call_id is None:
                call_id = last_chunk_call_id
            if not isinstance(call_id, str) or not call_id:
                raise InputError("AG-UI TOOL_CALL_CHUNK needs toolCallId on its first chunk")
            if last_chunk_call_id is not None and call_id != last_chunk_call_id:
                calls[last_chunk_call_id]["end"] = position
                last_chunk_call_id = None
            call = calls.get(call_id)
            name = event.get("toolCallName")
            if call is None:
                if not isinstance(name, str) or not name:
                    raise InputError("AG-UI TOOL_CALL_CHUNK needs toolCallName on its first chunk")
                calls[call_id] = {
                    "name": name, "start": position, "end": None,
                    "args": [], "result": None, "result_seen": False,
                }
                call = calls[call_id]
            elif call["end"] is not None:
                raise InputError(f"AG-UI tool call {call_id!r} has duplicate start events")
            elif name is not None and name != call["name"]:
                raise InputError(f"AG-UI tool call {call_id!r} changes toolCallName")
            delta = event.get("delta")
            if delta is not None and not isinstance(delta, str):
                raise InputError("AG-UI TOOL_CALL_CHUNK delta must be a string")
            if delta:
                call["args"].append(delta)
            last_chunk_call_id = call_id
        elif kind == "TOOL_CALL_START":
            call_id = _required_string(event, "toolCallId", kind)
            name = _required_string(event, "toolCallName", kind)
            if call_id in calls:
                raise InputError(f"AG-UI tool call {call_id!r} has duplicate start events")
            calls[call_id] = {
                "name": name, "start": position, "end": None,
                "args": [], "result": None, "result_seen": False,
            }
        elif kind == "TOOL_CALL_ARGS":
            call_id = _required_string(event, "toolCallId", kind)
            call = calls.get(call_id)
            delta = event.get("delta")
            if call is None or call["end"] is not None or not isinstance(delta, str):
                raise InputError(
                    f"AG-UI {kind} event has an unknown or closed toolCallId, or invalid delta"
                )
            call["args"].append(delta)
        elif kind == "TOOL_CALL_END":
            call_id = _required_string(event, "toolCallId", kind)
            call = calls.get(call_id)
            if call is None or call["end"] is not None:
                raise InputError(f"AG-UI {kind} event has an unknown or closed toolCallId")
            call["end"] = position
        elif kind == "TOOL_CALL_RESULT":
            call_id = _required_string(event, "toolCallId", kind)
            call = calls.get(call_id)
            if call is None:
                raise InputError(f"AG-UI tool result has unknown toolCallId {call_id!r}")
            if call["end"] is None:
                raise InputError(f"AG-UI tool result for {call_id!r} appears before ToolCallEnd")
            if call["result_seen"]:
                raise InputError(f"AG-UI tool call {call_id!r} has duplicate results")
            call["result"] = event.get("content")
            call["result_seen"] = True
        elif kind == "TEXT_MESSAGE_START":
            message_id = _required_string(event, "messageId", kind)
            role = event.get("role")
            if not isinstance(role, str):
                raise InputError("AG-UI text message start needs a role")
            if message_id in messages:
                raise InputError(f"AG-UI message {message_id!r} has duplicate start events")
            messages[message_id] = {"role": role, "start": position, "parts": [], "end": None}
        elif kind == "TEXT_MESSAGE_CONTENT":
            message_id = _required_string(event, "messageId", kind)
            message = messages.get(message_id)
            delta = event.get("delta")
            if message is None or message["end"] is not None or not isinstance(delta, str):
                raise InputError(
                    f"AG-UI {kind} event has an unknown or closed messageId, or invalid delta"
                )
            message["parts"].append(delta)
        elif kind == "TEXT_MESSAGE_END":
            message_id = _required_string(event, "messageId", kind)
            message = messages.get(message_id)
            if message is None or message["end"] is not None:
                raise InputError(f"AG-UI {kind} event has an unknown or closed messageId")
            message["end"] = position
            if message["role"].casefold() == "assistant":
                completed_messages.append((position, "".join(message["parts"])))
        elif kind in {"RUN_FINISHED", "RUN_ERROR", "RUN_CANCELLED"}:
            if terminal_type:
                raise InputError("AG-UI run has more than one terminal event")
            terminal_type = kind
            terminal_status = (
                _run_finished_status(event)
                if kind == "RUN_FINISHED"
                else {"RUN_ERROR": "error", "RUN_CANCELLED": "cancelled"}[kind]
            )

    for call_id, call in calls.items():
        end = call["end"]
        if end is None:
            order_complete = False
        attributes: dict[str, Any] = {
            "tool.name": call["name"],
            "tracebench.agui.tool_call_id": call_id,
            "tracebench.agui.event_order_start": call["start"],
        }
        if end is not None:
            attributes["tracebench.agui.event_order_end"] = end
        arguments = _arguments("".join(call["args"]))
        if arguments is not None:
            attributes["tool.arguments"] = arguments
        if call["result"] is not None:
            attributes["tool.result"] = call["result"]
        spans.append(
            Span(
                trace_id,
                _stable_id(f"{run_id}\0tool\0{call_id}", 16),
                None,
                call["name"],
                0,
                0,
                "UNSET",
                attributes,
            )
        )

    for message_id, message in messages.items():
        if message["end"] is None:
            order_complete = False
    if not terminal_type:
        order_complete = False

    if terminal_status == "completed" and completed_messages:
        final_position, final_text = max(completed_messages, key=lambda item: item[0])
        spans.append(
            Span(
                trace_id,
                _stable_id(f"{run_id}\0final", 16),
                None,
                "agui.final_response",
                0,
                0,
                "UNSET",
                {
                    "final_response": final_text,
                    "tracebench.agui.event_order_end": final_position,
                },
            )
        )

    return Trace(
        trace_id=trace_id,
        spans=tuple(spans),
        case_id=run_id,
        timing_complete=False,
        source_format="ag-ui-v1",
        session_id=thread_id,
        trajectory_id=run_id,
        trajectory_status=terminal_status,
        event_order_complete=order_complete,
    )


def load_agui(path: str | Path) -> list[Trace]:
    """Read one or more saved AG-UI 1.0 runs from JSON, JSONL, or SSE data lines."""
    events = _read_events(Path(path))
    runs: list[tuple[str, str | None, list[dict[str, Any]]]] = []
    current: list[dict[str, Any]] | None = None
    current_id: str | None = None
    thread_id: str | None = None
    seen_run_ids: set[str] = set()
    for event in events:
        kind = _event_type(event)
        if kind == "RUN_STARTED":
            if current is not None:
                raise InputError("AG-UI run started before the prior run ended")
            current_id = _required_string(event, "runId", kind)
            if current_id in seen_run_ids:
                raise InputError(f"AG-UI runId {current_id!r} is duplicated")
            seen_run_ids.add(current_id)
            thread = event.get("threadId")
            if thread is not None and (not isinstance(thread, str) or not thread):
                raise InputError("AG-UI RUN_STARTED threadId must be a non-empty string")
            thread_id = thread
            current = [event]
            continue
        if current is None or current_id is None:
            raise InputError("AG-UI event appears outside a RUN_STARTED and terminal event pair")
        current.append(event)
        if kind in {"RUN_FINISHED", "RUN_ERROR", "RUN_CANCELLED"}:
            terminal_run_id = _required_string(event, "runId", kind)
            if terminal_run_id != current_id:
                raise InputError("AG-UI terminal event runId does not match RUN_STARTED")
            runs.append((current_id, thread_id, current))
            current = None
            current_id = None
            thread_id = None
    if current is not None:
        # Preserve partial runs as traces, but do not claim event-order completeness.
        runs.append((current_id or "incomplete", thread_id, current))
    if not runs:
        raise InputError("AG-UI file contains no runs")
    return [_trace(run_events, run_id, run_thread) for run_id, run_thread, run_events in runs]
