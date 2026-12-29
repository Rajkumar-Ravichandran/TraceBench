"""Convert NVIDIA NOCA task-event exports to privacy-minimized ATIF v2."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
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

_RFC3339 = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
_CASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_TOOL_TERMINALS = {"tool_finished": False, "tool_error": True}
_MAX_ATIF_TOKEN_COUNT = 2**63 - 1


def _timestamp(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _RFC3339.fullmatch(value):
        raise InputError(f"NOCA {label} must be an RFC 3339 timestamp with a timezone")
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"NOCA {label} is not a valid timestamp") from exc
    return value


def _load_json_object(path: Path, *, label: str) -> dict[str, Any]:
    try:
        if path.is_symlink() or not path.is_file():
            raise InputError(
                f"NOCA {label} input must be a regular file, not a symlink"
            )
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"NOCA {label} input exceeds the {MAX_INPUT_BYTES}-byte input limit"
            )
        text = path.read_text(encoding="utf-8")
    except InputError:
        raise
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read NOCA {label}: {path}") from exc

    try:
        check_json_nesting(text)
        raw = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(
                InputError(f"invalid JSON numeric constant: {value}")
            ),
        )
    except JSONNestingError as exc:
        raise InputError(f"NOCA {label} input contains {exc}") from exc
    except DuplicateJSONKeyError as exc:
        raise InputError(f"NOCA {label} input contains {exc}") from exc
    except (json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"NOCA {label} is not valid JSON") from exc
    if not isinstance(raw, dict):
        raise InputError(f"NOCA {label} must be a JSON object")
    return raw


def _load_export(path: Path) -> tuple[list[dict[str, Any]], str | None]:
    raw = _load_json_object(path, label="event export")
    if "ok" in raw and raw["ok"] is not True:
        raise InputError("NOCA event export reports that the command failed")

    # The agent API returns {"events": [...]}; the CLI wraps that value in
    # {"command": "events", "task_id": "...", "data": {"events": [...]}}.
    data = raw.get("data", raw)
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise InputError("NOCA event export must contain an events array")
    task_id = raw.get("task_id")
    if task_id is not None and (not isinstance(task_id, str) or not task_id.strip()):
        raise InputError("NOCA task_id must be a non-empty string")
    return data["events"], task_id


def _load_result(path: Path) -> tuple[str, str]:
    raw = _load_json_object(path, label="task result")
    if "ok" in raw and raw["ok"] is not True:
        raise InputError("NOCA task result reports that the command failed")
    if "command" in raw and raw["command"] != "result":
        raise InputError("NOCA result envelope command must be 'result'")

    data = raw.get("data", raw)
    if not isinstance(data, dict):
        raise InputError("NOCA task result data must be an object")
    envelope_task_id = raw.get("task_id")
    result_task_id = data.get("task_id")
    for value in (envelope_task_id, result_task_id):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise InputError("NOCA task result task_id must be a non-empty string")
    if (
        envelope_task_id is not None
        and result_task_id is not None
        and envelope_task_id != result_task_id
    ):
        raise InputError("NOCA task result task_id does not match its envelope")
    task_id = result_task_id or envelope_task_id
    if task_id is None:
        raise InputError("NOCA task result must include task_id")

    status = data.get("status")
    status_map = {
        "succeeded": "completed",
        "failed": "failed",
        "stopped": "cancelled",
    }
    if not isinstance(status, str) or status not in status_map:
        raise InputError(
            "NOCA task result status must be terminal: succeeded, failed, or stopped"
        )
    return task_id, status_map[status]


def _response_token_counts(value: Any) -> tuple[int, int] | None:
    """Read complete input/output usage from one NOCA model-response event."""
    if not isinstance(value, dict):
        return None
    input_tokens = value.get("input_tokens")
    output_tokens = value.get("output_tokens")
    if (
        type(input_tokens) is not int
        or type(output_tokens) is not int
        or input_tokens < 0
        or output_tokens < 0
    ):
        return None
    return input_tokens, output_tokens


def noca_to_atif(
    path: str | Path,
    *,
    case_id: str,
    task_id: str | None = None,
    result_path: str | Path | None = None,
) -> str:
    """Convert one NOCA task event export to ATIF v2 without copying content fields.

    The output keeps tool names, event order, error state, and paired timestamps.
    It optionally keeps a mapped terminal task status and complete reported model
    token totals. It omits prompts, model response content, tool arguments and
    results, screenshots, event IDs, and task IDs.
    """
    if not isinstance(case_id, str) or not _CASE_ID.fullmatch(case_id):
        raise InputError(
            "case_id must be a safe label of 1 to 200 letters, digits, or ._:- characters"
        )
    events, envelope_task_id = _load_export(Path(path))
    if task_id is not None and (not isinstance(task_id, str) or not task_id.strip()):
        raise InputError("task_id must be a non-empty string when provided")
    if (
        task_id is not None
        and envelope_task_id is not None
        and task_id != envelope_task_id
    ):
        raise InputError("NOCA task_id does not match the event export envelope")
    source_task_id = task_id or envelope_task_id
    trajectory_status = None
    if result_path is not None:
        result_task_id, trajectory_status = _load_result(Path(result_path))
        if source_task_id is not None and source_task_id != result_task_id:
            raise InputError("NOCA task result task_id does not match the event export")
        source_task_id = source_task_id or result_task_id
    normalized_case = case_id.casefold()
    normalized_task = source_task_id.casefold() if source_task_id else ""
    if normalized_task and (
        normalized_case == normalized_task
        or (len(normalized_task) >= 4 and normalized_task in normalized_case)
    ):
        raise InputError("case_id must not contain the NOCA task_id")
    starts: dict[str, dict[str, Any]] = {}
    finished: dict[str, dict[str, Any]] = {}
    validation_failures: list[dict[str, Any]] = []
    validation_call_ids: set[str] = set()
    model_response_count = 0
    complete_usage = True
    total_input_tokens = 0
    total_output_tokens = 0
    previous_seq = 0
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict):
            raise InputError(f"NOCA event {index} must be an object")
        seq = event.get("seq")
        if type(seq) is not int or seq <= previous_seq:
            raise InputError(
                "NOCA event seq values must be positive, unique, and ascending"
            )
        previous_seq = seq
        if event.get("kind") != "audit":
            continue
        data = event.get("data")
        if not isinstance(data, dict):
            raise InputError(f"NOCA audit event {seq} data must be an object")
        name = data.get("event")
        if name == "model_response":
            model_response_count += 1
            counts = _response_token_counts(data.get("usage"))
            if counts is None:
                complete_usage = False
            else:
                total_input_tokens += counts[0]
                total_output_tokens += counts[1]
            continue
        if not isinstance(name, str) or name not in {
            "tool_started",
            "tool_validation_error",
            *_TOOL_TERMINALS,
        }:
            continue
        call_id = data.get("call_id")
        tool = data.get("tool")
        if not isinstance(call_id, str) or not call_id.strip():
            raise InputError(f"NOCA tool event {seq} needs a call_id")
        if not isinstance(tool, str) or not tool.strip():
            raise InputError(f"NOCA tool event {seq} needs a tool name")
        if name == "tool_validation_error":
            if call_id in validation_call_ids or call_id in starts:
                raise InputError(
                    f"duplicate or conflicting NOCA tool validation for call_id {call_id!r}"
                )
            validation_call_ids.add(call_id)
            validation_failures.append({"seq": seq, "tool": tool})
            continue
        if name == "tool_started":
            if call_id in validation_call_ids:
                raise InputError(
                    f"NOCA tool call_id {call_id!r} has both a validation failure and a start"
                )
            if call_id in starts:
                raise InputError(f"duplicate NOCA tool start for call_id {call_id!r}")
            starts[call_id] = {
                "seq": seq,
                "tool": tool,
                "timestamp": data.get("timestamp"),
            }
        else:
            if call_id in validation_call_ids:
                raise InputError(
                    f"NOCA tool call_id {call_id!r} has both a validation failure and a completion"
                )
            if call_id in finished:
                raise InputError(
                    f"duplicate NOCA tool completion for call_id {call_id!r}"
                )
            start = starts.get(call_id)
            if start is None:
                raise InputError(
                    f"NOCA tool completion has no start for call_id {call_id!r}"
                )
            if tool != start["tool"]:
                raise InputError(f"NOCA tool name changed during call_id {call_id!r}")
            start_time = start["timestamp"]
            end_time = data.get("timestamp")
            if start_time is not None:
                start_time = _timestamp(start_time, f"event {start['seq']} timestamp")
            if end_time is not None:
                end_time = _timestamp(end_time, f"event {seq} timestamp")
            if start_time and end_time:
                start_dt = datetime.fromisoformat(start_time)
                end_dt = datetime.fromisoformat(end_time)
                if end_dt < start_dt:
                    raise InputError(
                        f"NOCA tool call {call_id!r} ends before it starts"
                    )
            finished[call_id] = {
                "seq": seq,
                "error": _TOOL_TERMINALS[name],
                "timestamp": end_time,
            }

    if not starts and not validation_failures:
        raise InputError("NOCA export contains no supported tool audit events")
    incomplete = set(starts) - set(finished)
    if incomplete:
        raise InputError("NOCA export contains tool calls without a completion event")

    actions_with_order: list[tuple[int, dict[str, Any]]] = []
    for call_id, start in sorted(starts.items(), key=lambda item: item[1]["seq"]):
        end = finished[call_id]
        action: dict[str, Any] = {
            "action_id": f"noca-action-{start['seq']}",
            "type": "tool",
            "name": start["tool"],
            "errored": end["error"],
        }
        if start["timestamp"] is not None and end["timestamp"] is not None:
            action["start_time"] = start["timestamp"]
            action["end_time"] = end["timestamp"]
        actions_with_order.append((start["seq"], action))
    for event in validation_failures:
        actions_with_order.append(
            (
                event["seq"],
                {
                    "action_id": f"noca-action-{event['seq']}",
                    "type": "tool",
                    "name": event["tool"],
                    "errored": True,
                },
            )
        )
    actions = [action for _, action in sorted(actions_with_order)]

    # Task IDs can be predictable. Use the already-exported case label for a
    # stable session ID so the source identifier cannot be confirmed by hashing.
    session_id = "noca-" + hashlib.sha256(case_id.encode("utf-8")).hexdigest()[:16]
    records: list[dict[str, Any]] = [
        {
            "type": "meta",
            "meta": {"schema_version": "ATIF-v2.0", "document_type": "trajectories"},
        },
        {
            "type": "trajectory",
            "session_id": session_id,
            "trajectory_id": case_id,
            "trajectory": {
                "agent": {"name": "NVIDIA NOCA"},
                "step_count": len(actions),
                "extensions": {"com.tracebench": {"case_id": case_id}},
            },
        },
    ]
    if trajectory_status is not None:
        records[1]["trajectory"]["status"] = trajectory_status
    if (
        model_response_count > 0
        and complete_usage
        and total_input_tokens <= _MAX_ATIF_TOKEN_COUNT
        and total_output_tokens <= _MAX_ATIF_TOKEN_COUNT
    ):
        records[1]["trajectory"]["final_metrics"] = {
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
        }
    for step_id, action in enumerate(actions, start=1):
        step: dict[str, Any] = {
            "step_id": step_id,
            "source": "agent",
            "actions": [action],
        }
        if "start_time" in action:
            step["start_time"] = action["start_time"]
            step["end_time"] = action["end_time"]
        records.append(
            {
                "type": "step",
                "session_id": session_id,
                "trajectory_id": case_id,
                "step": step,
            }
        )
    return (
        "\n".join(
            json.dumps(record, ensure_ascii=False, separators=(",", ":"))
            for record in records
        )
        + "\n"
    )
