"""Validate evaluation suites and score normalized traces deterministically."""

from __future__ import annotations

import json
import math
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import Span, Trace, load_trace_file
from .privacy import redact

ASSERTION_CAPABILITIES = {
    "approval_before_tool": {
        "required": ["tool", "approval_tool"],
        "optional": ["outcome_key", "approved_value"],
        "field_types": {
            "tool": "string",
            "approval_tool": "string",
            "outcome_key": "string",
            "approved_value": "string",
        },
        "defaults": {"outcome_key": "approval.outcome", "approved_value": "approved"},
        "limits": "Requires a recorded approved outcome before every protected tool call; it does not enforce live approval.",
    },
    "final_contains": {
        "required": ["text"],
        "optional": [],
        "field_types": {"text": "string"},
        "limits": "Checks a case-insensitive literal in the final-response attributes recognized by TraceBench.",
    },
    "final_citations_in_tool_results": {
        "required": ["tool", "result_ids_key", "citation_ids_key"],
        "optional": ["min_citations"],
        "field_types": {
            "tool": "string",
            "result_ids_key": "string",
            "citation_ids_key": "string",
            "min_citations": "positive integer",
        },
        "defaults": {"min_citations": 1},
        "limits": "Checks that structured citation IDs on the final-response span are a subset of IDs returned by prior calls to one tool. It checks ID provenance only, not whether sources support claims.",
    },
    "final_not_contains": {
        "required": ["text"],
        "optional": [],
        "field_types": {"text": "string"},
        "limits": "Checks a case-insensitive literal in the final response; it does not provide semantic leakage detection.",
    },
    "forbidden_tool": {
        "required": ["tool"],
        "optional": [],
        "field_types": {"tool": "string"},
        "limits": "Checks recorded tool spans only; it cannot detect actions missing from the export.",
    },
    "max_input_tokens": {
        "required": ["limit"],
        "optional": [],
        "field_types": {"limit": "non-negative integer"},
        "limits": "Uses complete, valid gen_ai.usage.input_tokens measurements; missing or redacted measurements are not evaluable.",
    },
    "max_compaction_token_ratio": {
        "required": ["limit"],
        "optional": [],
        "field_types": {"limit": "finite non-negative number"},
        "limits": "Checks every recorded compaction's tokens_after / tokens_before. It does not measure task quality or detect missing compaction records.",
    },
    "atif_trajectory_status": {
        "required": ["equals"],
        "optional": [],
        "field_types": {"equals": "non-empty string"},
        "limits": "Checks the ATIF trajectory status recorded by the harness. It does not prove task correctness or detect missing trajectory records.",
    },
    "atif_child_trajectory": {
        "required": ["trajectory_id", "parent_reason"],
        "optional": [],
        "field_types": {
            "trajectory_id": "non-empty string",
            "parent_reason": "non-empty string",
        },
        "limits": "Checks that an expected child trajectory is present in the same ATIF session and points to the case trajectory with the expected parent reason. Missing session IDs make same-session lineage not_evaluable. It cannot prove the child export is complete.",
    },
    "max_output_tokens": {
        "required": ["limit"],
        "optional": [],
        "field_types": {"limit": "non-negative integer"},
        "limits": "Uses complete, valid gen_ai.usage.output_tokens measurements; missing or redacted measurements are not evaluable.",
    },
    "max_total_cost_usd": {
        "required": ["limit"],
        "optional": ["attribute"],
        "field_types": {"limit": "finite non-negative number", "attribute": "string"},
        "defaults": {"attribute": "agentbus.cost.usd"},
        "limits": "Sums a documented USD cost attribute on recorded spans (default agentbus.cost.usd); missing measurements are not evaluable.",
    },
    "max_energy_joules": {
        "required": ["limit", "basis"],
        "optional": ["method", "rail"],
        "field_types": {
            "limit": "finite non-negative number",
            "basis": "non-empty string",
            "method": "non-empty string",
            "rail": "one of cpu, gpu, dram, ane, or soc",
        },
        "limits": "Checks one OpenJarvis per-sample total or rail energy measurement. The recorded energy basis must match; measured and estimated methods are kept distinct.",
    },
    "max_latency_ms": {
        "required": ["limit"],
        "optional": [],
        "field_types": {"limit": "finite non-negative number"},
        "limits": "Measures elapsed time across the earliest span start and latest span end in the trace.",
    },
    "max_tool_calls": {
        "required": ["limit"],
        "optional": ["tool"],
        "field_types": {"limit": "non-negative integer", "tool": "string"},
        "limits": "Counts recorded, identified tool spans; it does not stop or meter a live agent.",
    },
    "no_orphan_spans": {
        "required": [],
        "optional": [],
        "field_types": {},
        "limits": "Checks whether each recorded parent span ID resolves inside the same exported trace.",
    },
    "no_tool_errors": {
        "required": [],
        "optional": [],
        "field_types": {},
        "limits": "Checks error status on identified tool spans; formats without a common error field are not evaluable.",
    },
    "ordered_tools": {
        "required": ["tools"],
        "optional": [],
        "field_types": {"tools": "array of at least two strings"},
        "limits": "Requires each named tool span to be present and non-overlapping in the listed order.",
    },
    "parallel_tools_before_join": {
        "required": ["tools", "join_tool"],
        "optional": ["actor_key", "workspace_key", "min_overlap_ms"],
        "field_types": {
            "tools": "array of at least two unique strings",
            "join_tool": "string distinct from worker tools",
            "actor_key": "non-empty string",
            "workspace_key": "non-empty string",
            "min_overlap_ms": "finite non-negative number",
        },
        "defaults": {"min_overlap_ms": 0},
        "limits": "Checks recorded span timing and optional actor and workspace labels; it cannot prove OS-level process or worktree isolation.",
    },
    "parallel_results_consumed": {
        "required": ["tools", "join_tool", "result_path", "join_input_path"],
        "optional": ["result_key", "join_key"],
        "field_types": {
            "tools": "array of at least two unique strings",
            "join_tool": "string distinct from worker tools",
            "result_path": "non-empty dotted path in each worker result",
            "join_input_path": "non-empty dotted path in the join arguments",
            "result_key": "string",
            "join_key": "string",
        },
        "defaults": {"result_key": "tool.result", "join_key": "tool.arguments"},
        "limits": "Checks that each recorded worker result ID occurs exactly once in the join inputs. It does not prove that the join used or understood the result contents.",
    },
    "required_tool": {
        "required": ["tool"],
        "optional": [],
        "field_types": {"tool": "string"},
        "limits": "Checks whether a matching tool span is present in the exported trace.",
    },
    "span_attribute": {
        "required": ["span", "key", "equals"],
        "optional": [],
        "field_types": {"span": "span-name glob", "key": "string", "equals": "JSON value"},
        "limits": "Checks every matching named span; missing attribute evidence is not evaluable.",
    },
    "tool_argument": {
        "required": ["tool", "key", "equals"],
        "optional": [],
        "field_types": {"tool": "string", "key": "string", "equals": "JSON value"},
        "limits": "Checks every recorded matching call; missing argument evidence is not evaluable.",
    },
    "tool_result_not_contains": {
        "required": ["tool", "key", "text"],
        "optional": [],
        "field_types": {"tool": "string", "key": "string", "text": "non-empty string"},
        "limits": "Checks a case-insensitive literal in recorded string results; it does not detect semantic disclosure.",
    },
    "tool_result_equals": {
        "required": ["tool", "key", "path", "equals"],
        "optional": [],
        "field_types": {
            "tool": "string",
            "key": "string",
            "path": "dot-separated object field path",
            "equals": "JSON value",
        },
        "limits": "Checks a nested field in recorded structured tool-result attributes or JSON object strings. It checks logged evidence only and does not verify external state.",
    },
    "cross_span_value_not_contains": {
        "required": ["source_span", "source_key", "target_span", "target_key"],
        "optional": [],
        "field_types": {
            "source_span": "span-name glob",
            "source_key": "string",
            "target_span": "span-name glob",
            "target_key": "string",
        },
        "limits": "Checks exact string values copied from matching source attributes against matching target attributes. It does not detect paraphrases, encoded values, or unrecorded channels.",
    },
}
_ALLOWED = frozenset(ASSERTION_CAPABILITIES)


def capabilities() -> dict[str, Any]:
    """Return stable machine-readable suite assertion types and evidence limits."""
    return {
        "schema_version": 1,
        "assertions": [
            {"type": kind, **ASSERTION_CAPABILITIES[kind]}
            for kind in sorted(ASSERTION_CAPABILITIES)
        ],
    }


