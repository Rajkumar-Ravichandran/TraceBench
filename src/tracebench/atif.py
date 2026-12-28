"""Reader for consolidated ATIF v2.0 trajectory files."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import tarfile
import zlib
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES, Span, Trace

MAX_ARCHIVE_ENTRIES = 10_000

_TIMESTAMP = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})$"
)


def _timestamp_ns(value: Any, label: str) -> int:
    if not isinstance(value, str):
        raise InputError(f"ATIF {label} must be an RFC 3339 timestamp")
    match = _TIMESTAMP.fullmatch(value)
    if not match:
        raise InputError(f"ATIF {label} must be an RFC 3339 timestamp with a timezone")
    base, fraction, zone = match.groups()
    try:
        parsed = datetime.fromisoformat(base + ("+00:00" if zone == "Z" else zone))
    except ValueError as exc:
        raise InputError(f"ATIF {label} is not a valid timestamp") from exc
    delta = parsed.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    seconds = delta.days * 86_400 + delta.seconds
    fractional_ns = int((fraction or "")[:9].ljust(9, "0"))
    return seconds * 1_000_000_000 + fractional_ns


def _stable_id(value: str, length: int) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def _positive_step_id(value: Any, label: str) -> int:
    """Accept JSON integers and decimal-string integers, but not booleans or coercible floats."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            value = int(value)
        except ValueError as exc:
            raise InputError(f"ATIF {label} needs a positive step_id") from exc
    if type(value) is not int or value < 1:
        raise InputError(f"ATIF {label} needs a positive step_id")
    return value


def _non_negative_integer(value: Any, label: str) -> int:
    """Accept JSON integers and decimal-string integers, but not booleans or floats."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            value = int(value)
        except ValueError as exc:
            raise InputError(f"ATIF {label} must be a non-negative integer") from exc
    if type(value) is not int or value < 0:
        raise InputError(f"ATIF {label} must be a non-negative integer")
    return value


def _token_count(value: Any, label: str) -> int:
    """Parse ATIF token counts, including decimal strings from protojson writers."""
    count = _non_negative_integer(value, label)
    if count >= 2**63:
        raise InputError(f"ATIF {label} must be a non-negative int64")
    return count


def _optional_token_count(value: Any) -> int | None:
    """Return valid step usage, while keeping malformed optional usage unevaluable."""
    if value is None:
        return None
    try:
        return _token_count(value, "step token metric")
    except InputError:
        return None


def _manifest_values_match(actual: Any, expected: Any, path: str) -> bool:
    """Check that each populated manifest value agrees with its body record."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _manifest_values_match(actual[key], value, f"{path}.{key}")
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            _manifest_values_match(left, right, f"{path}[{index}]")
            for index, (left, right) in enumerate(zip(actual, expected, strict=True))
        )
    if path.endswith((".step_count", ".first_step_id")):
        try:
            return _non_negative_integer(actual, path) == _non_negative_integer(expected, path)
        except InputError:
            return False
    return type(actual) is type(expected) and actual == expected


def _validate_manifest(meta: dict[str, Any], records: list[dict[str, Any]]) -> None:
    manifest = meta.get("manifest")
    if manifest is None:
        return
    if not isinstance(manifest, dict):
        raise InputError("ATIF meta manifest must be an object")
    for kind in ("sessions", "trajectories"):
        entries = manifest.get(kind, [])
        if not isinstance(entries, list):
            raise InputError(f"ATIF meta manifest {kind} must be an array")
        record_kind = "session" if kind == "sessions" else "trajectory"
        key_name = "session_id" if kind == "sessions" else "trajectory_id"
        body_rows = {
            row.get(key_name): row for row in records if row.get("type") == record_kind
        }
        seen: set[str] = set()
        for entry in entries:
            identity = entry.get(key_name) if isinstance(entry, dict) else None
            if not isinstance(identity, str) or not identity:
                raise InputError(f"ATIF meta manifest {kind} entries need {key_name}")
            if identity in seen:
                raise InputError(f"duplicate {key_name} {identity!r} in ATIF meta manifest")
            seen.add(identity)
            body = body_rows.get(identity)
            if body is None:
                raise InputError(f"ATIF meta manifest {kind} entry {identity!r} has no body record")
            if not _manifest_values_match(body, entry, f"manifest.{kind}.{identity}"):
                raise InputError(
                    f"ATIF meta manifest {kind} entry {identity!r} does not match its body record"
                )


