"""Read local DeepSeek Harness session JSONL logs as deterministic traces."""

from __future__ import annotations

import hashlib
import json
import math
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

_KNOWN_EVENT_TYPES = {
    "turn/start",
    "turn/end",
    "step/start",
    "step/end",
    "user/message",
    "developer/message",
    "system/message",
    "assistant/message",
    "assistant/attempt",
    "tool/call",
    "tool/result",
    "request/header",
    "request/context",
    "session/end-seed",
}


def _decode_zstd(path: Path) -> bytes:
    try:
        from compression import zstd
    except ImportError:
        try:
            import zstandard
        except ImportError as exc:
            raise InputError(
                "Zstandard DeepSeek Harness logs require Python 3.14+ or the 'zstd' extra"
            ) from exc
        window_kib = math.ceil(MAX_INPUT_BYTES / 1024)
        try:
            with (
                path.open("rb") as source,
                zstandard.ZstdDecompressor(max_window_size=window_kib).stream_reader(
                    source
                ) as stream,
            ):
                chunks: list[bytes] = []
                total = 0
                while chunk := stream.read(min(64 * 1024, MAX_INPUT_BYTES - total + 1)):
                    total += len(chunk)
                    if total > MAX_INPUT_BYTES:
                        raise InputError(
                            "DeepSeek Harness log exceeds the input limit after decompression"
                        )
                    chunks.append(chunk)
                return b"".join(chunks)
        except InputError:
            raise
        except Exception as exc:
            raise InputError(f"cannot decompress DeepSeek Harness log: {path}") from exc
    max_window_log = (MAX_INPUT_BYTES - 1).bit_length()
    try:
        with zstd.open(
            path,
            "rb",
            options={zstd.DecompressionParameter.window_log_max: max_window_log},
        ) as stream:
            chunks = []
            total = 0
            while chunk := stream.read(min(64 * 1024, MAX_INPUT_BYTES - total + 1)):
                total += len(chunk)
                if total > MAX_INPUT_BYTES:
                    raise InputError(
                        "DeepSeek Harness log exceeds the input limit after decompression"
                    )
                chunks.append(chunk)
            return b"".join(chunks)
    except InputError:
        raise
    except Exception as exc:
        raise InputError(f"cannot decompress DeepSeek Harness log: {path}") from exc


def _read_text(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"DeepSeek Harness log exceeds the {MAX_INPUT_BYTES}-byte input limit"
            )
        raw = (
            _decode_zstd(path)
            if path.suffix.lower() in {".zst", ".zstd"}
            else path.read_bytes()
        )
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(
                f"DeepSeek Harness log exceeds the {MAX_INPUT_BYTES}-byte input limit"
            )
        text = raw.decode("utf-8")
        check_json_nesting(text)
        return text
    except InputError:
        raise
    except (OSError, UnicodeError, JSONNestingError) as exc:
        raise InputError(f"cannot read DeepSeek Harness log: {path}") from exc


