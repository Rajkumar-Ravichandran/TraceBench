"""Import saved MLflow trace JSON and JSONL without the MLflow dependency."""

from __future__ import annotations

import base64
import binascii
import json
import re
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

_HEX = re.compile(r"^[0-9a-fA-F]+$")


def _decode_id(value: Any, label: str, byte_count: int) -> str:
    if not isinstance(value, str) or not value:
        raise InputError(f"MLflow {label} must be a non-empty string")
    if len(value) == byte_count * 2 and _HEX.fullmatch(value):
        decoded = bytes.fromhex(value)
    else:
        try:
            decoded = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise InputError(
                f"MLflow {label} must be hexadecimal or base64 encoded"
            ) from exc
    if len(decoded) != byte_count or not any(decoded):
        raise InputError(f"MLflow {label} must encode a non-zero {byte_count}-byte ID")
    return decoded.hex()


def _link_trace_id(value: Any) -> tuple[str, str | None]:
    if isinstance(value, str) and value.startswith("tr-"):
        value = value[3:]
    elif isinstance(value, str) and value.startswith("trace:/"):
        location, separator, value = value[7:].rpartition("/")
        if not separator or not location:
            raise InputError("MLflow location-qualified link trace_id is invalid")
        return _decode_id(value, "link trace_id", 16), location
    return _decode_id(value, "link trace_id", 16), None


def _timestamp(value: Any, label: str, *, optional: bool = False) -> int | None:
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise InputError(f"MLflow {label} must be an integer nanosecond timestamp")
    if isinstance(value, str) and not re.fullmatch(r"[0-9]+", value):
        raise InputError(f"MLflow {label} must be an integer nanosecond timestamp")
    try:
        result = int(value)
    except ValueError as exc:
        raise InputError(
            f"MLflow {label} must be an integer nanosecond timestamp"
        ) from exc
    if result < 0:
        raise InputError(f"MLflow {label} must be non-negative")
    return result


def _status(raw: Any, *, legacy: bool) -> str:
    if legacy:
        value = raw
    else:
        if not isinstance(raw, dict):
            raise InputError("MLflow span status must be an object")
        value = raw.get("code")
    mapping = {
        "OK": "OK",
        "STATUS_CODE_OK": "OK",
        "ERROR": "ERROR",
        "STATUS_CODE_ERROR": "ERROR",
        "UNSET": "UNSET",
        "STATUS_CODE_UNSET": "UNSET",
    }
    if not isinstance(value, str) or value not in mapping:
        raise InputError(f"unsupported MLflow span status: {value!r}")
    return mapping[value]


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"MLflow {label} must be an object")
    return value


