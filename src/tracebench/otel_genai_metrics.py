"""Summarize current OpenTelemetry GenAI token metrics without unsafe joins."""

from __future__ import annotations

import math
from itertools import pairwise
from pathlib import Path
from typing import Any

from .errors import InputError
from .otel import _attributes, _timestamp
from .otel_evaluations import _read
from .privacy import redact

COUNTERS = frozenset({
    "gen_ai.client.inference.usage.input_tokens",
    "gen_ai.client.inference.usage.output_tokens",
    "gen_ai.client.inference.usage.cache_read.input_tokens",
    "gen_ai.client.inference.usage.cache_write.input_tokens",
    "gen_ai.client.inference.usage.reasoning.output_tokens",
})
AGENT_CALL_METRIC_UNITS = {
    "gen_ai.invoke_agent.inference_calls": "{inference_call}",
    "gen_ai.invoke_agent.tool_calls": "{tool_call}",
}
HISTOGRAMS = frozenset({
    "gen_ai.client.inference.operation.input_tokens",
    "gen_ai.client.inference.operation.output_tokens",
    "gen_ai.client.embeddings.operation.input_tokens",
}) | frozenset(AGENT_CALL_METRIC_UNITS)
LEGACY_METRIC = "gen_ai.client.token.usage"
SAFE_ATTRIBUTES = frozenset({
    "gen_ai.operation.name",
    "gen_ai.provider.name",
    "gen_ai.request.model",
    "gen_ai.response.model",
    "gen_ai.agent.name",
    "gen_ai.token.modality",
    "error.type",
})


