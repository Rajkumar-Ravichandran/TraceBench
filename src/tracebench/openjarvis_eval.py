"""Import OpenJarvis sample-level evaluation JSONL as privacy-safe traces."""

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

_IDENTITY_FIELDS = ("record_id", "benchmark", "model", "backend")
_NUMERIC_FIELDS = {
    "cost_usd": "agentbus.cost.usd",
    "energy_joules": "openjarvis.energy_joules",
    "cpu_energy_joules": "openjarvis.cpu_energy_joules",
    "gpu_energy_joules": "openjarvis.gpu_energy_joules",
    "dram_energy_joules": "openjarvis.dram_energy_joules",
    "ane_energy_joules": "openjarvis.ane_energy_joules",
    "soc_energy_joules": "openjarvis.soc_energy_joules",
    "power_watts": "openjarvis.power_watts",
    "gpu_utilization_pct": "openjarvis.gpu_utilization_pct",
    "throughput_tok_per_sec": "openjarvis.throughput_tok_per_sec",
    "mfu_pct": "openjarvis.mfu_pct",
    "mbu_pct": "openjarvis.mbu_pct",
    "ipw": "openjarvis.ipw",
    "ipj": "openjarvis.ipj",
    "ttft": "openjarvis.ttft_seconds",
}


def looks_like_openjarvis_eval(value: Any) -> bool:
    """Identify OpenJarvis sample rows without accepting generic benchmark JSONL."""
    return (
        isinstance(value, dict)
        and all(isinstance(value.get(key), str) for key in _IDENTITY_FIELDS)
        and any(key in value for key in ("is_correct", "model_answer", "score"))
        and any(key in value for key in ("latency_seconds", "prompt_tokens", "completion_tokens"))
    )


def _reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON numeric constant: {value}")


def _decode_row(text: str, line_number: int) -> dict[str, Any]:
    try:
        check_json_nesting(text)
        row = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except DuplicateJSONKeyError as exc:
        raise InputError(f"OpenJarvis JSONL line {line_number} contains {exc}") from exc
    except JSONNestingError as exc:
        raise InputError(f"OpenJarvis JSONL line {line_number} contains {exc}") from exc
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise InputError(f"invalid OpenJarvis JSONL at line {line_number}") from exc
    if not looks_like_openjarvis_eval(row):
        raise InputError(f"OpenJarvis JSONL line {line_number} is not a sample result")
    return row


def _identifier(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or len(value) > 256
        or any(ord(character) < 32 for character in value)
    ):
        raise InputError(f"OpenJarvis {label} must be a non-empty string of at most 256 characters")
    return value


def _optional_measure(row: dict[str, Any], key: str, label: str) -> int | float | None:
    value = row.get(key)
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value < 0
    ):
        raise InputError(f"OpenJarvis {label} must be a finite non-negative number or null")
    return value


def _optional_count(row: dict[str, Any], key: str, label: str) -> int | None:
    value = row.get(key)
    if value is None:
        return None
    if type(value) is not int or value < 0 or value >= 2**63:
        raise InputError(f"OpenJarvis {label} must be a non-negative int64 or null")
    return value


