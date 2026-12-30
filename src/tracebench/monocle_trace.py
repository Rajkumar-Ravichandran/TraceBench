"""Read local Monocle OpenTelemetry span-array exports."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES, Span, Trace, _required_id, _timestamp

_RFC3339 = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})$")


def _read_json(path: Path) -> Any:
    try:
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(f"Monocle trace exceeds the {MAX_INPUT_BYTES}-byte input limit")
        raw_text = path.read_text(encoding="utf-8")
    except InputError:
        raise
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read Monocle trace: {path}") from exc
    try:
        check_json_nesting(raw_text)
        return json.loads(
            raw_text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(
                InputError(f"invalid Monocle JSON numeric constant: {value}")
            ),
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"Monocle trace contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"Monocle trace contains {exc}") from exc
    except (json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid Monocle JSON trace file: {path}") from exc


def _iso_timestamp(value: Any, label: str) -> int:
    if not isinstance(value, str):
        raise InputError(f"Monocle {label} must be an RFC 3339 timestamp")
    match = _RFC3339.fullmatch(value)
    if match is None:
        raise InputError(f"Monocle {label} must be an RFC 3339 timestamp with a timezone")
    base, fraction, zone = match.groups()
    try:
        parsed = datetime.fromisoformat(base + ("+00:00" if zone == "Z" else zone))
    except ValueError as exc:
        raise InputError(f"Monocle {label} is not a valid RFC 3339 timestamp") from exc
    utc = parsed.astimezone(UTC)
    seconds = (
        (utc.toordinal() - datetime(1970, 1, 1).toordinal()) * 86_400
        + utc.hour * 3_600 + utc.minute * 60 + utc.second
    )
    fractional_ns = int((fraction or "")[:9].ljust(9, "0"))
    result = seconds * 1_000_000_000 + fractional_ns
    if result < 0:
        raise InputError(f"Monocle {label} must be non-negative")
    return result


def _span_timestamp(value: Any, label: str) -> int:
    if isinstance(value, (str, int)) and (isinstance(value, int) or value.isdigit()):
        return _timestamp(value, label)
    return _iso_timestamp(value, label)


def _id(value: Any, label: str, length: int) -> str:
    if isinstance(value, str) and value.startswith("0x"):
        value = value[2:]
    return _required_id(value, f"Monocle {label}", length)


def _attributes(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise InputError(f"Monocle {label} attributes must be an object")
    return dict(value)


def _status(value: Any) -> str:
    if value is None:
        return "UNSET"
    if not isinstance(value, dict):
        raise InputError("Monocle span status must be an object")
    code = value.get("status_code", value.get("code", "UNSET"))
    mapping = {
        "UNSET": "UNSET", "STATUS_CODE_UNSET": "UNSET", 0: "UNSET", "0": "UNSET",
        "OK": "OK", "STATUS_CODE_OK": "OK", 1: "OK", "1": "OK",
        "ERROR": "ERROR", "STATUS_CODE_ERROR": "ERROR", 2: "ERROR", "2": "ERROR",
    }
    if isinstance(code, bool) or not isinstance(code, (str, int)) or code not in mapping:
        raise InputError(f"unsupported Monocle span status code: {code!r}")
    return mapping[code]


def looks_like_monocle_export(path: str | Path) -> bool:
    """Identify Monocle's documented JSON array of OpenTelemetry spans."""
    try:
        value = _read_json(Path(path))
    except InputError:
        return False
    return (
        isinstance(value, list)
        and bool(value)
        and isinstance(value[0], dict)
        and isinstance(value[0].get("context"), dict)
        and "trace_id" in value[0]["context"]
        and "span_id" in value[0]["context"]
        and isinstance(value[0].get("name"), str)
        and "start_time" in value[0]
        and "end_time" in value[0]
    )