def _read_bounded(stream: Any) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(min(64 * 1024, MAX_INPUT_BYTES - total + 1))
        if not chunk:
            return b"".join(chunks)
        total += len(chunk)
        if total > MAX_INPUT_BYTES:
            raise InputError(
                f"ATIF file exceeds the {MAX_INPUT_BYTES}-byte input limit after decompression"
            )
        chunks.append(chunk)


def _read_zstd(path: Path) -> bytes:
    try:
        from compression import zstd
    except ImportError:
        try:
            import zstandard
        except ImportError as exc:
            raise InputError(
                "Zstandard ATIF input requires Python 3.14+ or the 'zstd' extra"
            ) from exc
        window_kib = math.ceil(MAX_INPUT_BYTES / 1024)
        try:
            with (
                path.open("rb") as source,
                zstandard.ZstdDecompressor(max_window_size=window_kib).stream_reader(
                    source
                ) as stream,
            ):
                return _read_bounded(stream)
        except Exception as exc:
            if isinstance(exc, InputError):
                raise
            raise InputError(f"cannot decompress ATIF file: {path}") from exc

    max_window_log = (MAX_INPUT_BYTES - 1).bit_length()
    options = {
        zstd.DecompressionParameter.window_log_max: max_window_log,
    }
    try:
        with zstd.open(path, "rb", options=options) as stream:
            return _read_bounded(stream)
    except Exception as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError(f"cannot decompress ATIF file: {path}") from exc


def _read_input_bytes(path: Path) -> bytes:
    try:
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"ATIF file exceeds the {MAX_INPUT_BYTES}-byte input limit"
            )
        suffix = path.suffix.lower()
        if suffix == ".gz":
            with gzip.open(path, "rb") as stream:
                return _read_bounded(stream)
        if suffix == ".zst":
            return _read_zstd(path)
        with path.open("rb") as stream:
            return _read_bounded(stream)
    except InputError:
        raise
    except (OSError, EOFError, zlib.error, ValueError) as exc:
        if path.suffix.lower() in {".gz", ".zst"}:
            raise InputError(f"cannot decompress ATIF file: {path}") from exc
        raise InputError(f"cannot read ATIF file: {path}") from exc


def _read_archive_document(raw: bytes, path: Path) -> bytes:
    if not path.name.lower().endswith(".tar.zst"):
        return raw
    try:
        with tarfile.open(fileobj=BytesIO(raw), mode="r|") as archive:
            names: set[str] = set()
            document: bytes | None = None
            for index, member in enumerate(archive):
                if index >= MAX_ARCHIVE_ENTRIES:
                    raise InputError(
                        f"ATIF archive exceeds the {MAX_ARCHIVE_ENTRIES}-entry limit"
                    )
                archive_path = PurePosixPath(member.name)
                if (
                    archive_path.is_absolute()
                    or ".." in archive_path.parts
                    or member.name.startswith("/")
                ):
                    raise InputError("ATIF archive contains an unsafe path")
                if member.name in names:
                    raise InputError("ATIF archive contains a duplicate path")
                names.add(member.name)
                if not member.isfile() and not member.isdir():
                    raise InputError("ATIF archive contains a link or special file")
                if getattr(member, "sparse", None):
                    raise InputError("ATIF archive contains a sparse file")
                if index == 0 and member.name != "atif.jsonl":
                    raise InputError("ATIF archive must start with atif.jsonl")
                if member.name == "atif.jsonl":
                    if document is not None or not member.isfile():
                        raise InputError(
                            "ATIF archive needs one regular atif.jsonl file"
                        )
                    if member.size > MAX_INPUT_BYTES:
                        raise InputError(
                            f"ATIF file exceeds the {MAX_INPUT_BYTES}-byte input limit"
                        )
                    source = archive.extractfile(member)
                    if source is None:
                        raise InputError("ATIF archive atif.jsonl could not be read")
                    with source:
                        document = _read_bounded(source)
            if document is None:
                raise InputError("ATIF archive does not contain atif.jsonl")
            return document
    except InputError:
        raise
    except (OSError, EOFError, tarfile.TarError) as exc:
        raise InputError(f"cannot read ATIF archive: {path}") from exc


def _load_records(path: Path) -> list[dict[str, Any]]:
    raw = _read_archive_document(_read_input_bytes(path), path)
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise InputError(f"ATIF file is not valid UTF-8: {path}") from exc
    return _parse_records(text.splitlines())


