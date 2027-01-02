"""Read the versioned TraceBench envelope for Pi Telemetry stored traces."""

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

FORMAT = "tracebench.pi-telemetry/v1"
MAX_TRACES = 10_000
MAX_SPANS = 100_000
MAX_ID_LENGTH = 2_048
_MAX_TIMESTAMP_NS = 2**63 - 1


def _read_json(path: Path) -> Any:
    try:
        if path.is_symlink() or not path.is_file():
            raise InputError("Pi telemetry input must be a regular file, not a symlink")
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"Pi telemetry input exceeds the {MAX_INPUT_BYTES}-byte limit"
            )
        text = path.read_text(encoding="utf-8")
    except InputError:
        raise
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read Pi telemetry input: {path}") from exc
    try:
        check_json_nesting(text)
        return json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(
                InputError(f"invalid Pi telemetry numeric constant: {value}")
            ),
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"Pi telemetry input contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"Pi telemetry input contains {exc}") from exc
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise InputError("Pi telemetry input is not valid UTF-8 JSON") from exc


def _text(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > MAX_ID_LENGTH
        or any(ord(character) < 32 for character in value)
    ):
        raise InputError(f"Pi telemetry {label} must be a bounded non-empty string")
    return value


def _timestamp_ns(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"Pi telemetry {label} must be a finite millisecond value")
    if isinstance(value, int):
        if value < 0 or value > _MAX_TIMESTAMP_NS // 1_000_000:
            raise InputError(
                f"Pi telemetry {label} must be a finite non-negative millisecond value"
            )
        return value * 1_000_000
    if not math.isfinite(value) or value < 0 or value > _MAX_TIMESTAMP_NS / 1_000_000:
        raise InputError(
            f"Pi telemetry {label} must be a finite non-negative millisecond value"
        )
    timestamp_ns = round(value * 1_000_000)
    if timestamp_ns > _MAX_TIMESTAMP_NS:
        raise InputError(
            f"Pi telemetry {label} must be a finite non-negative millisecond value"
        )
    return timestamp_ns


def _attribute_value(value: Any, label: str) -> str | int | float | bool | list[Any]:
    if isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise InputError(f"Pi telemetry {label} must be finite")
        return value
    if isinstance(value, list):
        result = []
        for item in value:
            if isinstance(item, list):
                raise InputError(f"Pi telemetry {label} arrays must contain only scalars")
            result.append(_attribute_value(item, label))
        return result
    raise InputError(f"Pi telemetry {label} must be a scalar or an array of scalars")