def _trace(row: dict[str, Any], line_number: int) -> Trace:
    record_id = _identifier(row.get("record_id"), f"line {line_number} record_id")
    benchmark = _identifier(row.get("benchmark"), f"line {line_number} benchmark")
    model = _identifier(row.get("model"), f"line {line_number} model")
    backend = _identifier(row.get("backend"), f"line {line_number} backend")

    latency = _optional_measure(row, "latency_seconds", f"line {line_number} latency_seconds")
    if latency is not None and latency * 1_000_000_000 >= 2**63:
        raise InputError(f"OpenJarvis line {line_number} latency_seconds exceeds the supported range")
    start_ns = 0
    end_ns = round(latency * 1_000_000_000) if latency is not None else 0

    attributes: dict[str, Any] = {
        "tracebench.case_id": record_id,
        "openjarvis.record_id": record_id,
        "openjarvis.benchmark": benchmark,
        "openjarvis.model": model,
        "openjarvis.backend": backend,
    }
    if latency is not None:
        attributes["openjarvis.latency_seconds"] = latency

    is_correct = row.get("is_correct")
    if is_correct is not None:
        if not isinstance(is_correct, bool):
            raise InputError(f"OpenJarvis line {line_number} is_correct must be a boolean or null")
        attributes["openjarvis.is_correct"] = is_correct

    score = _optional_measure(row, "score", f"line {line_number} score")
    if score is not None:
        attributes["openjarvis.score"] = score

    prompt_tokens = _optional_count(row, "prompt_tokens", f"line {line_number} prompt_tokens")
    completion_tokens = _optional_count(
        row, "completion_tokens", f"line {line_number} completion_tokens"
    )
    if prompt_tokens is not None:
        attributes["gen_ai.usage.input_tokens"] = prompt_tokens
    if completion_tokens is not None:
        attributes["gen_ai.usage.output_tokens"] = completion_tokens

    for source_key, target_key in _NUMERIC_FIELDS.items():
        value = _optional_measure(row, source_key, f"line {line_number} {source_key}")
        if value is not None:
            attributes[target_key] = value

    basis = row.get("energy_basis")
    has_rail_fields = any(
        key in row
        for key in (
            "cpu_energy_joules",
            "gpu_energy_joules",
            "dram_energy_joules",
            "ane_energy_joules",
            "soc_energy_joules",
        )
    )
    if "openjarvis.energy_joules" in attributes:
        if basis is None or basis == "":
            # OpenJarvis documents the legacy scalar as GPU energy.
            if not has_rail_fields and not row.get("energy_method"):
                attributes["openjarvis.energy_basis"] = "gpu"
                attributes["openjarvis.energy_basis_inferred"] = True
        else:
            attributes["openjarvis.energy_basis"] = _identifier(
                basis, f"line {line_number} energy_basis"
            )
            attributes["openjarvis.energy_basis_inferred"] = False
    elif basis not in (None, ""):
        _identifier(basis, f"line {line_number} energy_basis")

    energy_method = row.get("energy_method")
    if energy_method not in (None, ""):
        attributes["openjarvis.energy_method"] = _identifier(
            energy_method, f"line {line_number} energy_method"
        )

    error = row.get("error")
    if error is not None and not isinstance(error, str):
        raise InputError(f"OpenJarvis line {line_number} error must be a string or null")
    if error:
        attributes["openjarvis.error_present"] = True

    digest = hashlib.sha256(f"{benchmark}\0{record_id}".encode()).hexdigest()
    span = Span(
        trace_id=digest[:32],
        span_id=digest[:16],
        parent_span_id=None,
        name="openjarvis.eval.sample",
        start_ns=start_ns,
        end_ns=end_ns,
        status="ERROR" if error else "OK",
        attributes=attributes,
    )
    return Trace(
        trace_id=span.trace_id,
        spans=(span,),
        case_id=record_id,
        timing_complete=latency is not None,
        source_format="openjarvis-eval-jsonl",
    )


def load_openjarvis_eval(path: str | Path) -> list[Trace]:
    """Load OpenJarvis eval rows without retaining answers, prompts, or error text."""
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise InputError("OpenJarvis JSONL input must be a regular file, not a symlink")
        if source.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(f"OpenJarvis JSONL exceeds the {MAX_INPUT_BYTES}-byte input limit")
        raw = source.read_bytes()
    except InputError:
        raise
    except OSError as exc:
        raise InputError(f"cannot read OpenJarvis JSONL: {source}") from exc
    if len(raw) > MAX_INPUT_BYTES:
        raise InputError(f"OpenJarvis JSONL exceeds the {MAX_INPUT_BYTES}-byte input limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise InputError("OpenJarvis JSONL is not valid UTF-8") from exc

    traces: list[Trace] = []
    seen_ids: set[str] = set()
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        trace = _trace(_decode_row(line, line_number), line_number)
        if trace.case_id in seen_ids:
            raise InputError(f"OpenJarvis JSONL has duplicate record_id {trace.case_id!r}")
        seen_ids.add(trace.case_id)
        traces.append(trace)
    if not traces:
        raise InputError("OpenJarvis JSONL contains no sample records")
    return traces