def _parse_records(lines: list[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            raise InputError(f"ATIF line {line_number} must not be blank")
        try:
            check_json_nesting(line)
            record = json.loads(
                line,
                object_pairs_hook=reject_duplicate_keys,
                parse_constant=lambda value: (_ for _ in ()).throw(
                    InputError(f"invalid JSON numeric constant: {value}")
                ),
            )
        except JSONNestingError as exc:
            raise InputError(f"ATIF line {line_number} contains {exc}") from exc
        except DuplicateJSONKeyError as exc:
            raise InputError(f"ATIF line {line_number} contains {exc}") from exc
        except (json.JSONDecodeError, RecursionError) as exc:
            raise InputError(f"invalid ATIF JSON on line {line_number}") from exc
        if not isinstance(record, dict):
            raise InputError(f"ATIF line {line_number} must contain a JSON object")
        records.append(record)
    if not records:
        raise InputError("ATIF file must not be empty")
    return records


def load_atif_text(content: str | bytes) -> list[Trace]:
    """Read consolidated ATIF v2 NDJSON from memory with the normal input limit."""
    if isinstance(content, bytes):
        if len(content) > MAX_INPUT_BYTES:
            raise InputError(f"ATIF file exceeds the {MAX_INPUT_BYTES}-byte input limit")
        try:
            text = content.decode("utf-8")
        except UnicodeError as exc:
            raise InputError("ATIF data is not valid UTF-8") from exc
    else:
        if len(content.encode("utf-8")) > MAX_INPUT_BYTES:
            raise InputError(f"ATIF file exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = content
    return _load_atif_records(_parse_records(text.splitlines()))


def _text_output(parts: Any) -> str:
    if not isinstance(parts, list):
        return ""
    return "\n".join(
        part["text"] for part in parts
        if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)
    )


def _action_failed(action: dict[str, Any]) -> bool:
    if action.get("errored") is True or isinstance(action.get("error"), dict):
        return True
    canonical = action.get("canonical")
    if not isinstance(canonical, dict):
        return False
    for value in canonical.values():
        if isinstance(value, dict):
            code = value.get("exit_code")
            if type(code) is int and code != 0:
                return True
    return False


def _preview_matches(preview: Any, body: Any) -> bool:
    """Return whether every populated manifest field agrees with its body field."""
    if isinstance(preview, dict):
        return (
            isinstance(body, dict)
            and all(
                key in body and _preview_matches(value, body[key])
                for key, value in preview.items()
            )
        )
    return type(preview) is type(body) and preview == body


def _validate_manifest_bodies(
    manifest: Any,
    sessions: dict[str, dict[str, Any]],
    trajectories: dict[str, dict[str, Any]],
    trajectory_sessions: dict[str, str | None],
) -> None:
    if not isinstance(manifest, dict):
        raise InputError("ATIF meta.manifest must be an object")

    for kind, bodies in (("sessions", sessions), ("trajectories", trajectories)):
        previews = manifest.get(kind, [])
        if not isinstance(previews, list):
            raise InputError(f"ATIF meta.manifest.{kind} must be an array")
        seen: set[str] = set()
        for preview in previews:
            if not isinstance(preview, dict):
                raise InputError(f"ATIF meta.manifest.{kind} entries must be objects")
            id_key = "session_id" if kind == "sessions" else "trajectory_id"
            record_kind = "session" if kind == "sessions" else "trajectory"
            identifier = preview.get(id_key)
            if not isinstance(identifier, str) or not identifier:
                raise InputError(f"ATIF meta.manifest {record_kind} entry needs {id_key}")
            if identifier in seen:
                raise InputError(f"duplicate ATIF meta.manifest {record_kind} {id_key} {identifier!r}")
            seen.add(identifier)
            body = bodies.get(identifier)
            if body is None:
                raise InputError(f"ATIF meta.manifest {record_kind} {identifier!r} has no body record")
            body_key = "session" if kind == "sessions" else "trajectory"
            preview_body = preview.get(body_key, {})
            if not isinstance(preview_body, dict) or not _preview_matches(preview_body, body):
                raise InputError(f"ATIF meta.manifest {record_kind} {identifier!r} does not match its body")
            if (
                kind == "trajectories"
                and "session_id" in preview
                and preview["session_id"] != trajectory_sessions.get(identifier)
            ):
                raise InputError(
                    f"ATIF meta.manifest trajectory {identifier!r} session_id does not match its body"
                )


def load_atif(path: str | Path) -> list[Trace]:
    """Load consolidated ATIF v2.0; keep each trajectory, including branches, separate."""
    records = _load_records(Path(path))
    return _load_atif_records(records)


def _validate_trajectory_lineage(trajectories: dict[str, dict[str, Any]]) -> None:
    """Validate in-file parent links and the ATIF Delta Mode ordering rule."""
    positions = {trajectory_id: index for index, trajectory_id in enumerate(trajectories)}
    parents: dict[str, str | None] = {}
    for trajectory_id, trajectory in trajectories.items():
        parent_id = trajectory.get("parent_trajectory_id")
        if parent_id is not None and (
            not isinstance(parent_id, str) or not parent_id
        ):
            raise InputError(f"ATIF trajectory {trajectory_id!r} has an invalid parent_trajectory_id")
        delta = trajectory.get("parent_steps_excluded")
        if "parent_steps_excluded" in trajectory and not isinstance(delta, bool):
            raise InputError(f"ATIF trajectory {trajectory_id!r} has an invalid parent_steps_excluded")
        if delta is True:
            if parent_id is None:
                raise InputError(
                    f"ATIF trajectory {trajectory_id!r} uses Delta Mode without a parent_trajectory_id"
                )
            if parent_id not in positions:
                raise InputError(
                    f"ATIF Delta Mode trajectory {trajectory_id!r} has no parent record in this file"
                )
            if positions[parent_id] >= positions[trajectory_id]:
                raise InputError(
                    f"ATIF Delta Mode trajectory {trajectory_id!r} must follow its parent trajectory"
                )
        parents[trajectory_id] = parent_id

    # Each trajectory has at most one parent. An iterative walk checks every
    # in-file edge in O(n) time and avoids recursion limits on deep lineage.
    completed: set[str] = set()
    for start_id in trajectories:
        path: set[str] = set()
        current_id: str | None = start_id
        while current_id in positions and current_id not in completed:
            if current_id in path:
                raise InputError("ATIF trajectory parent_trajectory_id links contain a cycle")
            path.add(current_id)
            current_id = parents[current_id]
        completed.update(path)


def _load_atif_records(records: list[dict[str, Any]]) -> list[Trace]:
    header = records[0]
    meta = header.get("meta")
    if header.get("type") != "meta" or not isinstance(meta, dict):
        raise InputError("ATIF v2 file must start with a meta record")
    version = meta.get("schema_version")
    if not isinstance(version, str) or not re.fullmatch(r"ATIF-v2\.\d+", version):
        raise InputError("only ATIF v2.x consolidated trajectory files are supported")
    if meta.get("document_type") != "trajectories":
        raise InputError(
            "TraceBench reads consolidated ATIF trajectories; consolidate .atif-e.jsonl events first"
        )

    _validate_manifest(meta, records)

    trajectories: dict[str, dict[str, Any]] = {}
    session_bodies: dict[str, dict[str, Any]] = {}
    session_ids: dict[str, str | None] = {}
    steps: dict[str, list[dict[str, Any]]] = {}
    seen_step_ids: dict[str, set[int]] = {}
    step_session_ids: dict[tuple[str, int], str | None] = {}
    for line_number, record in enumerate(records[1:], start=2):
        kind = record.get("type")
        if kind == "meta":
            raise InputError(f"ATIF line {line_number} must not contain a second meta record")
        if not isinstance(kind, str) or kind not in {"session", "trajectory", "step", "extension"}:
            # ATIF readers must skip unknown record types for forward compatibility.
            continue
        if kind == "session":
            if not isinstance(record.get("session_id"), str) or not record["session_id"]:
                raise InputError(f"ATIF session record on line {line_number} needs session_id")
            if not isinstance(record.get("session"), dict):
                raise InputError(f"ATIF session record on line {line_number} needs a session object")
            session_id = record["session_id"]
            if session_id in session_bodies:
                raise InputError(f"duplicate ATIF session_id {session_id!r}")
            session_bodies[session_id] = record["session"]
            continue
        trajectory_id = record.get("trajectory_id")
        if not isinstance(trajectory_id, str) or not trajectory_id.strip():
            raise InputError(f"ATIF {kind} record on line {line_number} needs trajectory_id")
        if kind == "trajectory":
            body = record.get("trajectory")
            if not isinstance(body, dict) or not isinstance(body.get("agent"), dict):
                raise InputError(f"ATIF trajectory {trajectory_id!r} needs an agent object")
            if trajectory_id in trajectories:
                raise InputError(f"duplicate ATIF trajectory_id {trajectory_id!r}")
            session_id = record.get("session_id")
            if session_id is not None and (not isinstance(session_id, str) or not session_id):
                raise InputError(f"ATIF trajectory {trajectory_id!r} has an invalid session_id")
            trajectories[trajectory_id] = body
            session_ids[trajectory_id] = session_id
            steps.setdefault(trajectory_id, [])
            seen_step_ids.setdefault(trajectory_id, set())
        elif kind == "step":
            if trajectory_id not in trajectories:
                raise InputError(
                    f"ATIF step on line {line_number} appears before trajectory {trajectory_id!r}"
                )
            step = record.get("step")
            if not isinstance(step, dict):
                raise InputError(f"ATIF step record on line {line_number} needs a step object")
            step_id = _positive_step_id(step.get("step_id"), f"step on line {line_number}")
            step["step_id"] = step_id
            if not isinstance(step.get("source"), str) or step["source"] not in {
                "system", "user", "agent",
            }:
                raise InputError(f"ATIF step {trajectory_id!r}/{step_id} has an invalid source")
            if step_id in seen_step_ids.setdefault(trajectory_id, set()):
                raise InputError(f"duplicate ATIF step_id {step_id} in trajectory {trajectory_id!r}")
            existing_steps = steps.setdefault(trajectory_id, [])
            if existing_steps and step_id <= existing_steps[-1]["step_id"]:
                raise InputError(
                    f"ATIF trajectory {trajectory_id!r} step_id values must appear in ascending order"
                )
            seen_step_ids[trajectory_id].add(step_id)
            record_session = record.get("session_id")
            if record_session is not None and (not isinstance(record_session, str) or not record_session):
                raise InputError(f"ATIF step {trajectory_id!r}/{step_id} has an invalid session_id")
            step_session_ids[(trajectory_id, step_id)] = record_session
            existing_steps.append(step)
        else:
            extension = record.get("extension")
            if not isinstance(extension, dict):
                raise InputError(f"ATIF extension record on line {line_number} needs an extension object")

    if not trajectories:
        raise InputError("ATIF file contains no trajectory records")
    _validate_trajectory_lineage(trajectories)
    if "manifest" in meta:
        _validate_manifest_bodies(
            meta["manifest"], session_bodies, trajectories, session_ids
        )
    unknown_steps = sorted(set(steps) - set(trajectories))
    if unknown_steps:
        raise InputError(f"ATIF steps reference unknown trajectories: {', '.join(unknown_steps)}")
    for (trajectory_id, step_id), record_session in step_session_ids.items():
        if record_session is not None and session_ids[trajectory_id] not in (None, record_session):
            raise InputError(f"ATIF step {trajectory_id!r}/{step_id} has a mismatched session_id")

    traces: list[Trace] = []
    used_trace_ids: set[str] = set()
    for trajectory_id, trajectory in trajectories.items():
        ordered_step_ids = sorted(step["step_id"] for step in steps[trajectory_id])
        first_step_id = _positive_step_id(
            trajectory.get("first_step_id", 1), f"trajectory {trajectory_id!r} first_step_id"
        )
        if (
            ordered_step_ids
            and trajectory.get("parent_steps_excluded") is not True
            and first_step_id != 1
        ):
            raise InputError(
                f"self-contained ATIF trajectory {trajectory_id!r} must start at step_id 1"
            )
        expected_step_ids = list(range(first_step_id, first_step_id + len(ordered_step_ids)))
        if ordered_step_ids != expected_step_ids:
            raise InputError(
                f"ATIF trajectory {trajectory_id!r} step_id values must be contiguous from {first_step_id}"
            )
        step_count = trajectory.get("step_count")
        if step_count is not None and _non_negative_integer(
            step_count, f"trajectory {trajectory_id!r} step_count"
        ) != len(ordered_step_ids):
            raise InputError(
                f"ATIF trajectory {trajectory_id!r} step_count must match its serialized steps"
            )
        trace_id = _stable_id(f"atif-v2\0{session_ids[trajectory_id] or ''}\0{trajectory_id}", 32)
        if trace_id in used_trace_ids:
            raise InputError("ATIF trajectory IDs produced a duplicate trace ID")
        used_trace_ids.add(trace_id)
        extensions = trajectory.get("extensions", {})
        if not isinstance(extensions, dict):
            raise InputError(f"ATIF trajectory {trajectory_id!r} extensions must be an object")
        namespace = extensions.get("com.tracebench", {})
        if not isinstance(namespace, dict):
            namespace = {}
        explicit_case_id = namespace.get("case_id")
        if explicit_case_id is not None and (
            not isinstance(explicit_case_id, str) or not explicit_case_id.strip()
        ):
            raise InputError(f"ATIF trajectory {trajectory_id!r} has an invalid TraceBench case_id")
        parent_trajectory_id = trajectory.get("parent_trajectory_id")
        case_id = explicit_case_id or (trajectory_id if parent_trajectory_id is None else None)

        final_metrics = trajectory.get("final_metrics")
        if final_metrics is not None and not isinstance(final_metrics, dict):
            raise InputError(f"ATIF trajectory {trajectory_id!r} final_metrics must be an object")
        final_metrics = final_metrics or {}
        final_input_tokens = final_metrics.get("total_input_tokens")
        final_output_tokens = final_metrics.get("total_output_tokens")
        for label, count in (
            ("total_input_tokens", final_input_tokens),
            ("total_output_tokens", final_output_tokens),
        ):
            if count is not None:
                final_metrics[label] = _token_count(
                    count, f"trajectory {trajectory_id!r} final_metrics.{label}"
                )
        final_input_tokens = final_metrics.get("total_input_tokens")
        final_output_tokens = final_metrics.get("total_output_tokens")

        agent = trajectory["agent"]
        agent_attributes: dict[str, Any] = {}
        agent_name = agent.get("name")
        if isinstance(agent_name, str) and agent_name.strip():
            agent_attributes["atif.agent.name"] = agent_name
        model = agent.get("model")
        model_name = model.get("name") if isinstance(model, dict) else None
        if isinstance(model_name, str) and model_name.strip():
            agent_attributes["atif.agent.model.name"] = model_name

        spans: list[Span] = []
        span_ids: set[str] = set()
        action_span_ids: dict[str, str] = {}
        ordered_steps = sorted(steps[trajectory_id], key=lambda item: item["step_id"])
        timing_complete = bool(ordered_steps)
        previous_end = 0
        final_agent_step: dict[str, Any] | None = None
        for step in ordered_steps:
            step_id = step["step_id"]
            if "start_time" in step and "end_time" in step:
                step_start = _timestamp_ns(step["start_time"], f"step {step_id} start_time")
                step_end = _timestamp_ns(step["end_time"], f"step {step_id} end_time")
                if step_end < step_start:
                    raise InputError(f"ATIF step {trajectory_id!r}/{step_id} ends before it starts")
            else:
                timing_complete = False
                step_start = (
                    _timestamp_ns(step["start_time"], f"step {step_id} start_time")
                    if "start_time" in step else previous_end
                )
                step_end = (
                    _timestamp_ns(step["end_time"], f"step {step_id} end_time")
                    if "end_time" in step else step_start
                )
                if step_end < step_start:
                    raise InputError(f"ATIF step {trajectory_id!r}/{step_id} ends before it starts")
            previous_end = step_end
            step_span_id = _stable_id(f"{trajectory_id}\0step\0{step_id}", 16)
            span_ids.add(step_span_id)
            step_attrs: dict[str, Any] = {
                **agent_attributes,
                "tracebench.case_id": case_id,
                "atif.session_id": session_ids[trajectory_id],
                "atif.trajectory_id": trajectory_id,
                "atif.step_id": step_id,
                "atif.source": step["source"],
                "tracebench.timing_inferred": not ("start_time" in step and "end_time" in step),
            }
            compaction = step.get("compaction")
            if compaction is not None:
                if not isinstance(compaction, dict):
                    raise InputError(f"ATIF step {trajectory_id!r}/{step_id} compaction must be an object")
                for key in ("trigger", "boundary", "compaction_trajectory_id"):
                    value = compaction.get(key)
                    if value is not None:
                        if not isinstance(value, str) or not value:
                            raise InputError(
                                f"ATIF step {trajectory_id!r}/{step_id} compaction {key} must be a non-empty string"
                            )
                        step_attrs[f"atif.compaction.{key}"] = value
                for key in ("event_id_start", "event_id_end"):
                    value = compaction.get(key)
                    if value is not None:
                        if not isinstance(value, str) or not value:
                            raise InputError(
                                f"ATIF step {trajectory_id!r}/{step_id} compaction {key} must be a non-empty string"
                            )
                        step_attrs[f"atif.compaction.{key}"] = value
                for key in ("step_id_start", "step_id_end"):
                    if key in compaction:
                        step_attrs[f"atif.compaction.{key}"] = _positive_step_id(
                            compaction[key], f"step {step_id} compaction {key}"
                        )
                if (
                    "step_id_start" in compaction
                    and "step_id_end" in compaction
                    and step_attrs["atif.compaction.step_id_end"]
                    < step_attrs["atif.compaction.step_id_start"]
                ):
                    raise InputError(
                        f"ATIF step {trajectory_id!r}/{step_id} compaction step range is reversed"
                    )
                for key in ("tokens_before", "tokens_after"):
                    if key in compaction:
                        step_attrs[f"atif.compaction.{key}"] = _non_negative_integer(
                            compaction[key], f"step {step_id} compaction {key}"
                        )
            original = step.get("original_trajectory_id")
            if isinstance(original, str):
                step_attrs["atif.original_trajectory_id"] = original
            if step["source"] == "agent":
                step_attrs["gen_ai.operation.name"] = "chat"
                metrics = step.get("metrics", {})
                if isinstance(metrics, dict):
                    input_tokens = _optional_token_count(metrics.get("input_tokens"))
                    if input_tokens is not None:
                        step_attrs["gen_ai.usage.input_tokens"] = input_tokens
                    output_tokens = _optional_token_count(metrics.get("output_tokens"))
                    if output_tokens is not None:
                        step_attrs["gen_ai.usage.output_tokens"] = output_tokens
                if step.get("error") is not None or step.get("stop_reason") == "errored":
                    step_status = "ERROR"
                else:
                    step_status = "OK"
                if step.get("content") and any(
                    isinstance(part, dict) and part.get("type") == "text"
                    and isinstance(part.get("text"), str)
                    for part in step["content"]
                ):
                    final_agent_step = step
            else:
                step_status = "UNSET"
            spans.append(Span(
                trace_id, step_span_id, None, f"atif.step.{step['source']}",
                step_start, step_end, step_status, step_attrs,
            ))

            actions = step.get("actions", [])
            if not isinstance(actions, list):
                raise InputError(f"ATIF step {trajectory_id!r}/{step_id} actions must be an array")
            for action_index, action in enumerate(actions):
                if not isinstance(action, dict):
                    raise InputError(f"ATIF action {trajectory_id!r}/{step_id}/{action_index + 1} must be an object")
                action_id = action.get("action_id")
                if not isinstance(action_id, str) or not action_id:
                    raise InputError(f"ATIF action {trajectory_id!r}/{step_id} needs action_id")
                if action_id in action_span_ids:
                    raise InputError(f"duplicate ATIF action_id {action_id!r} in trajectory {trajectory_id!r}")
                action_span_id = _stable_id(f"{trajectory_id}\0action\0{action_id}", 16)
                if action_span_id in span_ids:
                    raise InputError(f"ATIF identifiers produced a duplicate span ID in {trajectory_id!r}")
                span_ids.add(action_span_id)
                action_span_ids[action_id] = action_span_id
                if "start_time" in action and "end_time" in action:
                    action_start = _timestamp_ns(action["start_time"], f"action {action_id} start_time")
                    action_end = _timestamp_ns(action["end_time"], f"action {action_id} end_time")
                    if action_end < action_start:
                        raise InputError(f"ATIF action {action_id!r} ends before it starts")
                else:
                    timing_complete = False
                    action_start = (
                        _timestamp_ns(action["start_time"], f"action {action_id} start_time")
                        if "start_time" in action else step_start
                    )
                    action_end = (
                        _timestamp_ns(action["end_time"], f"action {action_id} end_time")
                        if "end_time" in action else action_start
                    )
                    if action_end < action_start:
                        raise InputError(f"ATIF action {action_id!r} ends before it starts")
                action_type = action.get("type", "tool")
                if not isinstance(action_type, str):
                    raise InputError(f"ATIF action {action_id!r} has an invalid type")
                action_name = action.get("name", action_type)
                if not isinstance(action_name, str) or not action_name.strip():
                    raise InputError(f"ATIF action {action_id!r} needs a non-empty name")
                attributes: dict[str, Any] = {
                    **agent_attributes,
                    "tracebench.case_id": case_id,
                    "atif.session_id": session_ids[trajectory_id],
                    "atif.trajectory_id": trajectory_id,
                    "atif.step_id": step_id,
                    "atif.action_id": action_id,
                    "atif.action_type": action_type,
                    "tracebench.timing_inferred": not ("start_time" in action and "end_time" in action),
                }
                if action_type == "tool":
                    attributes["tool.name"] = action_name
                    attributes["tool.call_id"] = action_id
                    canonical = action.get("canonical")
                    if isinstance(canonical, dict) and isinstance(canonical.get("type"), str):
                        attributes["tool.canonical_name"] = canonical["type"]
                    if isinstance(action.get("arguments"), dict):
                        attributes["tool.arguments"] = action["arguments"]
                    output = _text_output(action.get("output"))
                    if output:
                        attributes["tool.result"] = output
                approval = action.get("approval")
                if isinstance(approval, dict) and isinstance(approval.get("decision"), str):
                    attributes["approval.outcome"] = approval["decision"]
                if action.get("errored") is True or isinstance(action.get("error"), dict):
                    status = "ERROR"
                else:
                    status = "ERROR" if _action_failed(action) else "OK"
                parent_action = action.get("parent_action_id")
                if parent_action is not None and (
                    not isinstance(parent_action, str) or not parent_action
                ):
                    raise InputError(f"ATIF action {action_id!r} has an invalid parent_action_id")
                parent_span_id = (
                    _stable_id(f"{trajectory_id}\0action\0{parent_action}", 16)
                    if isinstance(parent_action, str) and parent_action else step_span_id
                )
                spans.append(Span(
                    trace_id, action_span_id, parent_span_id, action_name,
                    action_start, action_end, status, attributes,
                ))
                if isinstance(approval, dict):
                    decision = approval.get("decision")
                    decision_time = approval.get("decision_time")
                    if isinstance(decision, str) and decision_time is not None:
                        decision_ns = _timestamp_ns(decision_time, f"action {action_id} approval decision_time")
                        approval_span_id = _stable_id(f"{trajectory_id}\0approval\0{action_id}", 16)
                        span_ids.add(approval_span_id)
                        spans.append(Span(
                            trace_id, approval_span_id, step_span_id, "atif.approval",
                            decision_ns, decision_ns, "OK",
                            {
                                **agent_attributes,
                                "approval.outcome": decision,
                                "atif.action_id": action_id,
                            },
                        ))

        if final_agent_step is not None:
            response = _text_output(final_agent_step.get("content"))
            if response:
                final_id = _stable_id(
                    f"{trajectory_id}\0step\0{final_agent_step['step_id']}", 16
                )
                index = next(i for i, span in enumerate(spans) if span.span_id == final_id)
                attrs = dict(spans[index].attributes)
                attrs["final_response"] = response
                spans[index] = Span(
                    spans[index].trace_id, spans[index].span_id, spans[index].parent_span_id,
                    spans[index].name, spans[index].start_ns, spans[index].end_ns,
                    spans[index].status, attrs,
                )
        span_id_set = {span.span_id for span in spans}
        orphans = tuple(sorted(
            span.span_id for span in spans
            if span.parent_span_id is not None and span.parent_span_id not in span_id_set
        ))
        traces.append(Trace(
            trace_id=trace_id,
            spans=tuple(sorted(spans, key=lambda span: (span.start_ns, span.span_id))),
            case_id=case_id,
            orphan_span_ids=orphans,
            timing_complete=timing_complete,
            source_format="atif-v2",
            session_id=session_ids[trajectory_id],
            trajectory_id=trajectory_id,
            parent_trajectory_id=parent_trajectory_id,
            parent_reason=(
                trajectory.get("parent_reason")
                if isinstance(trajectory.get("parent_reason"), str) else None
            ),
            trajectory_status=(
                trajectory.get("status") if isinstance(trajectory.get("status"), str) else None
            ),
            parent_steps_excluded=trajectory.get("parent_steps_excluded"),
            atif_final_input_tokens=final_input_tokens,
            atif_final_output_tokens=final_output_tokens,
        ))
    return traces