def _attributes(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InputError(f"Pi telemetry {label} must be an object")
    result: dict[str, Any] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip():
            raise InputError(f"Pi telemetry {label} keys must be non-empty strings")
        result[key] = _attribute_value(item, f"{label}.{key}")
    return result


def _sensitive_keys(raw_schemas: Any) -> dict[str, tuple[str, ...]]:
    if raw_schemas is None:
        return {}
    if not isinstance(raw_schemas, list):
        raise InputError("Pi telemetry schemas must be an array")
    result: dict[str, set[str]] = {}
    for schema_index, schema in enumerate(raw_schemas, start=1):
        where = f"schema {schema_index}"
        if not isinstance(schema, dict):
            raise InputError(f"Pi telemetry {where} must be an object")
        if type(schema.get("version")) is not int or schema["version"] < 1:
            raise InputError(f"Pi telemetry {where} needs a positive integer version")
        spans = schema.get("spans")
        if not isinstance(spans, dict):
            raise InputError(f"Pi telemetry {where} spans must be an object")
        for span_name, definition in spans.items():
            span_name = _text(span_name, f"{where} span name")
            if not isinstance(definition, dict):
                raise InputError(f"Pi telemetry {where} span {span_name!r} must be an object")
            sensitive = result.setdefault(span_name, set())
            for section_name in ("startAttributes", "endAttributes"):
                definitions = definition.get(section_name, {})
                if not isinstance(definitions, dict):
                    raise InputError(
                        f"Pi telemetry {where} {span_name!r} {section_name} must be an object"
                    )
                _collect_sensitive(definitions, sensitive, where)
            events = definition.get("events", {})
            if not isinstance(events, dict):
                raise InputError(f"Pi telemetry {where} {span_name!r} events must be an object")
            for event_name, event in events.items():
                if not isinstance(event, dict):
                    raise InputError(
                        f"Pi telemetry {where} event {event_name!r} must be an object"
                    )
                event_attributes = event.get("attributes", {})
                if not isinstance(event_attributes, dict):
                    raise InputError(
                        f"Pi telemetry {where} event {event_name!r} attributes must be an object"
                    )
                _collect_sensitive(event_attributes, sensitive, where)
    return {name: tuple(sorted(keys)) for name, keys in result.items()}


def _collect_sensitive(
    definitions: dict[str, Any], sensitive: set[str], where: str
) -> None:
    for key, definition in definitions.items():
        _text(key, f"{where} attribute name")
        if not isinstance(definition, dict):
            raise InputError(f"Pi telemetry {where} attribute {key!r} must be an object")
        flag = definition.get("sensitive", False)
        if not isinstance(flag, bool):
            raise InputError(
                f"Pi telemetry {where} attribute {key!r} sensitive flag must be boolean"
            )
        if flag:
            sensitive.add(key)


def _opaque_id(prefix: str, *parts: str, length: int) -> str:
    material = "\0".join((prefix, *parts)).encode("utf-8")
    return hashlib.sha256(material).hexdigest()[:length]


def load_pi_telemetry(path: str | Path) -> list[Trace]:
    """Load Pi StoredTrace records from the explicit TraceBench interchange envelope.

    Trace and span identifiers are hashed because Pi IDs are opaque and may include
    recorder identifiers. Schema-marked attributes stay available to evaluation in
    memory but are redacted from evidence reports.
    """
    source = Path(path)
    raw = _read_json(source)
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise InputError(f"Pi telemetry format must be {FORMAT!r}")
    sensitive_by_span = _sensitive_keys(raw.get("schemas", []))
    raw_traces = raw.get("traces")
    if not isinstance(raw_traces, list) or not raw_traces:
        raise InputError("Pi telemetry envelope needs a non-empty traces array")
    if len(raw_traces) > MAX_TRACES:
        raise InputError(f"Pi telemetry envelope exceeds {MAX_TRACES} traces")

    traces: list[Trace] = []
    seen_trace_ids: set[str] = set()
    total_spans = 0
    for trace_index, raw_trace in enumerate(raw_traces, start=1):
        where = f"trace {trace_index}"
        if not isinstance(raw_trace, dict):
            raise InputError(f"Pi telemetry {where} must be an object")
        source_trace_id = _text(raw_trace.get("traceId"), f"{where} traceId")
        if source_trace_id in seen_trace_ids:
            raise InputError(f"Pi telemetry contains duplicate traceId {source_trace_id!r}")
        seen_trace_ids.add(source_trace_id)
        trace_id = _opaque_id("pi-trace", source_trace_id, length=32)
        raw_spans = raw_trace.get("spans")
        if not isinstance(raw_spans, list) or not raw_spans:
            raise InputError(f"Pi telemetry {where} needs a non-empty spans array")
        total_spans += len(raw_spans)
        if total_spans > MAX_SPANS:
            raise InputError(f"Pi telemetry envelope exceeds {MAX_SPANS} spans")

        source_span_ids: set[str] = set()
        for span_index, raw_span in enumerate(raw_spans, start=1):
            span_where = f"Pi telemetry {where} span {span_index}"
            if not isinstance(raw_span, dict):
                raise InputError(f"{span_where} must be an object")
            span_source_id = _text(raw_span.get("id"), f"{span_where} id")
            if span_source_id in source_span_ids:
                raise InputError(f"{span_where} duplicates span id {span_source_id!r}")
            source_span_ids.add(span_source_id)
            if raw_span.get("traceId") != source_trace_id:
                raise InputError(f"{span_where} traceId does not match its enclosing trace")

        spans: list[Span] = []
        case_ids: set[str] = set()
        for span_index, raw_span in enumerate(raw_spans, start=1):
            span_where = f"Pi telemetry {where} span {span_index}"
            source_span_id = raw_span["id"]
            span_id = _opaque_id("pi-span", source_trace_id, source_span_id, length=16)
            parent_source_id = raw_span.get("parentId")
            if parent_source_id is not None:
                parent_source_id = _text(parent_source_id, f"{span_where} parentId")
                parent_span_id = _opaque_id(
                    "pi-span", source_trace_id, parent_source_id, length=16
                )
            else:
                parent_span_id = None
            name = _text(raw_span.get("name"), f"{span_where} name")
            start_ns = _timestamp_ns(raw_span.get("startedMs"), f"{span_where} startedMs")
            end_ns = _timestamp_ns(raw_span.get("endedMs"), f"{span_where} endedMs")
            if end_ns < start_ns:
                raise InputError(f"{span_where} endedMs is earlier than startedMs")
            attributes = _attributes(raw_span.get("attributes", {}), f"{span_where} attributes")
            redact_keys = sensitive_by_span.get(name, ())
            if "tracebench.case_id" in attributes and "tracebench.case_id" not in redact_keys:
                case_ids.add(_text(attributes["tracebench.case_id"], f"{span_where} case id"))

            status_record = raw_span.get("status")
            status_value = status_record.get("status") if isinstance(status_record, dict) else None
            if not isinstance(status_value, str) or status_value not in {"ok", "error"}:
                raise InputError(f"{span_where} status must be 'ok' or 'error'")
            status = "OK" if status_value == "ok" else "ERROR"

            raw_events = raw_span.get("events", [])
            if not isinstance(raw_events, list):
                raise InputError(f"{span_where} events must be an array")
            events: list[dict[str, Any]] = []
            for event_index, raw_event in enumerate(raw_events, start=1):
                event_where = f"{span_where} event {event_index}"
                if not isinstance(raw_event, dict):
                    raise InputError(f"{event_where} must be an object")
                event_name = _text(raw_event.get("name"), f"{event_where} name")
                offset_ns = _timestamp_ns(raw_event.get("timeMs"), f"{event_where} timeMs")
                if offset_ns > end_ns - start_ns:
                    raise InputError(f"{event_where} timeMs falls outside its span")
                events.append({
                    "name": event_name,
                    "time_ns": start_ns + offset_ns,
                    "attributes": _attributes(
                        raw_event.get("attributes", {}), f"{event_where} attributes"
                    ),
                })

            raw_links = raw_span.get("links", [])
            if not isinstance(raw_links, list):
                raise InputError(f"{span_where} links must be an array")
            links: list[dict[str, Any]] = []
            for link_index, raw_link in enumerate(raw_links, start=1):
                link_where = f"{span_where} link {link_index}"
                if not isinstance(raw_link, dict):
                    raise InputError(f"{link_where} must be an object")
                target_trace_id = _text(raw_link.get("traceId"), f"{link_where} traceId")
                target_span_id = _text(raw_link.get("spanId"), f"{link_where} spanId")
                links.append({
                    "trace_id": _opaque_id("pi-trace", target_trace_id, length=32),
                    "span_id": _opaque_id(
                        "pi-span", target_trace_id, target_span_id, length=16
                    ),
                    "attributes": _attributes(
                        raw_link.get("attributes", {}), f"{link_where} attributes"
                    ),
                })

            spans.append(Span(
                trace_id=trace_id,
                span_id=span_id,
                parent_span_id=parent_span_id,
                name=name,
                start_ns=start_ns,
                end_ns=end_ns,
                status=status,
                attributes=attributes,
                events=tuple(events),
                links=tuple(links),
                schema_redact_keys=redact_keys,
            ))

        if len(case_ids) > 1:
            raise InputError(f"Pi telemetry trace {trace_index} has conflicting case IDs")
        local_ids = {span.span_id for span in spans}
        orphans = tuple(sorted(
            span.span_id
            for span in spans
            if span.parent_span_id is not None and span.parent_span_id not in local_ids
        ))
        traces.append(Trace(
            trace_id=trace_id,
            spans=tuple(sorted(spans, key=lambda span: (span.start_ns, span.span_id))),
            case_id=next(iter(case_ids), None),
            orphan_span_ids=orphans,
            source_format="pi-telemetry-v1",
        ))
    return traces