def _parse_json(line: str, line_number: int) -> dict[str, Any]:
    try:
        value = json.loads(
            line,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(
                InputError(f"invalid DeepSeek Harness JSON numeric constant: {value}")
            ),
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"DeepSeek Harness line {line_number} contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"DeepSeek Harness line {line_number} contains {exc}") from exc
    except (json.JSONDecodeError, RecursionError) as exc:
        raise InputError(
            f"invalid JSON on DeepSeek Harness line {line_number}"
        ) from exc
    if not isinstance(value, dict):
        raise InputError(f"DeepSeek Harness line {line_number} must be an object")
    return value


def looks_like_dsh_session(path: str | Path) -> bool:
    """Identify a DeepSeek Harness JSONL log by its first session header."""
    try:
        first = next(
            line for line in _read_text(Path(path)).splitlines() if line.strip()
        )
        header = _parse_json(first, 1)
    except (InputError, StopIteration):
        return False
    return header.get("type") == "session" and isinstance(header.get("version"), int)


def _required_nonnegative_int(value: Any, label: str) -> int:
    if type(value) is not int or value < 0 or value > 2**53 - 1:
        raise InputError(
            f"DeepSeek Harness {label} must be a non-negative safe integer"
        )
    return value


def _event_time_ns(value: Any, label: str) -> int:
    milliseconds = _required_nonnegative_int(value, label)
    if milliseconds > (2**63 - 1) // 1_000_000:
        raise InputError(
            f"DeepSeek Harness {label} is outside the supported time range"
        )
    return milliseconds * 1_000_000


def _stable_id(value: str, length: int) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def _result_fields(data: dict[str, Any], line_number: int) -> tuple[str, bool | None]:
    message = data.get("message")
    if not isinstance(message, dict) or message.get("role") != "user":
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} needs a user-role message"
        )
    if not isinstance(message.get("id"), str) or not message["id"]:
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} needs a message id"
        )
    source = message.get("source")
    if not isinstance(source, dict) or source.get("kind") != "tool":
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} needs a tool message source"
        )
    content = message.get("content") if isinstance(message, dict) else None
    blocks = content if isinstance(content, list) else []
    result_blocks = [
        block
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "tool-result"
    ]
    if len(result_blocks) != 1:
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} needs one tool-result block"
        )
    block = result_blocks[0]
    call_id = block.get("toolCallId")
    is_error = block.get("isError")
    if not isinstance(call_id, str) or not call_id:
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} needs toolCallId"
        )
    if source.get("callId") != call_id:
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} has conflicting call IDs"
        )
    if is_error is not None and not isinstance(is_error, bool):
        raise InputError(
            f"DeepSeek Harness tool result on line {line_number} has invalid isError"
        )
    return call_id, is_error