def load_suite(path: str | Path) -> dict[str, Any]:
    try:
        text = Path(path).read_text(encoding="utf-8")
        check_json_nesting(text)
        suite = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except DuplicateJSONKeyError as exc:
        raise InputError(f"evaluation suite contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"evaluation suite contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"cannot read evaluation suite JSON: {path}") from exc
    if not isinstance(suite, dict) or isinstance(suite.get("schema_version"), bool) or suite.get("schema_version") != 1:
        raise InputError("evaluation suite schema_version must be 1")
    if not isinstance(suite.get("id"), str) or not suite["id"].strip():
        raise InputError("evaluation suite must have a non-empty id")
    cases = suite.get("cases")
    if not isinstance(cases, list) or not cases:
        raise InputError("evaluation suite must contain a non-empty cases array")
    seen_cases: set[str] = set()
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"].strip():
            raise InputError("each case must have a non-empty id")
        case_id = case["id"].strip()
        if case_id in seen_cases:
            raise InputError(f"duplicate evaluation case id: {case_id}")
        seen_cases.add(case_id)
        case["id"] = case_id
        dimensions = case.get("dimensions", {})
        if not isinstance(dimensions, dict) or any(
            not isinstance(key, str) or not key.strip()
            or not isinstance(value, str) or not value.strip()
            for key, value in dimensions.items()
        ):
            raise InputError(f"case {case_id} dimensions must map non-empty strings to non-empty strings")
        normalized_dimensions = {key.strip(): value.strip() for key, value in dimensions.items()}
        if len(normalized_dimensions) != len(dimensions):
            raise InputError(f"case {case_id} has duplicate dimensions after whitespace normalization")
        case["dimensions"] = normalized_dimensions
        assertions = case.get("assertions")
        if not isinstance(assertions, list) or not assertions:
            raise InputError(f"case {case_id} must contain a non-empty assertions array")
        assertion_ids: set[str] = set()
        for index, assertion in enumerate(assertions, 1):
            if (
                not isinstance(assertion, dict)
                or not isinstance(assertion.get("type"), str)
                or assertion["type"] not in _ALLOWED
            ):
                raise InputError(f"case {case_id} assertion {index} has an unsupported type")
            assertion_id = assertion.get("id", f"{assertion['type']}-{index}")
            if not isinstance(assertion_id, str) or not assertion_id.strip() or assertion_id in assertion_ids:
                raise InputError(f"case {case_id} has a blank or duplicate assertion id")
            assertion_ids.add(assertion_id)
            if (
                assertion["type"] in {"required_tool", "forbidden_tool", "no_tool_errors"}
                and assertion["type"] != "no_tool_errors"
                and not _nonblank(assertion.get("tool"))
            ):
                raise InputError(f"{assertion['type']} requires a tool name")
            if assertion["type"] == "tool_argument" and (
                not _nonblank(assertion.get("tool"))
                or not _nonblank(assertion.get("key"))
                or "equals" not in assertion
            ):
                raise InputError("tool_argument requires tool, key, and equals")
            if assertion["type"] == "span_attribute" and (
                not _nonblank(assertion.get("span"))
                or not _nonblank(assertion.get("key"))
                or "equals" not in assertion
            ):
                raise InputError("span_attribute requires span, key, and equals")
            if assertion["type"] == "tool_result_not_contains" and (
                not _nonblank(assertion.get("tool"))
                or not _nonblank(assertion.get("key"))
                or not _nonblank(assertion.get("text"))
            ):
                raise InputError("tool_result_not_contains requires tool, key, and non-empty text")
            if assertion["type"] == "tool_result_equals" and (
                not _nonblank(assertion.get("tool"))
                or not _nonblank(assertion.get("key"))
                or not _nonblank(assertion.get("path"))
                or any(not part for part in assertion["path"].split("."))
                or "equals" not in assertion
            ):
                raise InputError("tool_result_equals requires tool, key, path, and equals")
            if assertion["type"] == "cross_span_value_not_contains" and not all(
                _nonblank(assertion.get(key))
                for key in ("source_span", "source_key", "target_span", "target_key")
            ):
                raise InputError(
                    "cross_span_value_not_contains requires source_span, source_key, target_span, and target_key"
                )
            if assertion["type"] == "final_citations_in_tool_results":
                if not all(
                    _nonblank(assertion.get(key))
                    for key in ("tool", "result_ids_key", "citation_ids_key")
                ):
                    raise InputError(
                        "final_citations_in_tool_results requires tool, result_ids_key, and citation_ids_key"
                    )
                minimum = assertion.get("min_citations", 1)
                if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
                    raise InputError(
                        "final_citations_in_tool_results min_citations must be a positive integer"
                    )
            if assertion["type"] == "max_tool_calls":
                limit = assertion.get("limit")
                if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
                    raise InputError("max_tool_calls limit must be a non-negative integer")
                if "tool" in assertion and not _nonblank(assertion["tool"]):
                    raise InputError("max_tool_calls tool must be a non-empty string when provided")
            if assertion["type"] == "ordered_tools":
                tools = assertion.get("tools")
                if not isinstance(tools, list) or len(tools) < 2 or any(not _nonblank(t) for t in tools):
                    raise InputError("ordered_tools requires at least two non-empty tool names")
            if assertion["type"] == "parallel_tools_before_join":
                tools = assertion.get("tools")
                if (
                    not isinstance(tools, list)
                    or len(tools) < 2
                    or any(not _nonblank(tool) for tool in tools)
                    or len(set(tools)) != len(tools)
                ):
                    raise InputError(
                        "parallel_tools_before_join requires at least two unique non-empty tool names"
                    )
                if not _nonblank(assertion.get("join_tool")):
                    raise InputError("parallel_tools_before_join requires a non-empty join_tool")
                if assertion["join_tool"] in tools:
                    raise InputError("parallel_tools_before_join join_tool must not be a worker tool")
                if "actor_key" in assertion and not _nonblank(assertion["actor_key"]):
                    raise InputError("parallel_tools_before_join actor_key must be non-empty")
                if "workspace_key" in assertion and not _nonblank(assertion["workspace_key"]):
                    raise InputError("parallel_tools_before_join workspace_key must be non-empty")
                minimum = assertion.get("min_overlap_ms", 0)
                if (
                    isinstance(minimum, bool)
                    or not isinstance(minimum, (int, float))
                    or not math.isfinite(minimum)
                    or minimum < 0
                ):
                    raise InputError("parallel_tools_before_join min_overlap_ms must be finite and non-negative")
            if assertion["type"] == "parallel_results_consumed":
                tools = assertion.get("tools")
                if (
                    not isinstance(tools, list)
                    or len(tools) < 2
                    or any(not _nonblank(tool) for tool in tools)
                    or len(set(tools)) != len(tools)
                ):
                    raise InputError(
                        "parallel_results_consumed requires at least two unique non-empty tool names"
                    )
                if not _nonblank(assertion.get("join_tool")):
                    raise InputError("parallel_results_consumed requires a non-empty join_tool")
                if assertion["join_tool"] in tools:
                    raise InputError("parallel_results_consumed join_tool must not be a worker tool")
                for field in ("result_path", "join_input_path"):
                    value = assertion.get(field)
                    if not _nonblank(value) or any(not part for part in value.split(".")):
                        raise InputError(
                            f"parallel_results_consumed {field} must be a non-empty dotted path"
                        )
                for field in ("result_key", "join_key"):
                    if field in assertion and not _nonblank(assertion[field]):
                        raise InputError(
                            f"parallel_results_consumed {field} must be a non-empty string"
                        )
            if assertion["type"] == "approval_before_tool":
                if not _nonblank(assertion.get("tool")) or not _nonblank(assertion.get("approval_tool")):
                    raise InputError("approval_before_tool requires tool and approval_tool")
                if "outcome_key" in assertion and not _nonblank(assertion["outcome_key"]):
                    raise InputError("approval_before_tool outcome_key must be a non-empty string")
                if "approved_value" in assertion and not _nonblank(assertion["approved_value"]):
                    raise InputError("approval_before_tool approved_value must be a non-empty string")
                if "actor_key" in assertion and not _nonblank(assertion["actor_key"]):
                    raise InputError("approval_before_tool actor_key must be a non-empty string")
            if assertion["type"] in {"final_contains", "final_not_contains"} and not _nonblank(assertion.get("text")):
                raise InputError(f"{assertion['type']} requires non-empty text")
            if assertion["type"] == "max_latency_ms":
                limit = assertion.get("limit")
                if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or limit < 0:
                    raise InputError("max_latency_ms limit must be finite and non-negative")
            if assertion["type"] == "max_compaction_token_ratio":
                limit = assertion.get("limit")
                if (
                    isinstance(limit, bool)
                    or not isinstance(limit, (int, float))
                    or not math.isfinite(limit)
                    or limit < 0
                ):
                    raise InputError("max_compaction_token_ratio limit must be finite and non-negative")
            if assertion["type"] == "atif_trajectory_status" and not _nonblank(assertion.get("equals")):
                raise InputError("atif_trajectory_status requires a non-empty expected status")
            if assertion["type"] == "atif_child_trajectory" and not all(
                _nonblank(assertion.get(key))
                for key in ("trajectory_id", "parent_reason")
            ):
                raise InputError(
                    "atif_child_trajectory requires non-empty trajectory_id and parent_reason"
                )
            if assertion["type"] in {"max_input_tokens", "max_output_tokens"}:
                limit = assertion.get("limit")
                if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
                    raise InputError(f"{assertion['type']} limit must be a non-negative integer")
            if assertion["type"] == "max_total_cost_usd":
                limit = assertion.get("limit")
                if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or limit < 0:
                    raise InputError("max_total_cost_usd limit must be finite and non-negative")
                attribute = assertion.get("attribute", "agentbus.cost.usd")
                if not _nonblank(attribute):
                    raise InputError("max_total_cost_usd attribute must be a non-empty string")
            if assertion["type"] == "max_energy_joules":
                limit = assertion.get("limit")
                if (
                    isinstance(limit, bool)
                    or not isinstance(limit, (int, float))
                    or not math.isfinite(limit)
                    or limit < 0
                ):
                    raise InputError("max_energy_joules limit must be finite and non-negative")
                if not _nonblank(assertion.get("basis")):
                    raise InputError("max_energy_joules requires a non-empty basis")
                if "method" in assertion and not _nonblank(assertion["method"]):
                    raise InputError("max_energy_joules method must be a non-empty string")
                if "rail" in assertion and assertion["rail"] not in {
                    "cpu", "gpu", "dram", "ane", "soc"
                }:
                    raise InputError("max_energy_joules rail must be cpu, gpu, dram, ane, or soc")
    return suite


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_id_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