def _attributes(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    raw = _object(value, f"{label} attributes")
    decoded: dict[str, Any] = {}
    for key, item in raw.items():
        if not isinstance(item, str):
            decoded[key] = item
            continue
        try:
            check_json_nesting(item)
            decoded[key] = json.loads(
                item,
                object_pairs_hook=reject_duplicate_keys,
                parse_constant=lambda constant: (_ for _ in ()).throw(
                    InputError(f"invalid MLflow attribute numeric constant: {constant}")
                ),
            )
        except json.JSONDecodeError:
            # MLflow can also receive raw strings from third-party OTel clients.
            decoded[key] = item
        except DuplicateJSONKeyError as exc:
            raise InputError(
                f"MLflow {label} attribute {key!r} contains {exc}"
            ) from exc
        except JSONNestingError as exc:
            raise InputError(
                f"MLflow {label} attribute {key!r} contains {exc}"
            ) from exc
        except (RecursionError, ValueError) as exc:
            raise InputError(
                f"MLflow {label} attribute {key!r} is invalid JSON"
            ) from exc
    return decoded


def _span(raw: Any, trace_id: str, index: int) -> tuple[Span, bool]:
    item = _object(raw, f"data.spans[{index}]")
    legacy = isinstance(item.get("context"), dict)
    if legacy:
        context = _object(item["context"], f"data.spans[{index}].context")
        span_trace_id = _decode_id(context.get("trace_id"), "span context trace_id", 16)
        span_id = _decode_id(context.get("span_id"), "span context span_id", 8)
        parent_raw = item.get("parent_id")
        start_raw = item.get("start_time")
        end_raw = item.get("end_time")
        status_raw = item.get("status_code")
        event_time_key = "timestamp"
    else:
        span_trace_id = _decode_id(item.get("trace_id"), "span trace_id", 16)
        span_id = _decode_id(item.get("span_id"), "span span_id", 8)
        parent_raw = item.get("parent_span_id")
        start_raw = item.get("start_time_unix_nano")
        end_raw = item.get("end_time_unix_nano")
        status_raw = item.get("status")
        event_time_key = "time_unix_nano"
    if span_trace_id != trace_id:
        raise InputError(f"MLflow span {span_id} belongs to a different trace")
    parent_id = (
        None
        if parent_raw in (None, "")
        else _decode_id(parent_raw, "parent span ID", 8)
    )
    start_ns = _timestamp(start_raw, "span start time")
    end_ns = _timestamp(end_raw, "span end time", optional=True)
    assert start_ns is not None
    timing_complete = end_ns is not None
    if end_ns is None:
        # Span requires an integer end value. Timing-dependent assertions use the
        # trace-level timing_complete flag and therefore cannot treat this as real.
        end_ns = start_ns
    if end_ns < start_ns:
        raise InputError(f"MLflow span {span_id} ends before it starts")
    name = item.get("name")
    if not isinstance(name, str) or not name.strip():
        raise InputError(f"MLflow span {span_id} must have a non-empty name")
    attributes = _attributes(item.get("attributes", {}), f"span {span_id}")
    tool_name_present = any(
        isinstance(attributes.get(key), str) and attributes[key].strip()
        for key in ("gen_ai.tool.name", "tool.name", "toolName", "function.name")
    )
    if attributes.get("mlflow.spanType") == "TOOL" and not tool_name_present:
        attributes["tool.name"] = name
    events_raw = item.get("events", [])
    if not isinstance(events_raw, list):
        raise InputError(f"MLflow span {span_id} events must be an array")
    events: list[dict[str, Any]] = []
    for event_index, event_raw in enumerate(events_raw):
        event = _object(event_raw, f"span {span_id} event {event_index}")
        event_name = event.get("name")
        if not isinstance(event_name, str) or not event_name:
            raise InputError(f"MLflow span {span_id} event needs a name")
        event_time = _timestamp(event.get(event_time_key), "span event time")
        event_attrs = _attributes(
            event.get("attributes", {}), f"span {span_id} event {event_index}"
        )
        events.append(
            {"name": event_name, "time_ns": event_time, "attributes": event_attrs}
        )
    links_raw = item.get("links", [])
    if not isinstance(links_raw, list):
        raise InputError(f"MLflow span {span_id} links must be an array")
    links: list[dict[str, Any]] = []
    for link_index, link_raw in enumerate(links_raw):
        link = _object(link_raw, f"span {span_id} link {link_index}")
        link_trace_id, location = _link_trace_id(link.get("trace_id"))
        link_span_id = _decode_id(link.get("span_id"), "link span_id", 8)
        link_attrs = _attributes(
            link.get("attributes", {}), f"span {span_id} link {link_index}"
        )
        if location is not None:
            link_attrs = {**link_attrs, "mlflow.trace_location": location}
        links.append(
            {
                "trace_id": link_trace_id,
                "span_id": link_span_id,
                "attributes": link_attrs,
            }
        )
    return (
        Span(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_id,
            name=name,
            start_ns=start_ns,
            end_ns=end_ns,
            status=_status(status_raw, legacy=legacy),
            attributes=attributes,
            events=tuple(events),
            links=tuple(links),
        ),
        timing_complete,
    )


def _trace(raw: Any, index: int) -> Trace:
    item = _object(raw, f"trace {index}")
    _object(item.get("info"), f"trace {index}.info")
    data = _object(item.get("data"), f"trace {index}.data")
    spans_raw = data.get("spans")
    if not isinstance(spans_raw, list) or not spans_raw:
        raise InputError(
            f"MLflow trace {index} must contain a non-empty data.spans array"
        )
    first = _object(spans_raw[0], f"trace {index}.data.spans[0]")
    if isinstance(first.get("context"), dict):
        ctx = _object(first["context"], "span context")
        trace_id = _decode_id(ctx.get("trace_id"), "span context trace_id", 16)
    else:
        trace_id = _decode_id(first.get("trace_id"), "span trace_id", 16)
    spans: list[Span] = []
    seen: set[str] = set()
    timing_complete = True
    for span_index, span_raw in enumerate(spans_raw):
        span, complete = _span(span_raw, trace_id, span_index)
        if span.span_id in seen:
            raise InputError(f"MLflow trace contains duplicate span ID {span.span_id}")
        seen.add(span.span_id)
        spans.append(span)
        timing_complete = timing_complete and complete
    spans.sort(key=lambda value: (value.start_ns, value.span_id))
    case_ids = {
        span.attributes[key].strip()
        for span in spans
        for key in ("tracebench.case_id", "test.case_id")
        if isinstance(span.attributes.get(key), str) and span.attributes[key].strip()
    }
    if len(case_ids) > 1:
        raise InputError(f"MLflow trace {trace_id} has conflicting case IDs")
    ids = {span.span_id for span in spans}
    orphans = tuple(
        sorted(
            span.span_id
            for span in spans
            if span.parent_span_id is not None and span.parent_span_id not in ids
        )
    )
    return Trace(
        trace_id=trace_id,
        spans=tuple(spans),
        case_id=next(iter(case_ids), None),
        orphan_span_ids=orphans,
        timing_complete=timing_complete,
        source_format="mlflow",
    )


def _decode_document(text: str, label: str) -> Any:
    try:
        check_json_nesting(text)
        return json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(
                InputError(f"invalid JSON numeric constant: {value}")
            ),
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"MLflow {label} contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"MLflow {label} contains {exc}") from exc
    except (json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid JSON in MLflow {label}") from exc


def _read(path: Path) -> str:
    try:
        if path.is_symlink() or not path.is_file():
            raise InputError("MLflow trace input must be a regular file, not a symlink")
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"MLflow trace file exceeds the {MAX_INPUT_BYTES}-byte input limit"
            )
        text = path.read_text(encoding="utf-8")
    except InputError:
        raise
    except UnicodeError as exc:
        raise InputError("MLflow trace file is not valid UTF-8") from exc
    except OSError as exc:
        raise InputError(f"cannot read MLflow trace file: {path}") from exc
    if len(text.encode("utf-8")) > MAX_INPUT_BYTES:
        raise InputError(
            f"MLflow trace file exceeds the {MAX_INPUT_BYTES}-byte input limit"
        )
    return text


def looks_like_mlflow_export(path: str | Path) -> bool:
    """Return whether bounded JSON/JSONL input has MLflow's trace envelope."""
    source = Path(path)
    text = _read(source)
    try:
        raw = _decode_document(text, "trace file")
    except InputError:
        # JSONL is one complete JSON trace per line. A malformed input is handled
        # by the selected format loader and is not classified by this probe.
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            return False
        try:
            raw = _decode_document(lines[0], "trace line 1")
        except InputError:
            return False
        return isinstance(raw, dict) and "info" in raw and "data" in raw
    if isinstance(raw, dict):
        return "info" in raw and "data" in raw
    return (
        isinstance(raw, list)
        and bool(raw)
        and isinstance(raw[0], dict)
        and "info" in raw[0]
        and "data" in raw[0]
    )


def load_mlflow_trace(path: str | Path) -> list[Trace]:
    """Read MLflow Trace.to_json() documents or CLI JSON/JSONL exports."""
    source = Path(path)
    text = _read(source)
    try:
        raw = _decode_document(text, "trace file")
    except InputError:
        traces: list[Trace] = []
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise
        for number, line in enumerate(lines, 1):
            item = _decode_document(line, f"line {number}")
            traces.append(_trace(item, number - 1))
        return traces
    if isinstance(raw, dict):
        return [_trace(raw, 0)]
    if isinstance(raw, list):
        if not raw:
            raise InputError("MLflow trace export must not be empty")
        return [_trace(item, index) for index, item in enumerate(raw)]
    raise InputError(
        "MLflow trace export root must be a trace object or an array of trace objects"
    )
