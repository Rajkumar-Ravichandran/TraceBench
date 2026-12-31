"""Small, dependency-free reader for OTLP JSON trace exports."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .privacy import redact

MAX_INPUT_BYTES = 25 * 1024 * 1024
_HEX = re.compile(r"^[0-9a-fA-F]+$")
_ZERO_ID = re.compile(r"^0+$")


@dataclass(frozen=True)
class Span:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    start_ns: int
    end_ns: int
    status: str
    attributes: dict[str, Any] = field(default_factory=dict)
    events: tuple[dict[str, Any], ...] = ()
    resource: dict[str, Any] = field(default_factory=dict)
    instrumentation_scope: dict[str, Any] = field(default_factory=dict)
    links: tuple[dict[str, Any], ...] = ()
    resource_schema_url: str | None = None
    scope_schema_url: str | None = None
    schema_redact_keys: tuple[str, ...] = ()

    @property
    def tool_name(self) -> str | None:
        for key in ("gen_ai.tool.name", "tool.name", "toolName", "function.name"):
            value = self.attributes.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        if self.name == "claude_code.tool":
            for key in ("tool_name", "tool_name_safe"):
                value = self.attributes.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        return None

    def evidence(self, redact_keys: tuple[str, ...] = ()) -> dict[str, Any]:
        effective_redact_keys = tuple(dict.fromkeys((*redact_keys, *self.schema_redact_keys)))
        evidence = {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": redact(self.name, key="span.name", redact_keys=effective_redact_keys),
            "tool_name": redact(self.tool_name, key="tool.name", redact_keys=effective_redact_keys),
            "start_ns": self.start_ns,
            "end_ns": self.end_ns,
            "status": self.status,
            "attributes": redact(self.attributes, redact_keys=effective_redact_keys),
            "resource": redact(self.resource, redact_keys=effective_redact_keys),
            "instrumentation_scope": redact(self.instrumentation_scope, redact_keys=effective_redact_keys),
            "events": redact(list(self.events), redact_keys=effective_redact_keys),
            "links": redact(list(self.links), redact_keys=effective_redact_keys),
        }
        if self.resource_schema_url is not None:
            evidence["resource_schema_url"] = redact(
                self.resource_schema_url, key="schema_url", redact_keys=effective_redact_keys
            )
        if self.scope_schema_url is not None:
            evidence["scope_schema_url"] = redact(
                self.scope_schema_url, key="schema_url", redact_keys=effective_redact_keys
            )
        return evidence


@dataclass(frozen=True)
class Trace:
    trace_id: str
    spans: tuple[Span, ...]
    case_id: str | None
    orphan_span_ids: tuple[str, ...] = ()
    timing_complete: bool = True
    source_format: str = "otlp"
    session_id: str | None = None
    trajectory_id: str | None = None
    parent_trajectory_id: str | None = None
    parent_reason: str | None = None
    trajectory_status: str | None = None
    parent_steps_excluded: bool | None = None
    event_order_complete: bool = False
    atif_final_input_tokens: int | None = None
    atif_final_output_tokens: int | None = None


def _any_value(raw: Any) -> Any:
    if not isinstance(raw, dict):
        raise InputError("OTLP attribute value must be an AnyValue object")
    value_fields = {
        "stringValue", "boolValue", "intValue", "doubleValue",
        "arrayValue", "kvlistValue", "bytesValue",
    }
    if len(value_fields.intersection(raw)) > 1:
        raise InputError("OTLP AnyValue must contain exactly one value field")
    for key, value in raw.items():
        if key == "stringValue" and isinstance(value, str):
            return value
        if key == "boolValue" and isinstance(value, bool):
            return value
        if key == "intValue":
            if isinstance(value, bool) or not isinstance(value, (int, str)):
                raise InputError("OTLP intValue must contain an integer")
            if isinstance(value, str) and not re.fullmatch(r"[+-]?\d+", value):
                raise InputError("OTLP intValue must contain an integer")
            try:
                return int(value)
            except (TypeError, ValueError) as exc:
                raise InputError("OTLP intValue must contain an integer") from exc
        if key == "doubleValue":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise InputError("OTLP doubleValue must be finite")
            return value
        if key == "arrayValue":
            values = value.get("values", []) if isinstance(value, dict) else None
            if not isinstance(values, list):
                raise InputError("OTLP arrayValue.values must be an array")
            return [_any_value(item) for item in values]
        if key == "kvlistValue":
            pairs = value.get("values", []) if isinstance(value, dict) else None
            if not isinstance(pairs, list):
                raise InputError("OTLP kvlistValue.values must be an array")
            return _attributes(pairs)
        if key == "bytesValue" and isinstance(value, str):
            return "[BYTES REDACTED]"
    raise InputError("OTLP attribute has no supported AnyValue field")


def _attributes(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, list):
        raise InputError("OTLP attributes must be an array")
    result: dict[str, Any] = {}
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            raise InputError("each OTLP attribute must have a string key")
        key = item["key"]
        if key in result:
            raise InputError(f"duplicate OTLP attribute key: {key}")
        result[key] = _any_value(item.get("value"))
    return result


def _required_id(value: Any, field_name: str, length: int) -> str:
    if not isinstance(value, str) or len(value) != length or not _HEX.fullmatch(value):
        raise InputError(f"{field_name} must be {length} hexadecimal characters")
    if _ZERO_ID.fullmatch(value):
        raise InputError(f"{field_name} must not be all zeroes")
    return value.lower()


def _timestamp(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise InputError(f"{field_name} must be an integer nanosecond timestamp")
    if isinstance(value, str) and not re.fullmatch(r"-?\d+", value):
        raise InputError(f"{field_name} must be an integer nanosecond timestamp")
    result = int(value)
    if result < 0:
        raise InputError(f"{field_name} must be non-negative")
    return result


def _schema_url(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InputError(f"{field_name} must be a string")
    return value


def _status(raw: Any) -> str:
    if raw is None:
        return "UNSET"
    if not isinstance(raw, dict):
        raise InputError("span status must be an object")
    code = raw.get("code", 0)
    if isinstance(code, bool) or not isinstance(code, (int, str)):
        raise InputError(f"unsupported OTLP status code: {code!r}")
    if code in ("STATUS_CODE_OK", 1, "1"):
        return "OK"
    if code in ("STATUS_CODE_ERROR", 2, "2"):
        return "ERROR"
    if code in ("STATUS_CODE_UNSET", 0, "0"):
        return "UNSET"
    raise InputError(f"unsupported OTLP status code: {code!r}")


def load_otlp(path: str | Path) -> list[Trace]:
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise InputError(f"cannot read trace file: {path}") from exc
    if size > MAX_INPUT_BYTES:
        raise InputError(f"trace file exceeds the {MAX_INPUT_BYTES}-byte input limit")
    try:
        text = path.read_text(encoding="utf-8")
        check_json_nesting(text)
        raw = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(InputError(f"invalid JSON numeric constant: {value}")),
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"trace file contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"trace file contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid UTF-8 JSON trace file: {path}") from exc
    if not isinstance(raw, dict):
        raise InputError("OTLP export root must be an object")
    resources = raw.get("resourceSpans")
    if not isinstance(resources, list):
        raise InputError("OTLP export must contain resourceSpans array")

    spans_by_trace: dict[str, list[Span]] = {}
    seen_spans: set[tuple[str, str]] = set()
    for resource_block in resources:
        if not isinstance(resource_block, dict):
            raise InputError("each resourceSpans entry must be an object")
        resource_raw = resource_block.get("resource", {})
        if resource_raw is None:
            resource_raw = {}
        if not isinstance(resource_raw, dict):
            raise InputError("resourceSpans.resource must be an object")
        resource = _attributes(resource_raw.get("attributes", []))
        resource_schema_url = _schema_url(
            resource_block.get("schemaUrl"), "resourceSpans.schemaUrl"
        )
        scopes = resource_block.get("scopeSpans")
        if not isinstance(scopes, list):
            raise InputError("each resourceSpans entry must contain scopeSpans array")
        for scope in scopes:
            if not isinstance(scope, dict) or not isinstance(scope.get("spans"), list):
                raise InputError("each scopeSpans entry must contain spans array")
            scope_raw = scope.get("scope", {})
            if scope_raw is None:
                scope_raw = {}
            if not isinstance(scope_raw, dict):
                raise InputError("scopeSpans.scope must be an object")
            instrumentation_scope = {
                key: scope_raw[key]
                for key in ("name", "version")
                if isinstance(scope_raw.get(key), str)
            }
            instrumentation_scope["attributes"] = _attributes(scope_raw.get("attributes", []))
            scope_schema_url = _schema_url(
                scope.get("schemaUrl"), "scopeSpans.schemaUrl"
            )
            for item in scope["spans"]:
                if not isinstance(item, dict):
                    raise InputError("each span must be an object")
                trace_id = _required_id(item.get("traceId"), "traceId", 32)
                span_id = _required_id(item.get("spanId"), "spanId", 16)
                key = (trace_id, span_id)
                if key in seen_spans:
                    raise InputError(f"duplicate span id {span_id} in trace {trace_id}")
                seen_spans.add(key)
                parent = item.get("parentSpanId")
                if parent in (None, "", "0" * 16):
                    parent_id = None
                else:
                    parent_id = _required_id(parent, "parentSpanId", 16)
                start_ns = _timestamp(item.get("startTimeUnixNano"), "startTimeUnixNano")
                end_ns = _timestamp(item.get("endTimeUnixNano"), "endTimeUnixNano")
                if end_ns < start_ns:
                    raise InputError(f"span {span_id} ends before it starts")
                name = item.get("name")
                if not isinstance(name, str) or not name.strip():
                    raise InputError(f"span {span_id} must have a non-empty name")
                attributes = _attributes(item.get("attributes", []))
                events_raw = item.get("events", [])
                if not isinstance(events_raw, list):
                    raise InputError(f"span {span_id} events must be an array")
                events = []
                for event in events_raw:
                    if not isinstance(event, dict) or not isinstance(event.get("name"), str):
                        raise InputError(f"span {span_id} contains an invalid event")
                    events.append({
                        "name": event["name"],
                        "time_ns": _timestamp(event.get("timeUnixNano"), "event.timeUnixNano"),
                        "attributes": _attributes(event.get("attributes", [])),
                    })
                links_raw = item.get("links", [])
                if not isinstance(links_raw, list):
                    raise InputError(f"span {span_id} links must be an array")
                links = []
                for link in links_raw:
                    if not isinstance(link, dict):
                        raise InputError(f"span {span_id} contains an invalid link")
                    links.append({
                        "trace_id": _required_id(link.get("traceId"), "link.traceId", 32),
                        "span_id": _required_id(link.get("spanId"), "link.spanId", 16),
                        "attributes": _attributes(link.get("attributes", [])),
                    })
                span = Span(
                    trace_id=trace_id,
                    span_id=span_id,
                    parent_span_id=parent_id,
                    name=name,
                    start_ns=start_ns,
                    end_ns=end_ns,
                    status=_status(item.get("status")),
                    attributes=attributes,
                    events=tuple(events),
                    resource=resource,
                    instrumentation_scope=instrumentation_scope,
                    links=tuple(links),
                    resource_schema_url=resource_schema_url,
                    scope_schema_url=scope_schema_url,
                )
                spans_by_trace.setdefault(trace_id, []).append(span)

    if not spans_by_trace:
        raise InputError("OTLP export contains no spans")

    traces = []
    for trace_id, spans in sorted(spans_by_trace.items()):
        ids = {span.span_id for span in spans}
        orphan_span_ids = tuple(sorted(
            span.span_id for span in spans if span.parent_span_id and span.parent_span_id not in ids
        ))
        case_ids = {
            str(span.attributes[key]).strip()
            for span in spans
            for key in ("tracebench.case_id", "test.case_id")
            if isinstance(span.attributes.get(key), str) and span.attributes[key].strip()
        }
        if len(case_ids) > 1:
            raise InputError(f"trace {trace_id} has conflicting case IDs")
        traces.append(Trace(
            trace_id,
            tuple(sorted(spans, key=lambda s: (s.start_ns, s.span_id))),
            next(iter(case_ids), None),
            orphan_span_ids,
        ))
    return traces


def load_trace_file(path: str | Path) -> list[Trace]:
    """Read OTLP JSON, Monocle spans, MLflow, ATIF v2, AG-UI, Pi, or DSH logs."""
    source = Path(path)
    if source.suffix.lower() in {".zst", ".zstd"}:
        from .dsh_session import load_dsh_session

        return load_dsh_session(source)
    try:
        with source.open(encoding="utf-8") as stream:
            first_line = ""
            for candidate in stream:
                stripped = candidate.strip()
                if not stripped or stripped.startswith((":", "event:", "id:", "retry:")):
                    continue
                first_line = candidate
                break
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read trace file: {source}") from exc
    try:
        line = first_line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        header = json.loads(line) if line and line != "[DONE]" else None
    except json.JSONDecodeError:
        header = None
    if header is None and first_line.lstrip().startswith("{"):
        # Versioned interchange envelopes can use ordinary multi-line JSON.
        # Keep dispatch inside the same input bound used by the JSON readers.
        try:
            if source.stat().st_size <= MAX_INPUT_BYTES:
                candidate = json.loads(source.read_text(encoding="utf-8"))
            else:
                candidate = None
        except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
            candidate = None
        if isinstance(candidate, dict):
            header = candidate
    if isinstance(header, dict) and isinstance(header.get("format"), str) and header["format"].startswith(
        "tracebench.pi-telemetry/"
    ):
        from .pi_telemetry import load_pi_telemetry

        return load_pi_telemetry(source)
    if isinstance(header, dict) and header.get("type") == "meta":
        meta = header.get("meta")
        if isinstance(meta, dict) and meta.get("document_type") == "events":
            from .atif_events import load_atif_events

            return load_atif_events(source)
        from .atif import load_atif

        return load_atif(source)
    if isinstance(header, dict) and header.get("type") == "session":
        from .dsh_session import load_dsh_session

        return load_dsh_session(source)
    if isinstance(header, dict):
        from .openjarvis_eval import load_openjarvis_eval, looks_like_openjarvis_eval

        if looks_like_openjarvis_eval(header):
            return load_openjarvis_eval(source)
    if isinstance(header, dict) and "info" in header and "data" in header:
        from .mlflow_trace import load_mlflow_trace

        return load_mlflow_trace(source)
    if (
        first_line.lstrip().startswith("{") and not isinstance(header, dict)
    ) or first_line.lstrip().startswith("["):
        from .mlflow_trace import load_mlflow_trace, looks_like_mlflow_export

        if looks_like_mlflow_export(source):
            return load_mlflow_trace(source)
    if isinstance(header, dict) and isinstance(header.get("type"), str):
        kind = header["type"].upper()
        if kind.startswith(("RUN_", "TEXT_MESSAGE_", "TOOL_CALL_", "STATE_", "CUSTOM_", "REASONING_")):
            from .agui import load_agui

            return load_agui(source)
    if first_line.lstrip().startswith("["):
        from .monocle_trace import load_monocle_trace, looks_like_monocle_export

        if looks_like_monocle_export(source):
            return load_monocle_trace(source)
        from .agui import load_agui

        return load_agui(source)
    return load_otlp(source)