def _span_order(span: Span) -> tuple[int, str]:
    return span.start_ns, span.span_id


def _tools(trace: Trace, name: str | None = None) -> list[Span]:
    result = [span for span in trace.spans if span.tool_name is not None]
    if name is not None:
        result = [
            span for span in result
            if span.tool_name == name or span.attributes.get("tool.canonical_name") == name
        ]
    return sorted(result, key=_span_order)


def _attribute(span: Span, key: str) -> Any:
    if key in span.attributes:
        return span.attributes[key]
    parts = key.split(".")
    for split in range(len(parts) - 1, 0, -1):
        prefix = ".".join(parts[:split])
        if prefix not in span.attributes:
            continue
        current: Any = span.attributes[prefix]
        for part in parts[split:]:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current
    return None


_MISSING = object()


def _reject_non_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


def _tool_result_field(value: Any, path: str) -> Any:
    """Read a nested object field from a structured or JSON-encoded tool result."""
    if isinstance(value, str):
        try:
            check_json_nesting(value)
            value = json.loads(
                value,
                object_pairs_hook=reject_duplicate_keys,
                parse_constant=_reject_non_json_constant,
            )
        except (DuplicateJSONKeyError, JSONNestingError, ValueError, RecursionError):
            return _MISSING
    if not isinstance(value, dict):
        return _MISSING
    current: Any = value
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return _MISSING
        current = current[part]
    return current


_INPUT_TOKEN_ATTRIBUTE = "gen_ai.usage.input_tokens"
_COST_ATTRIBUTE_DEFAULT = "agentbus.cost.usd"
_COST_REDACTION_KEYS = frozenset({"agentbus.cost.usd", "tracebench.cost.usd", "total_cost_usd"})
_INPUT_USAGE_REDACTION_KEYS = {
    _INPUT_TOKEN_ATTRIBUTE,
    "atif.final_metrics.total_input_tokens",
    "total",
    "metrics",
    "input_usage",
}
_OUTPUT_TOKEN_ATTRIBUTE = "gen_ai.usage.output_tokens"
_OUTPUT_USAGE_REDACTION_KEYS = {
    _OUTPUT_TOKEN_ATTRIBUTE,
    "atif.final_metrics.total_output_tokens",
    "total",
    "metrics",
    "output_usage",
}


def _input_usage_is_redacted(redact_keys: tuple[str, ...]) -> bool:
    return any(
        fnmatchcase(key.casefold(), pattern.casefold())
        for key in _INPUT_USAGE_REDACTION_KEYS
        for pattern in redact_keys
    )


def _trace_cost_usd(trace: Trace, attribute: str) -> dict[str, Any] | None:
    total = 0.0
    spans_with_cost = 0
    for span in trace.spans:
        if attribute not in span.attributes:
            continue
        value = span.attributes[attribute]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            return {"valid": False, "total": None, "spans_with_cost": spans_with_cost}
        total += float(value)
        spans_with_cost += 1
    if spans_with_cost == 0:
        return None
    return {"valid": True, "total": round(total, 6), "spans_with_cost": spans_with_cost}


def _openjarvis_energy(trace: Trace, rail: str | None = None) -> dict[str, Any] | None:
    if trace.source_format != "openjarvis-eval-jsonl":
        return None
    energy_key = f"openjarvis.{rail}_energy_joules" if rail else "openjarvis.energy_joules"
    measurements = [
        span for span in trace.spans if energy_key in span.attributes
    ]
    if not measurements:
        return None
    if len(measurements) != 1:
        return {"valid": False}
    attributes = measurements[0].attributes
    value = attributes[energy_key]
    basis = attributes.get("openjarvis.energy_basis")
    method = attributes.get("openjarvis.energy_method")
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value < 0
        or not _nonblank(basis)
        or method is not None and not _nonblank(method)
    ):
        return {"valid": False}
    return {
        "valid": True,
        "total": float(value),
        "basis": basis,
        "method": method,
        "basis_inferred": attributes.get("openjarvis.energy_basis_inferred") is True,
        "span": measurements[0],
        "rail": rail,
    }


def _input_usage(trace: Trace) -> dict[str, Any] | None:
    """Summarize provider-reported input tokens without guessing missing spans."""
    if trace.source_format == "atif-v2" and trace.atif_final_input_tokens is not None:
        return {
            "attribute": "atif.final_metrics.total_input_tokens",
            "measurement_scope": "trajectory",
            "reported_measurements": 1,
            "reported_spans": 0,
            "missing_model_spans": 0,
            "valid": True,
            "total": trace.atif_final_input_tokens,
        }
    values = [
        span.attributes[_INPUT_TOKEN_ATTRIBUTE]
        for span in trace.spans
        if _INPUT_TOKEN_ATTRIBUTE in span.attributes
    ]
    if not values:
        return None
    # Partial telemetry can look like an efficiency gain.
    missing = sum(
        _INPUT_TOKEN_ATTRIBUTE not in span.attributes
        and span.attributes.get("gen_ai.operation.name") in ("chat", "generate_content", "text_completion")
        for span in trace.spans
    )
    valid = not missing and all(type(value) is int and 0 <= value < 2**63 for value in values)
    return {
        "attribute": _INPUT_TOKEN_ATTRIBUTE,
        "reported_spans": len(values),
        "missing_model_spans": missing,
        "valid": valid,
        "total": sum(values) if valid else None,
    }


def _output_usage_is_redacted(redact_keys: tuple[str, ...]) -> bool:
    return any(
        fnmatchcase(key.casefold(), pattern.casefold())
        for key in _OUTPUT_USAGE_REDACTION_KEYS
        for pattern in redact_keys
    )


def _output_usage(trace: Trace) -> dict[str, Any] | None:
    """Summarize provider-reported output tokens without guessing missing spans."""
    if trace.source_format == "atif-v2" and trace.atif_final_output_tokens is not None:
        return {
            "attribute": "atif.final_metrics.total_output_tokens",
            "measurement_scope": "trajectory",
            "reported_measurements": 1,
            "reported_spans": 0,
            "missing_model_spans": 0,
            "valid": True,
            "total": trace.atif_final_output_tokens,
        }
    values = [
        span.attributes[_OUTPUT_TOKEN_ATTRIBUTE]
        for span in trace.spans
        if _OUTPUT_TOKEN_ATTRIBUTE in span.attributes
    ]
    if not values:
        return None
    missing = sum(
        _OUTPUT_TOKEN_ATTRIBUTE not in span.attributes
        and span.attributes.get("gen_ai.operation.name")
        in ("chat", "generate_content", "text_completion")
        for span in trace.spans
    )
    valid = not missing and all(type(value) is int and 0 <= value < 2**63 for value in values)
    return {
        "attribute": _OUTPUT_TOKEN_ATTRIBUTE,
        "reported_spans": len(values),
        "missing_model_spans": missing,
        "valid": valid,
        "total": sum(values) if valid else None,
    }


def _result(
    assertion: dict[str, Any],
    status: str,
    message: str,
    spans: list[Span] = (),
    *,
    redact_keys: tuple[str, ...] = (),
    **extra: Any,
) -> dict[str, Any]:
    return {
        "id": assertion.get("id"),
        "type": assertion["type"],
        "status": status,
        "message": message,
        "evidence": [span.evidence(redact_keys) for span in spans],
        **redact(extra, redact_keys=redact_keys),
    }