def load_monocle_trace(path: str | Path) -> list[Trace]:
    """Load a local Monocle span-array JSON export without a Monocle dependency."""
    source = Path(path)
    raw = _read_json(source)
    if not isinstance(raw, list) or not raw:
        raise InputError("Monocle trace export must contain a non-empty span array")

    spans_by_trace: dict[str, list[Span]] = {}
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(raw, start=1):
        where = f"Monocle span {index}"
        if not isinstance(item, dict):
            raise InputError(f"{where} must be an object")
        context = item.get("context")
        if not isinstance(context, dict):
            raise InputError(f"{where} needs a context object")
        trace_id = _id(context.get("trace_id"), f"{where} trace_id", 32)
        span_id = _id(context.get("span_id"), f"{where} span_id", 16)
        if (trace_id, span_id) in seen:
            raise InputError(f"duplicate Monocle span_id {span_id} in trace {trace_id}")
        seen.add((trace_id, span_id))
        parent = item.get("parent_id")
        parent_id = None if parent in (None, "", "0" * 16, "0x" + "0" * 16) else _id(
            parent, f"{where} parent_id", 16
        )
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{where} needs a non-empty name")
        start_ns = _span_timestamp(item.get("start_time"), f"{where} start_time")
        end_ns = _span_timestamp(item.get("end_time"), f"{where} end_time")
        if end_ns < start_ns:
            raise InputError(f"{where} ends before it starts")
        attributes = _attributes(item.get("attributes"), where)
        if "tool.name" not in attributes and attributes.get("span.type") == "tool":
            tool_name = attributes.get("entity.1.name")
            if isinstance(tool_name, str) and tool_name.strip():
                attributes["tool.name"] = tool_name

        event_rows = item.get("events", [])
        if not isinstance(event_rows, list):
            raise InputError(f"{where} events must be an array")
        events: list[dict[str, Any]] = []
        for event_index, event in enumerate(event_rows, start=1):
            if not isinstance(event, dict) or not isinstance(event.get("name"), str):
                raise InputError(f"{where} event {event_index} must have a name")
            event_time = event.get("timestamp", event.get("time_unix_nano"))
            if event_time is None:
                raise InputError(f"{where} event {event_index} needs a timestamp")
            events.append({
                "name": event["name"],
                "time_ns": _span_timestamp(event_time, f"{where} event {event_index} timestamp"),
                "attributes": _attributes(event.get("attributes"), f"{where} event {event_index}"),
            })

        resource_raw = item.get("resource", {})
        if resource_raw is None:
            resource_raw = {}
        if not isinstance(resource_raw, dict):
            raise InputError(f"{where} resource must be an object")
        resource = _attributes(resource_raw.get("attributes"), f"{where} resource")
        status = _status(item.get("status"))
        link_rows = item.get("links", [])
        if not isinstance(link_rows, list):
            raise InputError(f"{where} links must be an array")
        links: list[dict[str, Any]] = []
        for link_index, link in enumerate(link_rows, start=1):
            if not isinstance(link, dict) or not isinstance(link.get("context"), dict):
                raise InputError(f"{where} link {link_index} needs a context object")
            link_context = link["context"]
            links.append({
                "trace_id": _id(
                    link_context.get("trace_id"), f"{where} link {link_index} trace_id", 32
                ),
                "span_id": _id(
                    link_context.get("span_id"), f"{where} link {link_index} span_id", 16
                ),
                "attributes": _attributes(link.get("attributes"), f"{where} link {link_index}"),
            })
        spans_by_trace.setdefault(trace_id, []).append(Span(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_id,
            name=name,
            start_ns=start_ns,
            end_ns=end_ns,
            status=status,
            attributes=attributes,
            events=tuple(events),
            resource=resource,
            links=tuple(links),
        ))

    traces: list[Trace] = []
    for trace_id, spans in sorted(spans_by_trace.items()):
        span_ids = {span.span_id for span in spans}
        orphans = tuple(sorted(
            span.span_id for span in spans
            if span.parent_span_id is not None and span.parent_span_id not in span_ids
        ))
        case_ids = {
            str(span.attributes[key]).strip()
            for span in spans
            for key in ("tracebench.case_id", "test.case_id")
            if isinstance(span.attributes.get(key), str) and span.attributes[key].strip()
        }
        if len(case_ids) > 1:
            raise InputError(f"Monocle trace {trace_id} has conflicting case IDs")
        traces.append(Trace(
            trace_id=trace_id,
            spans=tuple(sorted(spans, key=lambda span: (span.start_ns, span.span_id))),
            case_id=next(iter(case_ids), None),
            orphan_span_ids=orphans,
            source_format="monocle",
        ))
    return traces