def load_dsh_session(path: str | Path) -> list[Trace]:
    """Load one native DeepSeek Harness session log without retaining prompt or tool payloads."""
    source = Path(path)
    text = _read_text(source)
    rows = [line for line in text.splitlines() if line.strip()]
    if not rows:
        raise InputError("DeepSeek Harness log is empty")
    header = _parse_json(rows[0], 1)
    if header.get("type") != "session":
        raise InputError(
            "DeepSeek Harness log needs a session header on its first line"
        )
    version = _required_nonnegative_int(header.get("version"), "session format version")
    if version != 4:
        raise InputError(
            f"unsupported DeepSeek Harness session format version {version}; this reader supports version 4"
        )
    session_id = header.get("id")
    if not isinstance(session_id, str) or not session_id:
        raise InputError("DeepSeek Harness session header needs a non-empty id")
    is_seeded = header.get("isSeeded")
    if not isinstance(is_seeded, bool):
        raise InputError(
            "DeepSeek Harness session header needs a boolean isSeeded value"
        )
    created_ns = _event_time_ns(header.get("createdAt"), "session createdAt")

    events: list[dict[str, Any]] = []
    calls: dict[str, tuple[int, int, str, int, int]] = {}
    results: dict[str, tuple[int, int, bool | None, int, int]] = {}
    for line_number, line in enumerate(rows[1:], start=2):
        event = _parse_json(line, line_number)
        event_type = event.get("type")
        if not isinstance(event_type, str) or not event_type:
            raise InputError(
                f"DeepSeek Harness event on line {line_number} needs a type"
            )
        if event_type not in _KNOWN_EVENT_TYPES and event.get("ignorable") is not True:
            raise InputError(
                f"unsupported required DeepSeek Harness event type: {event_type!r}"
            )
        seq = _required_nonnegative_int(
            event.get("seq"), f"event sequence on line {line_number}"
        )
        if seq != len(events):
            raise InputError(
                f"DeepSeek Harness event sequence must be contiguous from zero; line {line_number} has {seq}"
            )
        time_ns = _event_time_ns(event.get("time"), f"event time on line {line_number}")
        data = event.get("data")
        if not isinstance(data, dict):
            raise InputError(
                f"DeepSeek Harness event data on line {line_number} must be an object"
            )
        events.append(event)
        if event_type == "tool/call":
            call_id, name = data.get("callId"), data.get("name")
            if not isinstance(call_id, str) or not call_id:
                raise InputError(
                    f"DeepSeek Harness tool call on line {line_number} needs callId"
                )
            if not isinstance(name, str) or not name.strip():
                raise InputError(
                    f"DeepSeek Harness tool call on line {line_number} needs name"
                )
            if not isinstance(data.get("arguments"), str):
                raise InputError(
                    f"DeepSeek Harness tool call on line {line_number} needs string arguments"
                )
            if call_id in calls:
                raise InputError(
                    f"duplicate DeepSeek Harness tool call id: {call_id!r}"
                )
            turn = _required_nonnegative_int(
                data.get("turn"), f"tool call turn on line {line_number}"
            )
            step = _required_nonnegative_int(
                data.get("step"), f"tool call step on line {line_number}"
            )
            calls[call_id] = (seq, time_ns, name.strip(), turn, step)
        elif event_type == "tool/result":
            call_id, is_error = _result_fields(data, line_number)
            if call_id in results:
                raise InputError(
                    f"duplicate DeepSeek Harness tool result id: {call_id!r}"
                )
            turn = _required_nonnegative_int(
                data.get("turn"), f"tool result turn on line {line_number}"
            )
            step = _required_nonnegative_int(
                data.get("step"), f"tool result step on line {line_number}"
            )
            results[call_id] = (seq, time_ns, is_error, turn, step)

    trace_id = _stable_id(f"dsh-session\0{session_id}", 32)
    root_id = _stable_id(f"dsh-session-root\0{session_id}", 16)
    event_times = [int(event["time"]) * 1_000_000 for event in events]
    start_ns = min([created_ns, *event_times])
    end_ns = max([created_ns, *event_times])
    root_attributes: dict[str, Any] = {
        "dsh.session_id": session_id,
        "dsh.session_version": version,
        "dsh.is_seeded": is_seeded,
    }
    if isinstance(header.get("parentSession"), str):
        root_attributes["dsh.parent_session_id"] = header["parentSession"]
    end_reasons = [
        event["data"].get("reason", {}).get("kind")
        for event in events
        if event["type"] == "turn/end" and isinstance(event["data"].get("reason"), dict)
    ]
    if end_reasons and isinstance(end_reasons[-1], str):
        root_attributes["dsh.last_turn_end_reason"] = end_reasons[-1]
    spans = [
        Span(
            trace_id,
            root_id,
            None,
            "deepseek-harness.session",
            start_ns,
            end_ns,
            "UNSET",
            root_attributes,
        )
    ]
    for call_id, (seq, start_ns, name, turn, step) in calls.items():
        result = results.get(call_id)
        if result is not None and result[1] < start_ns:
            raise InputError(
                f"DeepSeek Harness tool result {call_id!r} ends before its call"
            )
        if result is not None and result[0] <= seq:
            raise InputError(
                f"DeepSeek Harness tool result {call_id!r} precedes its call"
            )
        if result is not None and result[3:] != (turn, step):
            raise InputError(
                f"DeepSeek Harness tool result {call_id!r} has conflicting turn/step values"
            )
        end = result[1] if result else start_ns
        attributes: dict[str, Any] = {
            "tool.name": name,
            "dsh.call_id": call_id,
            "dsh.call_seq": seq,
            "dsh.turn": turn,
            "dsh.step": step,
        }
        if result is None:
            attributes["dsh.result_missing"] = True
        else:
            attributes["dsh.result_seq"] = result[0]
            if result[2] is None:
                attributes["dsh.result_status_unknown"] = True
        spans.append(
            Span(
                trace_id,
                _stable_id(f"dsh-tool\0{session_id}\0{call_id}", 16),
                root_id,
                name,
                start_ns,
                end,
                "ERROR"
                if result is not None and result[2] is True
                else "OK"
                if result is not None and result[2] is False
                else "UNSET",
                attributes,
            )
        )
    unmatched = set(results) - set(calls)
    if unmatched:
        raise InputError(
            f"DeepSeek Harness tool results have no matching call: {sorted(unmatched)!r}"
        )
    return [
        Trace(
            trace_id=trace_id,
            spans=tuple(sorted(spans, key=lambda span: (span.start_ns, span.span_id))),
            case_id=session_id,
            timing_complete=True,
            source_format="deepseek-harness-session",
            session_id=session_id,
            event_order_complete=True,
        )
    ]