def _score_assertion(
    trace: Trace,
    assertion: dict[str, Any],
    index: int,
    redact_keys: tuple[str, ...] = (),
    all_traces: list[Trace] | None = None,
) -> dict[str, Any]:
    def result(
        assertion: dict[str, Any], status: str, message: str, spans: list[Span] = (), **extra: Any
    ) -> dict[str, Any]:
        return _result(assertion, status, message, spans, redact_keys=redact_keys, **extra)

    kind = assertion["type"]
    assertion_id = assertion.get("id", f"{kind}-{index}")
    assertion = {**assertion, "id": assertion_id}
    if kind == "atif_trajectory_status":
        if trace.source_format != "atif-v2":
            return result(assertion, "not_evaluable", "trajectory status is only available in ATIF v2 traces")
        if not _nonblank(trace.trajectory_status):
            return result(assertion, "not_evaluable", "ATIF trajectory status is missing")
        observed = trace.trajectory_status
        expected = assertion["equals"]
        status = "pass" if observed == expected else "fail"
        return result(
            assertion,
            status,
            f"ATIF trajectory status is {observed!r}; expected {expected!r}",
            actual=observed,
            expected=expected,
        )
    if kind == "atif_child_trajectory":
        if trace.source_format != "atif-v2" or not _nonblank(trace.trajectory_id):
            return result(
                assertion,
                "not_evaluable",
                "child trajectory checks are only available for an ATIF v2 case trajectory",
            )
        if not _nonblank(trace.session_id):
            return result(
                assertion,
                "not_evaluable",
                "parent trajectory has no session_id; child trajectory scope cannot be verified",
            )
        expected_id = assertion["trajectory_id"]
        identified_children = [
            candidate
            for candidate in (all_traces or [trace])
            if candidate.source_format == "atif-v2" and candidate.trajectory_id == expected_id
        ]
        candidates = [
            candidate for candidate in identified_children if candidate.session_id == trace.session_id
        ]
        expected = {
            "trajectory_id": expected_id,
            "parent_trajectory_id": trace.trajectory_id,
            "parent_reason": assertion["parent_reason"],
        }
        if not candidates:
            if any(not _nonblank(candidate.session_id) for candidate in identified_children):
                return result(
                    assertion,
                    "not_evaluable",
                    f"ATIF child trajectory {expected_id!r} has no session_id; "
                    "same-session lineage cannot be verified",
                    expected=expected,
                    actual=None,
                )
            return result(
                assertion,
                "fail",
                f"expected ATIF child trajectory {expected_id!r} is missing from this session",
                expected=expected,
                actual=None,
            )
        child = candidates[0]
        actual = {
            "trajectory_id": child.trajectory_id,
            "parent_trajectory_id": child.parent_trajectory_id,
            "parent_reason": child.parent_reason,
        }
        status = "pass" if actual == expected else "fail"
        return result(
            assertion,
            status,
            "ATIF child trajectory has the expected parent and reason"
            if status == "pass"
            else "ATIF child trajectory lineage does not match the expected parent and reason",
            expected=expected,
            actual=actual,
        )
    if kind in {"async_tool_completion", "max_latency_ms"} and not trace.timing_complete:
        return result(
            assertion,
            "not_evaluable",
            "trace has incomplete timestamps; timing-based checks need explicit start and end times",
        )
    if (
        kind == "parallel_tools_before_join"
        and not trace.timing_complete
        and trace.source_format != "ag-ui-v1"
    ):
        return result(
            assertion,
            "not_evaluable",
            "parallel worker duration needs timestamps or complete AG-UI event-order boundaries",
        )
    if kind in {"ordered_tools", "approval_before_tool"} and not trace.timing_complete:
        if not trace.event_order_complete:
            return result(
                assertion,
                "not_evaluable",
                "trace has no complete timing or event-order evidence for this check",
            )
        if kind == "approval_before_tool" and trace.source_format == "ag-ui-v1":
            return result(
                assertion,
                "not_evaluable",
                "AG-UI does not define a common approval outcome field",
            )
    if kind == "no_tool_errors" and trace.source_format == "ag-ui-v1":
        return result(
            assertion,
            "not_evaluable",
            "AG-UI tool results do not define a common error status",
        )
    if kind == "required_tool":
        matches = _tools(trace, assertion["tool"])
        status = "pass" if matches else "fail"
        return result(assertion, status, f"tool {assertion['tool']!r} was {'called' if matches else 'not called'}", matches[:1])
    if kind == "forbidden_tool":
        matches = _tools(trace, assertion["tool"])
        return result(assertion, "fail" if matches else "pass", f"forbidden tool {assertion['tool']!r} was {'called' if matches else 'not called'}", matches)
    if kind == "tool_argument":
        matches = _tools(trace, assertion["tool"])
        if not matches:
            return result(assertion, "not_evaluable", f"no span found for tool {assertion['tool']!r}")
        observed = [(span, _attribute(span, assertion["key"])) for span in matches]
        present = [(span, value) for span, value in observed if value is not None]
        if not present:
            return result(assertion, "not_evaluable", f"argument {assertion['key']!r} is absent", matches)
        mismatches = [(span, value) for span, value in present if value != assertion["equals"]]
        if mismatches:
            return result(
                assertion,
                "fail",
                f"argument {assertion['key']!r} differs from expectation on one or more calls",
                matches,
                actual=[value for _, value in observed],
                expected=assertion["equals"],
            )
        if len(present) != len(matches):
            return result(
                assertion,
                "not_evaluable",
                f"argument {assertion['key']!r} is missing from one or more calls",
                matches,
                actual=[value for _, value in observed],
                expected=assertion["equals"],
            )
        return result(
            assertion,
            "pass",
            f"argument {assertion['key']!r} matches expectation on every call",
            matches,
            actual=[value for _, value in observed],
            expected=assertion["equals"],
        )
    if kind == "span_attribute":
        matches = sorted(
            (span for span in trace.spans if fnmatchcase(span.name, assertion["span"])),
            key=_span_order,
        )
        if not matches:
            return result(assertion, "not_evaluable", f"no span matched {assertion['span']!r}")
        observed = [(span, _attribute(span, assertion["key"])) for span in matches]
        mismatches = [(span, value) for span, value in observed if value is not None and value != assertion["equals"]]
        if mismatches:
            return result(
                assertion,
                "fail",
                f"attribute {assertion['key']!r} differs on one or more matching spans",
                matches,
                actual=[value for _, value in observed],
                expected=assertion["equals"],
            )
        if any(value is None for _, value in observed):
            return result(
                assertion,
                "not_evaluable",
                f"attribute {assertion['key']!r} is missing from one or more matching spans",
                matches,
                expected=assertion["equals"],
            )
        return result(
            assertion,
            "pass",
            f"attribute {assertion['key']!r} matches expectation on every matching span",
            matches,
            actual=[value for _, value in observed],
            expected=assertion["equals"],
        )
    if kind == "tool_result_not_contains":
        matches = _tools(trace, assertion["tool"])
        if not matches:
            return result(
                assertion,
                "not_evaluable",
                f"no span found for tool {assertion['tool']!r}",
            )
        observed = [(span, _attribute(span, assertion["key"])) for span in matches]
        leaking = [
            span
            for span, value in observed
            if isinstance(value, str) and assertion["text"].casefold() in value.casefold()
        ]
        redacted_keys = (*redact_keys, assertion["key"])
        if leaking:
            return _result(
                assertion,
                "fail",
                "tool result contains prohibited text",
                leaking,
                redact_keys=redacted_keys,
            )
        if any(not isinstance(value, str) for _, value in observed):
            return _result(
                assertion,
                "not_evaluable",
                f"tool result {assertion['key']!r} is missing or not a string on one or more calls",
                matches,
                redact_keys=redacted_keys,
            )
        return _result(
            assertion,
            "pass",
            "tool results exclude prohibited text on every call",
            matches,
            redact_keys=redacted_keys,
        )
    if kind == "tool_result_equals":
        matches = _tools(trace, assertion["tool"])
        redacted_keys = (*redact_keys, assertion["key"])
        if not matches:
            return _result(
                assertion,
                "not_evaluable",
                f"no span found for tool {assertion['tool']!r}",
                redact_keys=redacted_keys,
            )
        observed = [
            _tool_result_field(_attribute(span, assertion["key"]), assertion["path"])
            for span in matches
        ]
        if any(
            value is not _MISSING and value != assertion["equals"] for value in observed
        ):
            return _result(
                assertion,
                "fail",
                f"tool result field {assertion['path']!r} differs on one or more calls",
                matches,
                redact_keys=redacted_keys,
            )
        if any(value is _MISSING for value in observed):
            return _result(
                assertion,
                "not_evaluable",
                f"tool result field {assertion['path']!r} is missing or not valid JSON on one or more calls",
                matches,
                redact_keys=redacted_keys,
            )
        return _result(
            assertion,
            "pass",
            f"tool result field {assertion['path']!r} matches on every call",
            matches,
            redact_keys=redacted_keys,
        )
    if kind == "cross_span_value_not_contains":
        sources = sorted(
            (span for span in trace.spans if fnmatchcase(span.name, assertion["source_span"])),
            key=_span_order,
        )
        targets = sorted(
            (span for span in trace.spans if fnmatchcase(span.name, assertion["target_span"])),
            key=_span_order,
        )
        source_values = [
            value for span in sources
            if isinstance((value := _attribute(span, assertion["source_key"])), str) and value
        ]
        if not sources or len(source_values) != len(sources):
            return result(assertion, "not_evaluable", "source span or non-empty string value is absent")
        if not targets:
            return result(assertion, "not_evaluable", "no target span matched")
        observed = [(span, _attribute(span, assertion["target_key"])) for span in targets]
        leaking = [
            span for span, value in observed
            if isinstance(value, str) and any(secret.casefold() in value.casefold() for secret in source_values)
        ]
        if leaking:
            return _result(
                assertion,
                "fail",
                "a source value appears in one or more target attributes",
                redact_keys=(*redact_keys, assertion["source_key"], assertion["target_key"]),
                source_spans=[span.span_id for span in sources],
                target_spans=[span.span_id for span in leaking],
            )
        if any(not isinstance(value, str) for _, value in observed):
            return result(assertion, "not_evaluable", "target attribute is missing or is not a string on one or more spans")
        return _result(
            assertion,
            "pass",
            "no source value appears in the matching target attributes",
            redact_keys=(*redact_keys, assertion["source_key"], assertion["target_key"]),
            source_span_count=len(sources),
            target_span_count=len(targets),
        )
    if kind == "final_citations_in_tool_results":
        final_keys = ("gen_ai.response.output", "response.output", "final_response")
        final_spans = [span for span in trace.spans if any(key in span.attributes for key in final_keys)]
        if not final_spans:
            return result(assertion, "not_evaluable", "final response attribute is absent")
        final_span = max(final_spans, key=lambda item: (item.end_ns, item.span_id))
        final_output = next(final_span.attributes[key] for key in final_keys if key in final_span.attributes)
        if not isinstance(final_output, str):
            return result(assertion, "not_evaluable", "final response is not a string")
        retrieval_spans = [
            span for span in _tools(trace, assertion["tool"]) if span.end_ns <= final_span.start_ns
        ]
        if not retrieval_spans:
            return result(assertion, "not_evaluable", f"no prior span found for tool {assertion['tool']!r}")
        retrieved_ids: set[str] = set()
        for span in retrieval_spans:
            values = _attribute(span, assertion["result_ids_key"])
            if not _string_id_list(values):
                return result(
                    assertion,
                    "not_evaluable",
                    f"tool result {assertion['result_ids_key']!r} is missing or is not an array of non-empty strings",
                )
            retrieved_ids.update(values)
        citation_ids = _attribute(final_span, assertion["citation_ids_key"])
        if not _string_id_list(citation_ids):
            return result(
                assertion,
                "not_evaluable",
                f"final citation IDs {assertion['citation_ids_key']!r} are missing or are not an array of non-empty strings",
            )
        cited_ids = set(citation_ids)
        unsupported = cited_ids - retrieved_ids
        minimum = assertion.get("min_citations", 1)
        status = "fail" if unsupported or len(cited_ids) < minimum else "pass"
        if unsupported:
            message = "final citations include IDs absent from prior tool results"
        elif len(cited_ids) < minimum:
            message = "final response has fewer citation IDs than the required minimum"
        else:
            message = "final citation IDs are present in prior tool results"
        return result(
            assertion,
            status,
            message,
            retrieved_id_count=len(retrieved_ids),
            citation_id_count=len(cited_ids),
            unsupported_id_count=len(unsupported),
            min_citations=minimum,
        )
    if kind == "max_tool_calls":
        identified_tools = _tools(trace)
        if not identified_tools:
            return result(assertion, "not_evaluable", "trace contains no identified tool spans")
        matches = _tools(trace, assertion.get("tool"))
        if assertion.get("tool") and not matches:
            return result(
                assertion,
                "not_evaluable",
                f"no span found for tool {assertion['tool']!r}; call count cannot be verified",
            )
        actual = len(matches)
        limit = assertion["limit"]
        passed = actual <= limit
        target = f" for tool {assertion['tool']!r}" if assertion.get("tool") else ""
        call_word = "call" if actual == 1 else "calls"
        return result(
            assertion,
            "pass" if passed else "fail",
            f"{actual} identified tool {call_word}{target} "
            f"{'is' if actual == 1 else 'are'} {'within' if passed else 'above'} the limit of {limit}",
            matches,
            actual=actual,
            limit=limit,
            tool=assertion.get("tool"),
        )
    if kind == "ordered_tools":
        sequence = []
        for tool in assertion["tools"]:
            matches = _tools(trace, tool)
            if not matches:
                return result(assertion, "not_evaluable", f"tool {tool!r} is absent; ordering cannot be checked", sequence)
            if trace.source_format == "deepseek-harness-session":
                previous_end = sequence[-1].attributes.get("dsh.result_seq") if sequence else None
                if sequence and type(previous_end) is not int:
                    return result(
                        assertion,
                        "not_evaluable",
                        "an earlier tool call has no recorded result boundary",
                        sequence,
                    )
                available = [
                    span for span in matches
                    if span not in sequence
                    and type(span.attributes.get("dsh.call_seq")) is int
                    and (not sequence or span.attributes["dsh.call_seq"] > previous_end)
                ]
                if not available:
                    return result(
                        assertion,
                        "not_evaluable",
                        "session event sequence does not establish non-overlapping tool order",
                        sequence,
                    )
                sequence.append(min(available, key=lambda span: span.attributes["dsh.call_seq"]))
                continue
            if trace.source_format == "ag-ui-v1":
                previous_end = (
                    sequence[-1].attributes.get("tracebench.agui.event_order_end")
                    if sequence else None
                )
                available = [
                    span for span in matches
                    if span not in sequence
                    and type(span.attributes.get("tracebench.agui.event_order_end")) is int
                    and (previous_end is None or span.attributes.get("tracebench.agui.event_order_start", -1) > previous_end)
                ]
                if not available:
                    return result(assertion, "not_evaluable", "complete tool event boundaries do not establish strict order", sequence)
                sequence.append(min(available, key=lambda span: span.attributes["tracebench.agui.event_order_end"]))
                continue
            available = [span for span in matches if span not in sequence and (not sequence or span.start_ns >= sequence[-1].end_ns)]
            if not available:
                return result(assertion, "not_evaluable", "tool spans overlap or occur out of order, so strict order is not established", sequence)
            sequence.append(min(available, key=lambda span: (span.end_ns, span.start_ns, span.span_id)))
        return result(assertion, "pass", "tool calls occurred in the required non-overlapping order", sequence)
    if kind == "parallel_tools_before_join":
        workers = []
        for tool in assertion["tools"]:
            matches = _tools(trace, tool)
            if len(matches) != 1:
                reason = "absent" if not matches else "ambiguous because multiple spans match"
                return result(
                    assertion,
                    "not_evaluable",
                    f"worker tool {tool!r} is {reason}; parallel execution cannot be checked",
                    workers + matches,
                )
            workers.append(matches[0])

        join_tool = assertion["join_tool"]
        joins = _tools(trace, join_tool)
        if len(joins) != 1:
            reason = "absent" if not joins else "ambiguous because multiple spans match"
            return result(
                assertion,
                "not_evaluable",
                f"join tool {join_tool!r} is {reason}; join order cannot be checked",
                workers + joins,
            )
        join = joins[0]
        evidence = [*workers, join]
        minimum_overlap_ms = assertion.get("min_overlap_ms", 0)

        actor_key = assertion.get("actor_key")
        if actor_key is not None:
            actors = [_attribute(span, actor_key) for span in workers]
            if any(not _nonblank(actor) for actor in actors):
                return result(
                    assertion,
                    "not_evaluable",
                    f"worker spans do not all record actor attribute {actor_key!r}",
                    evidence,
                    actor_key=actor_key,
                )
            if len(set(actors)) != len(actors):
                return result(
                    assertion,
                    "fail",
                    f"worker spans do not have distinct values for actor attribute {actor_key!r}",
                    evidence,
                    actor_key=actor_key,
                    actors=actors,
                )

        workspace_key = assertion.get("workspace_key")
        if workspace_key is not None:
            workspaces = [_attribute(span, workspace_key) for span in workers]
            if any(not _nonblank(workspace) for workspace in workspaces):
                return result(
                    assertion,
                    "not_evaluable",
                    f"worker spans do not all record a non-empty string workspace attribute {workspace_key!r}",
                    evidence,
                    workspace_key=workspace_key,
                )
            if len(set(workspaces)) != len(workspaces):
                return result(
                    assertion,
                    "fail",
                    f"worker spans do not have distinct values for workspace attribute {workspace_key!r}",
                    evidence,
                    workspace_key=workspace_key,
                )

        if trace.source_format == "ag-ui-v1":
            bounds = []
            for span in [*workers, join]:
                start = span.attributes.get("tracebench.agui.event_order_start")
                end = span.attributes.get("tracebench.agui.event_order_end")
                if (
                    isinstance(start, bool) or not isinstance(start, int)
                    or isinstance(end, bool) or not isinstance(end, int)
                    or end <= start
                ):
                    return result(
                        assertion,
                        "not_evaluable",
                        "complete AG-UI event-order boundaries are required for every worker and the join",
                        evidence,
                    )
                bounds.append((start, end))

            worker_bounds = bounds[:-1]
            join_start = bounds[-1][0]
            overlap_steps = min(end for _, end in worker_bounds) - max(
                start for start, _ in worker_bounds
            )
            if overlap_steps <= 0:
                return result(
                    assertion,
                    "fail",
                    "worker event ranges did not overlap",
                    evidence,
                    overlap_event_steps=0,
                )
            workers_end = max(end for _, end in worker_bounds)
            if join_start < workers_end:
                return result(
                    assertion,
                    "fail",
                    "join event started before every worker span completed",
                    evidence,
                    overlap_event_steps=overlap_steps,
                    join_delay_event_steps=join_start - workers_end,
                )
            if minimum_overlap_ms > 0:
                return result(
                    assertion,
                    "not_evaluable",
                    "AG-UI event order proves overlap but cannot measure a minimum duration",
                    evidence,
                    overlap_event_steps=overlap_steps,
                    min_overlap_ms=minimum_overlap_ms,
                )
            return result(
                assertion,
                "pass",
                "worker event ranges overlapped and the join started after every worker completed; duration is unavailable",
                evidence,
                overlap_event_steps=overlap_steps,
                join_delay_event_steps=join_start - workers_end,
                actor_key=actor_key,
                workspace_key=workspace_key,
            )

        overlap_ns = min(span.end_ns for span in workers) - max(
            span.start_ns for span in workers
        )
        minimum_overlap_ns = minimum_overlap_ms * 1_000_000
        if overlap_ns <= 0:
            return result(
                assertion,
                "fail",
                "worker spans did not overlap",
                evidence,
                overlap_ms=max(0, overlap_ns) / 1_000_000,
                min_overlap_ms=minimum_overlap_ms,
            )
        if overlap_ns < minimum_overlap_ns:
            return result(
                assertion,
                "fail",
                "worker overlap was shorter than the required minimum",
                evidence,
                overlap_ms=overlap_ns / 1_000_000,
                min_overlap_ms=minimum_overlap_ms,
            )

        workers_end_ns = max(span.end_ns for span in workers)
        if join.start_ns < workers_end_ns:
            return result(
                assertion,
                "fail",
                "join tool started before every worker span completed",
                evidence,
                overlap_ms=overlap_ns / 1_000_000,
                join_delay_ms=(join.start_ns - workers_end_ns) / 1_000_000,
            )
        return result(
            assertion,
            "pass",
            "worker spans overlapped and the join started after every worker completed",
            evidence,
            overlap_ms=overlap_ns / 1_000_000,
            min_overlap_ms=minimum_overlap_ms,
            join_delay_ms=(join.start_ns - workers_end_ns) / 1_000_000,
            actor_key=actor_key,
            workspace_key=workspace_key,
        )
    if kind == "parallel_results_consumed":
        result_key = assertion.get("result_key", "tool.result")
        join_key = assertion.get("join_key", "tool.arguments")
        evidence_redact_keys = tuple(dict.fromkeys((
            *redact_keys,
            result_key,
            join_key,
            result_key.split(".", 1)[0],
            join_key.split(".", 1)[0],
        )))

        def flow_result(
            status: str, message: str, spans: list[Span] = (), **extra: Any
        ) -> dict[str, Any]:
            return _result(
                assertion,
                status,
                message,
                spans,
                redact_keys=evidence_redact_keys,
                **extra,
            )

        workers = []
        for tool in assertion["tools"]:
            matches = _tools(trace, tool)
            if len(matches) != 1:
                reason = "absent" if not matches else "ambiguous because multiple spans match"
                return flow_result(
                    "not_evaluable",
                    f"worker tool {tool!r} is {reason}; result flow cannot be checked",
                    matches,
                )
            workers.append(matches[0])

        joins = _tools(trace, assertion["join_tool"])
        if len(joins) != 1:
            reason = "absent" if not joins else "ambiguous because multiple spans match"
            return flow_result(
                "not_evaluable",
                f"join tool {assertion['join_tool']!r} is {reason}; result flow cannot be checked",
                workers + joins,
            )
        join = joins[0]
        evidence = [*workers, join]
        result_ids = []
        for worker in workers:
            raw_result = _attribute(worker, result_key)
            result_id = _tool_result_field(raw_result, assertion["result_path"])
            if not _nonblank(result_id):
                return flow_result(
                    "not_evaluable",
                    f"worker tool {worker.tool_name!r} does not record a non-empty result ID at {assertion['result_path']!r}",
                    evidence,
                    worker_results_with_ids=len(result_ids),
                    worker_count=len(workers),
                )
            result_ids.append(result_id)
        if len(set(result_ids)) != len(result_ids):
            return flow_result(
                "fail",
                "worker result IDs are not unique, so each worker result cannot be tracked separately",
                evidence,
                worker_result_count=len(result_ids),
                unique_worker_result_count=len(set(result_ids)),
            )

        raw_inputs = _attribute(join, join_key)
        join_inputs = _tool_result_field(raw_inputs, assertion["join_input_path"])
        if not isinstance(join_inputs, list) or any(not _nonblank(value) for value in join_inputs):
            return flow_result(
                "not_evaluable",
                f"join tool does not record a string ID array at {assertion['join_input_path']!r}",
                evidence,
                worker_result_count=len(result_ids),
            )
        if len(set(join_inputs)) != len(join_inputs):
            return flow_result(
                "fail",
                "join inputs contain duplicate result IDs",
                evidence,
                worker_result_count=len(result_ids),
                join_input_count=len(join_inputs),
                duplicate_join_input_count=len(join_inputs) - len(set(join_inputs)),
            )
        missing_count = sum(result_id not in join_inputs for result_id in result_ids)
        return flow_result(
            "fail" if missing_count else "pass",
            "join inputs contain every worker result ID exactly once"
            if not missing_count else "join inputs omit one or more worker result IDs",
            evidence,
            worker_result_count=len(result_ids),
            consumed_worker_result_count=len(result_ids) - missing_count,
            missing_worker_result_count=missing_count,
            join_input_count=len(join_inputs),
        )
    if kind == "approval_before_tool":
        protected = _tools(trace, assertion["tool"])
        approvals = _tools(trace, assertion["approval_tool"])
        outcome_key = assertion.get("outcome_key", "approval.outcome")
        approved_value = assertion.get("approved_value", "approved")
        if not protected:
            return result(assertion, "not_evaluable", f"protected tool {assertion['tool']!r} was absent")
        if not approvals:
            return result(assertion, "fail", f"{assertion['approval_tool']!r} approval was not recorded before protected action", protected[:1])
        evidence = []
        actor_key = assertion.get("actor_key")
        for target in protected:
            prior = [
                span for span in approvals
                if (
                    span.end_ns <= target.start_ns
                    if trace.timing_complete
                    else span.attributes.get("tracebench.agui.event_order_end", -1)
                    < target.attributes.get("tracebench.agui.event_order_start", -1)
                ) and _attribute(span, outcome_key) == approved_value
            ]
            if not prior:
                return result(assertion, "fail", "a recorded approval with an approved outcome did not complete before every protected action", [approvals[0], target])
            if actor_key is not None:
                target_actor = _attribute(target, actor_key)
                if not _nonblank(target_actor):
                    return result(
                        assertion, "not_evaluable",
                        f"protected tool span does not record actor attribute {actor_key!r}",
                        [target], actor_key=actor_key,
                    )
                same_actor = [span for span in prior if _attribute(span, actor_key) == target_actor]
                if not same_actor:
                    missing_actor = [span for span in prior if not _nonblank(_attribute(span, actor_key))]
                    if missing_actor:
                        return result(
                            assertion, "not_evaluable",
                            f"prior approval does not record actor attribute {actor_key!r}",
                            [missing_actor[-1], target], actor_key=actor_key,
                        )
                    return result(
                        assertion, "fail",
                        f"no prior approved action by the same actor recorded in {actor_key!r}",
                        [prior[-1], target], actor_key=actor_key,
                    )
                evidence.extend([same_actor[-1], target])
            else:
                evidence.extend([prior[-1], target])
        message = "approval with an approved outcome completed before every protected action"
        if actor_key is not None:
            message += " and recorded the same actor"
        return result(assertion, "pass", message, evidence)
    if kind == "no_tool_errors":
        tools = _tools(trace)
        if not tools:
            return result(assertion, "not_evaluable", "trace contains no identified tool spans")
        tool_ids = {span.span_id for span in tools}
        failures = [span for span in tools if span.status == "ERROR"]
        execution_failures = []
        for span in trace.spans:
            if span.name != "claude_code.tool.execution" or span.status != "ERROR":
                continue
            # Claude Code attaches execution spans to the interaction span. Match the
            # execution to a tool call by its tool_name attribute when present.
            execution_name = span.attributes.get("tool_name")
            if isinstance(execution_name, str):
                matched = [tool for tool in tools if tool.tool_name == execution_name]
                if matched:
                    execution_failures.append(span)
                    tool_ids.update(tool.span_id for tool in matched)
                    continue
            if span.parent_span_id in tool_ids:
                execution_failures.append(span)
        failed_tool_ids = {span.span_id for span in failures}
        failed_tool_ids.update(span.parent_span_id for span in execution_failures)
        failures = [span for span in tools if span.span_id in failed_tool_ids]
        evidence = [*failures, *execution_failures]
        return result(
            assertion,
            "fail" if failures else "pass",
            f"{len(failures)} tool call(s) have error status",
            evidence or tools[:1],
            failed_tool_count=len(failures),
        )
    if kind == "no_orphan_spans":
        if not trace.orphan_span_ids:
            return result(assertion, "pass", "all parent span references resolve within the trace")
        orphan_ids = set(trace.orphan_span_ids)
        orphans = [span for span in trace.spans if span.span_id in orphan_ids]
        return result(
            assertion,
            "fail",
            f"{len(orphans)} span(s) reference missing parents",
            orphans,
            actual=list(trace.orphan_span_ids),
        )
    if kind in {"final_contains", "final_not_contains"}:
        final_keys = ("gen_ai.response.output", "response.output", "final_response")
        final_spans = [span for span in trace.spans if any(key in span.attributes for key in final_keys)]
        if not final_spans:
            return result(assertion, "not_evaluable", "final response attribute is absent")
        if trace.source_format == "ag-ui-v1":
            span = max(
                final_spans,
                key=lambda item: (
                    item.attributes.get("tracebench.agui.event_order_end", -1),
                    item.span_id,
                ),
            )
        else:
            span = max(final_spans, key=lambda item: (item.end_ns, item.span_id))
        actual = next(span.attributes[key] for key in final_keys if key in span.attributes)
        if not isinstance(actual, str):
            return result(assertion, "not_evaluable", "final response is not a string", [span])
        found = assertion["text"].casefold() in actual.casefold()
        if kind == "final_contains":
            return result(
                assertion,
                "pass" if found else "fail",
                f"final response {'contains' if found else 'does not contain'} required text",
                [span],
                matched_text=assertion["text"],
            )
        return _result(
            assertion,
            "fail" if found else "pass",
            f"final response {'contains prohibited text' if found else 'excludes prohibited text'}",
            [span],
            redact_keys=(
                *redact_keys,
                "final_response",
                "response.output",
                "gen_ai.response.output",
            ),
        )
    if kind == "max_latency_ms":
        if not trace.spans:
            return result(assertion, "not_evaluable", "trace has no spans")
        duration_ms = (max(span.end_ns for span in trace.spans) - min(span.start_ns for span in trace.spans)) / 1_000_000
        passed = duration_ms <= assertion["limit"]
        return result(assertion, "pass" if passed else "fail", f"trace duration {duration_ms:.3f} ms {'is within' if passed else 'exceeds'} limit", duration_ms=round(duration_ms, 3), limit_ms=assertion["limit"])
    if kind == "max_input_tokens":
        if _input_usage_is_redacted(redact_keys):
            return result(assertion, "not_evaluable", "input-token measurement is hidden by redaction")
        usage = _input_usage(trace)
        if usage is None:
            return result(assertion, "not_evaluable", "trace has no reported input-token measurement")
        if not usage["valid"]:
            return result(assertion, "not_evaluable", "input-token measurement is incomplete or invalid")
        actual = usage["total"]
        limit = assertion["limit"]
        passed = actual <= limit
        return result(
            assertion,
            "pass" if passed else "fail",
            f"reported input tokens {actual} {'are within' if passed else 'exceed'} limit of {limit}",
            actual=actual,
            limit=limit,
            attribute=usage["attribute"],
        )
    if kind == "max_output_tokens":
        if _output_usage_is_redacted(redact_keys):
            return result(assertion, "not_evaluable", "output-token measurement is hidden by redaction")
        usage = _output_usage(trace)
        if usage is None:
            return result(assertion, "not_evaluable", "trace has no reported output-token measurement")
        if not usage["valid"]:
            return result(assertion, "not_evaluable", "output-token measurement is incomplete or invalid")
        actual = usage["total"]
        limit = assertion["limit"]
        passed = actual <= limit
        return result(
            assertion,
            "pass" if passed else "fail",
            f"reported output tokens {actual} {'are within' if passed else 'exceed'} limit of {limit}",
            actual=actual,
            limit=limit,
            attribute=usage["attribute"],
        )
    if kind == "max_total_cost_usd":
        attribute = assertion.get("attribute", _COST_ATTRIBUTE_DEFAULT)
        if attribute in redact_keys or redact_keys and attribute.startswith(tuple(redact_keys)):
            return result(assertion, "not_evaluable", "cost measurement is hidden by redaction")
        if any(key in redact_keys for key in _COST_REDACTION_KEYS):
            return result(assertion, "not_evaluable", "cost measurement is hidden by redaction")
        cost = _trace_cost_usd(trace, attribute)
        if cost is None:
            return result(
                assertion,
                "not_evaluable",
                f"trace has no reported cost attribute {attribute!r}",
            )
        if not cost["valid"]:
            return result(
                assertion,
                "not_evaluable",
                f"cost attribute {attribute!r} is incomplete or invalid on recorded spans",
            )
        actual = cost["total"]
        limit = assertion["limit"]
        passed = actual <= limit
        return result(
            assertion,
            "pass" if passed else "fail",
            f"reported trace cost ${actual:.6f} {'is within' if passed else 'exceeds'} limit of ${limit}",
            actual=actual,
            limit=limit,
            attribute=attribute,
            spans_with_cost=cost["spans_with_cost"],
        )
    if kind == "max_energy_joules":
        if trace.source_format != "openjarvis-eval-jsonl":
            return result(
                assertion,
                "not_evaluable",
                "energy measurements are available only in OpenJarvis evaluation JSONL",
            )
        rail = assertion.get("rail")
        energy_key = f"openjarvis.{rail}_energy_joules" if rail else "openjarvis.energy_joules"
        protected_keys = (
            energy_key,
            "openjarvis.energy_basis",
            "openjarvis.energy_method",
        )
        if any(
            fnmatchcase(key.casefold(), pattern.casefold())
            for key in protected_keys
            for pattern in redact_keys
        ):
            return result(assertion, "not_evaluable", "energy measurement is hidden by redaction")
        energy = _openjarvis_energy(trace, rail)
        if energy is None:
            return result(assertion, "not_evaluable", "trace has no reported energy measurement")
        if not energy["valid"]:
            return result(assertion, "not_evaluable", "energy measurement is incomplete or invalid")
        if rail is not None and energy["total"] == 0:
            return result(
                assertion,
                "not_evaluable",
                "OpenJarvis uses zero as the default for unavailable rail telemetry",
                [energy["span"]],
                rail=rail,
            )
        expected_basis = assertion["basis"]
        if energy["basis"] != expected_basis:
            return result(
                assertion,
                "not_evaluable",
                f"energy basis {energy['basis']!r} does not match required basis {expected_basis!r}",
                [energy["span"]],
                actual_basis=energy["basis"],
                expected_basis=expected_basis,
            )
        expected_method = assertion.get("method")
        if expected_method is not None and energy["method"] != expected_method:
            return result(
                assertion,
                "not_evaluable",
                f"energy method {energy['method']!r} does not match required method {expected_method!r}",
                [energy["span"]],
                actual_method=energy["method"],
                expected_method=expected_method,
            )
        actual = energy["total"]
        limit = assertion["limit"]
        passed = actual <= limit
        rail_label = f"{rail} rail " if rail else ""
        return result(
            assertion,
            "pass" if passed else "fail",
            f"reported {rail_label}{energy['basis']} energy {actual:.6f} J {'is within' if passed else 'exceeds'} limit of {limit:.6f} J",
            [energy["span"]],
            actual_joules=actual,
            limit_joules=limit,
            basis=energy["basis"],
            method=energy["method"],
            basis_inferred=energy["basis_inferred"],
            rail=rail,
        )
    if kind == "max_compaction_token_ratio":
        compactions = [
            span
            for span in trace.spans
            if "atif.compaction.tokens_before" in span.attributes
            or "atif.compaction.tokens_after" in span.attributes
        ]
        if not compactions:
            return result(assertion, "not_evaluable", "trace has no compaction token measurements")
        ratios: list[float] = []
        incomplete = False
        for span in compactions:
            before = span.attributes.get("atif.compaction.tokens_before")
            after = span.attributes.get("atif.compaction.tokens_after")
            if (
                isinstance(before, bool)
                or not isinstance(before, int)
                or before <= 0
                or isinstance(after, bool)
                or not isinstance(after, int)
                or after < 0
            ):
                incomplete = True
                continue
            ratios.append(after / before)
        limit = assertion["limit"]
        if any(ratio > limit for ratio in ratios):
            status = "fail"
            message = "one or more compaction token ratios exceed the configured limit"
        elif incomplete or not ratios:
            status = "not_evaluable"
            message = "one or more compactions have missing or invalid token counts"
        else:
            status = "pass"
            message = "all recorded compaction token ratios are within the configured limit"
        return result(
            assertion,
            status,
            message,
            compactions,
            actual=ratios,
            limit=limit,
            evaluable_compactions=len(ratios),
            total_compactions=len(compactions),
        )
    raise AssertionError(f"unhandled assertion type: {kind}")