def _integer(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise InputError(f"{field} must be a non-negative integer")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and value.isdecimal():
        try:
            result = int(value)
        except ValueError as exc:
            raise InputError(f"{field} must be a non-negative integer") from exc
    else:
        raise InputError(f"{field} must be a non-negative integer")
    if result < 0 or result > 18_446_744_073_709_551_615:
        raise InputError(f"{field} must be a non-negative integer")
    return result


def _finite_number(value: Any, field: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InputError(f"{field} must be a finite number")
    return value


def _safe_attributes(raw: Any) -> dict[str, Any]:
    values = _attributes(raw)
    return {
        key: redact(value, key) for key, value in sorted(values.items())
        if key in SAFE_ATTRIBUTES and isinstance(value, (str, int, float, bool))
    }


def summarize_genai_metrics(path: str | Path) -> dict[str, Any]:
    """Return validated metric points; do not aggregate or join them to traces."""
    raw = _read(path)
    resources = raw.get("resourceMetrics")
    if not isinstance(resources, list):
        raise InputError("OTLP export must contain resourceMetrics array")

    points: list[dict[str, Any]] = []
    legacy_count = 0
    recognized_count = 0
    for resource_block in resources:
        if not isinstance(resource_block, dict):
            raise InputError("each resourceMetrics entry must be an object")
        resource = resource_block.get("resource", {})
        if not isinstance(resource, dict):
            raise InputError("resource must be an object")
        resource_attributes = _attributes(resource.get("attributes", []))
        service_name = resource_attributes.get("service.name")
        scopes = resource_block.get("scopeMetrics")
        if not isinstance(scopes, list):
            raise InputError("each resourceMetrics entry must contain scopeMetrics array")
        for scope in scopes:
            if not isinstance(scope, dict) or not isinstance(scope.get("metrics"), list):
                raise InputError("each scopeMetrics entry must contain metrics array")
            for metric in scope["metrics"]:
                if not isinstance(metric, dict) or not isinstance(metric.get("name"), str):
                    raise InputError("each metric must have a string name")
                name = metric["name"]
                if name == LEGACY_METRIC:
                    legacy_count += 1
                    continue
                if name not in COUNTERS and name not in HISTOGRAMS:
                    continue
                recognized_count += 1
                is_counter = name in COUNTERS
                unit = metric.get("unit")
                if unit is not None and not isinstance(unit, str):
                    raise InputError(f"{name} unit must be a string")
                expected_unit = AGENT_CALL_METRIC_UNITS.get(name)
                if expected_unit is not None and unit != expected_unit:
                    raise InputError(f"{name} unit must be {expected_unit}")
                data_key = "sum" if is_counter else "histogram"
                payload = metric.get(data_key)
                metric_data_fields = (
                    "gauge", "sum", "histogram", "exponentialHistogram", "summary"
                )
                present_data_fields = [field for field in metric_data_fields if field in metric]
                if not isinstance(payload, dict) or present_data_fields != [data_key]:
                    raise InputError(f"{name} must use OTLP {data_key} data")
                data_points = payload.get("dataPoints")
                if not isinstance(data_points, list):
                    raise InputError(f"{name} dataPoints must be an array")
                temporality = payload.get("aggregationTemporality")
                monotonic = payload.get("isMonotonic") if is_counter else None
                if is_counter and monotonic is not True:
                    raise InputError(f"{name} must be a monotonic OTLP counter")
                if isinstance(temporality, bool) or temporality not in (1, 2):
                    raise InputError(f"{name} must use delta or cumulative aggregation temporality")
                for point in data_points:
                    if not isinstance(point, dict):
                        raise InputError(f"{name} data point must be an object")
                    safe_attributes = _safe_attributes(point.get("attributes", []))
                    if name in AGENT_CALL_METRIC_UNITS:
                        operation = safe_attributes.get("gen_ai.operation.name")
                        if not isinstance(operation, str) or not operation.strip():
                            raise InputError(f"{name} data point requires gen_ai.operation.name")
                    item: dict[str, Any] = {
                        "name": name,
                        "kind": "counter" if is_counter else "histogram",
                        "service_name": redact(service_name, "service.name")
                        if isinstance(service_name, str) else None,
                        "attributes": safe_attributes,
                        "start_time_unix_nano": _timestamp(point["startTimeUnixNano"], "startTimeUnixNano")
                        if "startTimeUnixNano" in point else None,
                        "time_unix_nano": _timestamp(point.get("timeUnixNano"), "timeUnixNano"),
                    }
                    if unit is not None:
                        item["unit"] = unit
                    if is_counter:
                        key = "asInt" if "asInt" in point else "asDouble"
                        if key not in point:
                            raise InputError(f"{name} counter data point must contain asInt or asDouble")
                        item["value"] = (
                            _integer(point[key], "counter value") if key == "asInt"
                            else _finite_number(point[key], "counter value")
                        )
                        if item["value"] < 0:
                            raise InputError(f"{name} counter value must not be negative")
                        item["aggregation_temporality"] = "delta" if temporality == 1 else "cumulative"
                    else:
                        count = _integer(point.get("count"), "histogram count")
                        total = _finite_number(point.get("sum"), "histogram sum")
                        if total < 0:
                            raise InputError(f"{name} histogram sum must not be negative")
                        bounds = point.get("explicitBounds")
                        buckets = point.get("bucketCounts")
                        if not isinstance(bounds, list) or not isinstance(buckets, list):
                            raise InputError(f"{name} histogram must contain explicitBounds and bucketCounts arrays")
                        parsed_bounds = [_finite_number(value, "histogram bound") for value in bounds]
                        if any(a >= b for a, b in pairwise(parsed_bounds)):
                            raise InputError("histogram explicitBounds must be strictly increasing")
                        parsed_buckets = [_integer(value, "histogram bucket count") for value in buckets]
                        if len(parsed_buckets) != len(parsed_bounds) + 1 or sum(parsed_buckets) != count:
                            raise InputError("histogram bucketCounts must match bounds and count")
                        item.update({"count": count, "sum": total, "explicit_bounds": parsed_bounds,
                                     "bucket_counts": parsed_buckets})
                        item["aggregation_temporality"] = "delta" if temporality == 1 else "cumulative"
                        for field in ("min", "max"):
                            if field in point:
                                item[field] = _finite_number(point[field], f"histogram {field}")
                                if item[field] < 0:
                                    raise InputError(f"{name} histogram {field} must not be negative")
                    points.append(item)

    return {
        "format": "otlp-genai-token-metrics",
        "semconv_version": "0.1.0",
        "semconv_status": "development",
        "recognized_metric_count": recognized_count,
        "data_point_count": len(points),
        "legacy_metric_count": legacy_count,
        "data_points": points,
        "limits": [
            "Reports metric data points separately; it does not infer trace or case links.",
            "Does not combine counter snapshots or add cache and reasoning subsets to totals.",
            "Histogram buckets are reported as supplied; exact percentiles are not inferred.",
            "Agent inference and tool call histograms are per invocation; nested invocations remain separate.",
            "Does not estimate cost because provider prices and billing rules are not included.",
            "Only allowlisted metric attributes are copied to the report.",
        ],
    }


# Keep the original public function name for callers that use token metrics only.
summarize_genai_token_metrics = summarize_genai_metrics