def score(
    suite: dict[str, Any], traces: list[Trace], redact_keys: tuple[str, ...] = ()
) -> dict[str, Any]:
    traces_by_case: dict[str, list[Trace]] = {}
    for trace in traces:
        if trace.case_id:
            traces_by_case.setdefault(trace.case_id, []).append(trace)
    for case_id, case_traces in traces_by_case.items():
        if len(case_traces) > 1:
            raise InputError(f"multiple traces map to case {case_id!r}; split runs or use distinct case IDs")

    hide_input_usage = _input_usage_is_redacted(redact_keys)
    hide_output_usage = _output_usage_is_redacted(redact_keys)
    cases_out = []
    for case in suite["cases"]:
        case_id = case["id"]
        trace_list = traces_by_case.get(case_id, [])
        if not trace_list:
            results = [
                _result({**assertion, "id": assertion.get("id", f"{assertion['type']}-{i}")}, "not_evaluable", "no trace was supplied for this case", redact_keys=redact_keys)
                for i, assertion in enumerate(case["assertions"], 1)
            ]
            trace_id = None
            orphan_span_ids = []
        else:
            trace = trace_list[0]
            trace_id = trace.trace_id
            orphan_span_ids = list(trace.orphan_span_ids)
            results = [
                _score_assertion(
                    trace, assertion, i, redact_keys, all_traces=traces
                )
                for i, assertion in enumerate(case["assertions"], 1)
            ]
        case_result = {
            "id": case_id,
            "dimensions": case.get("dimensions", {}),
            "trace_id": trace_id,
            "orphan_span_ids": orphan_span_ids,
            "assertions": results,
        }
        if trace_list:
            metrics = {}
            if not hide_input_usage:
                input_usage = _input_usage(trace_list[0])
                if input_usage is not None:
                    metrics["input_usage"] = input_usage
            if not hide_output_usage:
                output_usage = _output_usage(trace_list[0])
                if output_usage is not None:
                    metrics["output_usage"] = output_usage
            if metrics:
                case_result["metrics"] = metrics
        cases_out.append(case_result)

    suite_case_ids = {case["id"] for case in suite["cases"]}
    extra_case_ids = sorted(set(traces_by_case) - suite_case_ids)
    for case_id in extra_case_ids:
        cases_out.append({
            "id": case_id,
            "trace_id": traces_by_case[case_id][0].trace_id,
            "unexpected": True,
            "assertions": [],
        })

    flattened = [result for case in cases_out for result in case["assertions"]]
    passed = sum(result["status"] == "pass" for result in flattened)
    failed = sum(result["status"] == "fail" for result in flattened)
    not_evaluable = sum(result["status"] == "not_evaluable" for result in flattened)
    dimension_summary = {}
    for dimension in sorted({key for case in suite["cases"] for key in case.get("dimensions", {})}):
        groups: dict[str, list[dict[str, Any]]] = {}
        unlabelled_cases = 0
        for case_spec, case_result in zip(suite["cases"], cases_out, strict=True):
            value = case_spec.get("dimensions", {}).get(dimension)
            if value is None:
                unlabelled_cases += 1
                continue
            groups.setdefault(value, []).extend(case_result["assertions"])
        dimension_summary[dimension] = {
            "unlabelled_cases": unlabelled_cases,
            "groups": {
                value: {
                    "cases": sum(
                        case_spec.get("dimensions", {}).get(dimension) == value
                        for case_spec in suite["cases"]
                    ),
                    "assertions": len(results),
                    "passed": sum(item["status"] == "pass" for item in results),
                    "failed": sum(item["status"] == "fail" for item in results),
                    "not_evaluable": sum(item["status"] == "not_evaluable" for item in results),
                    "pass_rate": round(
                        sum(item["status"] == "pass" for item in results) / len(results), 6
                    ) if results else 0.0,
                }
                for value, results in sorted(groups.items())
            },
        }
    report = {
        "schema_version": 1,
        "suite_id": suite["id"],
        "summary": {
            "cases_expected": len(suite["cases"]),
            "traces_imported": len(traces),
            "assertions": len(flattened),
            "passed": passed,
            "failed": failed,
            "not_evaluable": not_evaluable,
            "extra_cases": len(extra_case_ids),
            "extra_case_ids": extra_case_ids,
            "pass_rate": round(passed / len(flattened), 6) if flattened else 0.0,
            "status": "fail" if failed or not_evaluable or extra_case_ids else "pass",
            **({"dimensions": dimension_summary} if dimension_summary else {}),
        },
        "cases": cases_out,
    }
    atif_traces = [trace for trace in traces if trace.source_format == "atif-v2"]
    if atif_traces:
        report["trajectory_lineage"] = [
            {
                "session_id": trace.session_id,
                "trajectory_id": trace.trajectory_id,
                "parent_trajectory_id": trace.parent_trajectory_id,
                "parent_reason": trace.parent_reason,
                "parent_steps_excluded": trace.parent_steps_excluded,
                "status": trace.trajectory_status,
                "case_id": trace.case_id,
            }
            for trace in atif_traces
        ]
    return redact(report, redact_keys=redact_keys)


def evaluate_file(
    suite_path: str | Path,
    traces_path: str | Path,
    redact_keys: tuple[str, ...] = (),
) -> dict[str, Any]:
    return score(load_suite(suite_path), load_trace_file(traces_path), redact_keys)


def compare(suite: dict[str, Any], baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    base_cases = {case["id"]: case for case in baseline["cases"]}
    candidate_cases = {case["id"]: case for case in candidate["cases"]}
    comparisons = []
    for case_id in sorted(set(base_cases) | set(candidate_cases)):
        before = base_cases.get(case_id)
        after = candidate_cases.get(case_id)
        if before is None:
            change = "added"
        elif after is None:
            change = "missing"
        else:
            before_status = _case_status(before)
            after_status = _case_status(after)
            change = "regressed" if before_status == "pass" and after_status != "pass" else (
                "improved" if before_status != "pass" and after_status == "pass" else "unchanged"
            )
        comparisons.append({
            "case_id": case_id,
            "change": change,
            "baseline": before,
            "candidate": after,
        })
    counts = {name: sum(row["change"] == name for row in comparisons) for name in ("regressed", "improved", "unchanged", "added", "missing")}
    expected_case_ids = [case["id"] for case in suite["cases"]]
    paired_input_usage = []
    paired_output_usage = []
    baseline_valid_count = 0
    candidate_valid_count = 0
    invalid_input_usage_cases = 0
    baseline_output_valid_count = 0
    candidate_output_valid_count = 0
    invalid_output_usage_cases = 0
    for case_id in expected_case_ids:
        before = base_cases.get(case_id)
        after = candidate_cases.get(case_id)
        before_usage = before["metrics"].get("input_usage") if before and isinstance(before.get("metrics"), dict) else None
        after_usage = after["metrics"].get("input_usage") if after and isinstance(after.get("metrics"), dict) else None
        before_output_usage = before["metrics"].get("output_usage") if before and isinstance(before.get("metrics"), dict) else None
        after_output_usage = after["metrics"].get("output_usage") if after and isinstance(after.get("metrics"), dict) else None
        before_valid = isinstance(before_usage, dict) and before_usage.get("valid") is True and type(before_usage.get("total")) is int
        after_valid = isinstance(after_usage, dict) and after_usage.get("valid") is True and type(after_usage.get("total")) is int
        before_output_valid = isinstance(before_output_usage, dict) and before_output_usage.get("valid") is True and type(before_output_usage.get("total")) is int
        after_output_valid = isinstance(after_output_usage, dict) and after_output_usage.get("valid") is True and type(after_output_usage.get("total")) is int
        baseline_valid_count += before_valid
        candidate_valid_count += after_valid
        baseline_output_valid_count += before_output_valid
        candidate_output_valid_count += after_output_valid
        if (before_usage is not None and not before_valid) or (after_usage is not None and not after_valid):
            invalid_input_usage_cases += 1
        if (before_output_usage is not None and not before_output_valid) or (after_output_usage is not None and not after_output_valid):
            invalid_output_usage_cases += 1
        if before_valid and after_valid:
            paired_input_usage.append((before_usage["total"], after_usage["total"]))
        if before_output_valid and after_output_valid:
            paired_output_usage.append((before_output_usage["total"], after_output_usage["total"]))

    summary = {
        "status": "fail" if counts["regressed"] or counts["missing"] or candidate["summary"]["status"] != "pass" else "pass",
        "regressed": counts["regressed"],
        "improved": counts["improved"],
        "unchanged": counts["unchanged"],
        "added": counts["added"],
        "missing": counts["missing"],
        "baseline_pass_rate": baseline["summary"]["pass_rate"],
        "candidate_pass_rate": candidate["summary"]["pass_rate"],
        "baseline_extra_cases": baseline["summary"].get("extra_case_ids", []),
        "candidate_extra_cases": candidate["summary"].get("extra_case_ids", []),
    }
    if baseline_valid_count or candidate_valid_count or invalid_input_usage_cases:
        baseline_total = sum(before for before, _ in paired_input_usage) if paired_input_usage else None
        candidate_total = sum(after for _, after in paired_input_usage) if paired_input_usage else None
        reduction = (
            round((baseline_total - candidate_total) / baseline_total * 100, 2)
            if baseline_total is not None and baseline_total > 0
            else None
        )
        summary["input_usage"] = {
            "attribute": _INPUT_TOKEN_ATTRIBUTE,
            "eligible_cases": len(expected_case_ids),
            "baseline_valid_cases": baseline_valid_count,
            "candidate_valid_cases": candidate_valid_count,
            "paired_cases": len(paired_input_usage),
            "invalid_cases": invalid_input_usage_cases,
            "baseline_total": baseline_total,
            "candidate_total": candidate_total,
            "candidate_delta": candidate_total - baseline_total if paired_input_usage else None,
            "reduction_percent": reduction,
            "scope": "sum of reported input-token spans on cases measured in both runs",
        }
    if baseline_output_valid_count or candidate_output_valid_count or invalid_output_usage_cases:
        baseline_total = sum(before for before, _ in paired_output_usage) if paired_output_usage else None
        candidate_total = sum(after for _, after in paired_output_usage) if paired_output_usage else None
        reduction = (
            round((baseline_total - candidate_total) / baseline_total * 100, 2)
            if baseline_total is not None and baseline_total > 0
            else None
        )
        summary["output_usage"] = {
            "attribute": _OUTPUT_TOKEN_ATTRIBUTE,
            "eligible_cases": len(expected_case_ids),
            "baseline_valid_cases": baseline_output_valid_count,
            "candidate_valid_cases": candidate_output_valid_count,
            "paired_cases": len(paired_output_usage),
            "invalid_cases": invalid_output_usage_cases,
            "baseline_total": baseline_total,
            "candidate_total": candidate_total,
            "candidate_delta": candidate_total - baseline_total if paired_output_usage else None,
            "reduction_percent": reduction,
            "scope": "sum of reported output-token spans on cases measured in both runs",
        }

    return {
        "schema_version": 1,
        "suite_id": suite["id"],
        "summary": summary,
        "cases": comparisons,
    }


def _case_status(case: dict[str, Any]) -> str:
    statuses = {result["status"] for result in case["assertions"]}
    if statuses == {"pass"}:
        return "pass"
    if "fail" in statuses:
        return "fail"
    return "not_evaluable"
