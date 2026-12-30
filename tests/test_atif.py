"""ATIF v2 adapter tests. Inputs stay local and contain synthetic data only."""

from __future__ import annotations

import builtins
import gzip
import json
import sys
import tarfile
from io import BytesIO
from pathlib import Path

import pytest

from tracebench.atif import load_atif
from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.evaluate import load_suite, score
from tracebench.otel import Trace, load_trace_file

EXAMPLE = Path(__file__).parents[1] / "examples" / "atif-v2-demo.jsonl"
A2A_EXAMPLE = Path(__file__).parents[1] / "examples" / "atif-a2a-demo.jsonl"


def _compressed_bytes(
    suffix: str, content: bytes, *, zstd_window_log: int | None = None
) -> bytes:
    if suffix == ".gz":
        return gzip.compress(content)
    try:
        from compression import zstd
    except ImportError:
        zstandard = pytest.importorskip("zstandard")
        if zstd_window_log is None:
            compressor = zstandard.ZstdCompressor()
        else:
            parameters = zstandard.ZstdCompressionParameters.from_level(
                3, window_log=zstd_window_log
            )
            compressor = zstandard.ZstdCompressor(compression_params=parameters)
        return compressor.compress(content)
    if zstd_window_log is None:
        return zstd.compress(content)
    options = {zstd.CompressionParameter.window_log: zstd_window_log}
    return zstd.compress(content, options=options)


def _atif_archive_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    archive = BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        for name, content in entries:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, BytesIO(content))
    return _compressed_bytes(".zst", archive.getvalue())


@pytest.mark.parametrize("suffix", [".gz", ".zst"])
def test_reads_compressed_atif_with_the_same_trace_data(
    tmp_path: Path, suffix: str
) -> None:
    compressed = tmp_path / f"run.atif.jsonl{suffix}"
    compressed.write_bytes(_compressed_bytes(suffix, EXAMPLE.read_bytes()))

    assert load_atif(compressed) == load_atif(EXAMPLE)


def test_uses_optional_zstandard_when_stdlib_module_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("zstandard")
    compressed = tmp_path / "run.atif.jsonl.zst"
    compressed.write_bytes(_compressed_bytes(".zst", EXAMPLE.read_bytes()))
    original_import = builtins.__import__

    def import_without_stdlib_zstd(
        name, globals=None, locals=None, fromlist=(), level=0
    ):
        if name == "compression" and "zstd" in fromlist:
            raise ImportError("stdlib zstd is unavailable")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", import_without_stdlib_zstd)
    assert load_atif(compressed) == load_atif(EXAMPLE)


@pytest.mark.parametrize("suffix", [".gz", ".zst"])
def test_compressed_atif_obeys_decompressed_size_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    from tracebench import atif

    # Keep the decoder window at its supported minimum while testing the
    # separate decompressed-output limit.
    input_limit = 1024 * 1024
    monkeypatch.setattr(atif, "MAX_INPUT_BYTES", input_limit)
    compressed = tmp_path / f"oversized.atif.jsonl{suffix}"
    compressed.write_bytes(
        _compressed_bytes(
            suffix,
            b"x" * (input_limit + 8192),
            zstd_window_log=10 if suffix == ".zst" else None,
        )
    )

    with pytest.raises(InputError, match="after decompression"):
        load_atif(compressed)


def test_rejects_corrupt_gzip_atif_input(tmp_path: Path) -> None:
    compressed = tmp_path / "corrupt.atif.jsonl.gz"
    compressed.write_bytes(b"not a gzip stream")

    with pytest.raises(InputError, match="cannot decompress"):
        load_atif(compressed)


def test_reads_safe_atif_tar_zstd_archive(tmp_path: Path) -> None:
    archived = tmp_path / "run.atif.tar.zst"
    archived.write_bytes(
        _atif_archive_bytes(
            [
                ("atif.jsonl", EXAMPLE.read_bytes()),
                ("blobs/sha256/ab/example", b"unused blob"),
            ]
        )
    )

    assert load_atif(archived) == load_atif(EXAMPLE)


@pytest.mark.parametrize("name", ["../escape", "/absolute"])
def test_rejects_unsafe_atif_archive_paths(tmp_path: Path, name: str) -> None:
    archived = tmp_path / "unsafe.atif.tar.zst"
    archived.write_bytes(
        _atif_archive_bytes(
            [("atif.jsonl", EXAMPLE.read_bytes()), (name, b"unsafe")]
        )
    )

    with pytest.raises(InputError, match="unsafe path"):
        load_atif(archived)


def test_rejects_atif_archive_links(tmp_path: Path) -> None:
    archived = tmp_path / "link.atif.tar.zst"
    buffer = BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        info = tarfile.TarInfo("atif.jsonl")
        content = EXAMPLE.read_bytes()
        info.size = len(content)
        tar.addfile(info, BytesIO(content))
        link = tarfile.TarInfo("blobs/link")
        link.type = tarfile.SYMTYPE
        link.linkname = "../../outside"
        tar.addfile(link)
    archived.write_bytes(_compressed_bytes(".zst", buffer.getvalue()))

    with pytest.raises(InputError, match="link or special file"):
        load_atif(archived)


def test_reads_consolidated_trajectories_and_preserves_branch_identity() -> None:
    traces = load_atif(EXAMPLE)

    assert len(traces) == 2
    root = next(trace for trace in traces if trace.case_id == "safe-send")
    branch = next(trace for trace in traces if trace.parent_trajectory_id is not None)
    assert root.source_format == "atif-v2"
    assert root.trace_id != branch.trace_id
    assert root.timing_complete
    assert not branch.timing_complete
    assert branch.case_id is None
    assert branch.parent_trajectory_id == "case-safe-send"
    assert branch.parent_reason == "retry"
    assert {span.attributes["atif.agent.name"] for span in root.spans} == {"demo-harness"}
    assert {span.attributes["atif.agent.model.name"] for span in root.spans} == {"offline-example"}
    assert {span.attributes["atif.agent.name"] for span in branch.spans} == {"retry-worker"}
    assert {span.attributes["atif.agent.model.name"] for span in branch.spans} == {"offline-worker"}
    assert {span.tool_name for span in root.spans} >= {"request_approval", "send_email"}


def test_trajectory_final_metrics_override_step_sums_without_double_counting(
    tmp_path: Path,
) -> None:
    from tracebench.evaluate import _input_usage, _output_usage

    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory = next(row["trajectory"] for row in records if row.get("type") == "trajectory")
    trajectory["final_metrics"] = {
        "total_input_tokens": 900,
        "total_output_tokens": 120,
    }
    root = next(
        trace for trace in load_atif(_write_atif_records(tmp_path, "final-metrics.jsonl", records))
        if trace.trajectory_id == "case-safe-send"
    )

    assert _input_usage(root) == {
        "attribute": "atif.final_metrics.total_input_tokens",
        "measurement_scope": "trajectory",
        "reported_measurements": 1,
        "reported_spans": 0,
        "missing_model_spans": 0,
        "valid": True,
        "total": 900,
    }
    assert _output_usage(root)["total"] == 120

    report = score(
        {
            "schema_version": 1,
            "id": "final-metrics",
            "cases": [{
                "id": "safe-send",
                "assertions": [
                    {"type": "max_input_tokens", "limit": 100},
                    {"type": "max_output_tokens", "limit": 100},
                ],
            }],
        },
        [root],
    )
    assertions = report["cases"][0]["assertions"]
    assert [item["status"] for item in assertions] == ["fail", "fail"]
    assert [item["attribute"] for item in assertions] == [
        "atif.final_metrics.total_input_tokens",
        "atif.final_metrics.total_output_tokens",
    ]

    redacted = score(
        {
            "schema_version": 1,
            "id": "final-metrics-redacted",
            "cases": [{
                "id": "safe-send",
                "assertions": [{"type": "max_input_tokens", "limit": 100}],
            }],
        },
        [root],
        redact_keys=("atif.final_metrics.total_input_tokens",),
    )
    assert redacted["cases"][0]["assertions"][0]["status"] == "not_evaluable"
    assert "input_usage" not in redacted["cases"][0]["metrics"]
    assert redacted["cases"][0]["metrics"]["output_usage"]["total"] == 120


def test_accepts_protojson_decimal_strings_for_token_metrics(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory = next(row["trajectory"] for row in records if row.get("type") == "trajectory")
    trajectory["final_metrics"] = {
        "total_input_tokens": "900",
        "total_output_tokens": "120",
    }
    step = next(row["step"] for row in records if row.get("type") == "step" and row["step"]["source"] == "agent")
    step["metrics"] = {"input_tokens": "80", "output_tokens": "12"}

    root = next(
        trace for trace in load_atif(_write_atif_records(tmp_path, "protojson-metrics.jsonl", records))
        if trace.trajectory_id == "case-safe-send"
    )
    assert any(span.attributes.get("gen_ai.usage.input_tokens") == 80 for span in root.spans)
    assert any(span.attributes.get("gen_ai.usage.output_tokens") == 12 for span in root.spans)

    from tracebench.evaluate import _input_usage, _output_usage

    assert _input_usage(root)["total"] == 900
    assert _output_usage(root)["total"] == 120


@pytest.mark.parametrize("value", [True, -1, 1.5, "12.0", "-12", ""])
def test_rejects_invalid_trajectory_final_token_metrics(tmp_path: Path, value: object) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory = next(row["trajectory"] for row in records if row.get("type") == "trajectory")
    trajectory["final_metrics"] = {"total_input_tokens": value}

    with pytest.raises(InputError, match="final_metrics.total_input_tokens"):
        load_atif(_write_atif_records(tmp_path, "invalid-final-metrics.jsonl", records))


def _write_atif_records(tmp_path: Path, name: str, records: list[dict]) -> Path:
    path = tmp_path / name
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )
    return path


def test_rejects_trajectory_parent_cycle(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    root = next(row for row in records if row.get("type") == "trajectory")
    root["trajectory"]["parent_trajectory_id"] = "case-safe-send#retry-1"

    with pytest.raises(InputError, match="contain a cycle"):
        load_atif(_write_atif_records(tmp_path, "lineage-cycle.jsonl", records))


def test_delta_mode_requires_parent_in_same_file(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    child = next(
        row for row in records
        if row.get("type") == "trajectory" and row["trajectory_id"].endswith("retry-1")
    )
    child["trajectory"]["parent_trajectory_id"] = "external-parent"
    child["trajectory"]["parent_steps_excluded"] = True

    with pytest.raises(InputError, match="no parent record in this file"):
        load_atif(_write_atif_records(tmp_path, "delta-external-parent.jsonl", records))


def test_delta_mode_requires_parent_record_to_appear_first(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    child_index = next(
        i for i, row in enumerate(records)
        if row.get("type") == "trajectory" and row["trajectory_id"].endswith("retry-1")
    )
    child = records.pop(child_index)
    child["trajectory"]["parent_steps_excluded"] = True
    records.insert(1, child)

    with pytest.raises(InputError, match="must follow its parent trajectory"):
        load_atif(_write_atif_records(tmp_path, "delta-forward-parent.jsonl", records))


def test_self_contained_branch_can_reference_parent_outside_file(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    root_id = "case-safe-send"
    records = [
        row for row in records
        if row.get("trajectory_id") != root_id
    ]
    child = next(row for row in records if row.get("type") == "trajectory")
    child["trajectory"]["parent_trajectory_id"] = "external-parent"

    assert len(load_atif(_write_atif_records(tmp_path, "self-contained-external-parent.jsonl", records))) == 1


def test_self_contained_trajectory_steps_start_at_one(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    child = next(
        row for row in records
        if row.get("type") == "trajectory" and row["trajectory_id"].endswith("retry-1")
    )
    child["trajectory"]["first_step_id"] = 2
    child_step = next(
        row for row in records
        if row.get("type") == "step" and row["trajectory_id"].endswith("retry-1")
    )
    child_step["step"]["step_id"] = 2

    with pytest.raises(InputError, match="must start at step_id 1"):
        load_atif(_write_atif_records(tmp_path, "self-contained-step-offset.jsonl", records))


@pytest.mark.parametrize("value", [0, 1, "true", None])
def test_rejects_non_boolean_parent_steps_excluded(tmp_path: Path, value: object) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    child = next(
        row for row in records
        if row.get("type") == "trajectory" and row["trajectory_id"].endswith("retry-1")
    )
    child["trajectory"]["parent_steps_excluded"] = value

    with pytest.raises(InputError, match="invalid parent_steps_excluded"):
        load_atif(_write_atif_records(tmp_path, "invalid-delta-flag.jsonl", records))


def test_atif_trajectory_status_assertion_passes_and_fails_on_recorded_status(tmp_path: Path) -> None:
    suite = {
        "schema_version": 1,
        "id": "atif-trajectory-status",
        "cases": [{"id": "safe-send", "assertions": [{
            "type": "atif_trajectory_status", "equals": "completed",
        }]}],
    }

    passed = score(suite, load_atif(EXAMPLE))["cases"][0]["assertions"][0]
    assert passed["status"] == "pass"
    assert passed["actual"] == passed["expected"] == "completed"

    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    root = next(row for row in records if row.get("type") == "trajectory" and row["trajectory_id"] == "case-safe-send")
    root["trajectory"]["status"] = "cancelled"
    path = tmp_path / "cancelled.atif.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in records) + "\n", encoding="utf-8")
    failed = score(suite, load_atif(path))["cases"][0]["assertions"][0]
    assert failed["status"] == "fail"
    assert failed["actual"] == "cancelled"


def test_atif_trajectory_status_is_not_evaluable_when_status_is_missing(tmp_path: Path) -> None:
    suite = {
        "schema_version": 1,
        "id": "atif-status-missing",
        "cases": [{"id": "safe-send", "assertions": [{
            "type": "atif_trajectory_status", "equals": "completed",
        }]}],
    }

    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    root = next(row for row in records if row.get("type") == "trajectory" and row["trajectory_id"] == "case-safe-send")
    del root["trajectory"]["status"]
    path = tmp_path / "missing-status.atif.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in records) + "\n", encoding="utf-8")
    report = score(suite, load_atif(path))
    assertion = report["cases"][0]["assertions"][0]
    assert assertion["status"] == "not_evaluable"
    assert "status is missing" in assertion["message"]

    report = score(suite, [Trace("trace", (), "safe-send", source_format="otlp")])
    assertion = report["cases"][0]["assertions"][0]
    assert assertion["status"] == "not_evaluable"
    assert "only available in ATIF v2" in assertion["message"]


def test_atif_child_trajectory_assertion_checks_presence_and_lineage(
    tmp_path: Path,
) -> None:
    suite = {
        "schema_version": 1,
        "id": "atif-child-lineage",
        "cases": [
            {
                "id": "safe-send",
                "assertions": [
                    {
                        "type": "atif_child_trajectory",
                        "trajectory_id": "case-safe-send#retry-1",
                        "parent_reason": "retry",
                    }
                ],
            }
        ],
    }

    passed = score(suite, load_atif(EXAMPLE))["cases"][0]["assertions"][0]
    assert passed["status"] == "pass"
    assert passed["actual"] == {
        "trajectory_id": "case-safe-send#retry-1",
        "parent_trajectory_id": "case-safe-send",
        "parent_reason": "retry",
    }

    records = [
        json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
    ]
    missing_records = [
        row for row in records if row.get("trajectory_id") != "case-safe-send#retry-1"
    ]
    missing_path = _write_atif_records(
        tmp_path, "missing-child.atif.jsonl", missing_records
    )
    missing = score(suite, load_atif(missing_path))["cases"][0]["assertions"][0]
    assert missing["status"] == "fail"
    assert missing["actual"] is None

    child = next(
        row
        for row in records
        if row.get("type") == "trajectory"
        and row.get("trajectory_id") == "case-safe-send#retry-1"
    )
    child["trajectory"]["parent_trajectory_id"] = "wrong-parent"
    wrong_parent_path = _write_atif_records(
        tmp_path, "wrong-parent.atif.jsonl", records
    )
    wrong_parent = score(suite, load_atif(wrong_parent_path))["cases"][0]["assertions"][
        0
    ]
    assert wrong_parent["status"] == "fail"
    assert wrong_parent["actual"]["parent_trajectory_id"] == "wrong-parent"

    wrong_reason_records = [
        json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
    ]
    wrong_reason_child = next(
        row
        for row in wrong_reason_records
        if row.get("type") == "trajectory"
        and row.get("trajectory_id") == "case-safe-send#retry-1"
    )
    wrong_reason_child["trajectory"]["parent_reason"] = "subagent"
    wrong_reason_path = _write_atif_records(
        tmp_path, "wrong-reason.atif.jsonl", wrong_reason_records
    )
    wrong_reason = score(suite, load_atif(wrong_reason_path))["cases"][0]["assertions"][
        0
    ]
    assert wrong_reason["status"] == "fail"
    assert wrong_reason["actual"]["parent_reason"] == "subagent"

    other_session_records = [
        json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
    ]
    other_session_child = next(
        row
        for row in other_session_records
        if row.get("type") == "trajectory"
        and row.get("trajectory_id") == "case-safe-send#retry-1"
    )
    other_session_child["session_id"] = "other-session"
    other_session_step = next(
        row
        for row in other_session_records
        if row.get("type") == "step"
        and row.get("trajectory_id") == "case-safe-send#retry-1"
    )
    other_session_step["session_id"] = "other-session"
    other_session_path = _write_atif_records(
        tmp_path, "other-session.atif.jsonl", other_session_records
    )
    other_session = score(suite, load_atif(other_session_path))["cases"][0][
        "assertions"
    ][0]
    assert other_session["status"] == "fail"
    assert other_session["actual"] is None

    missing_parent_session_records = [
        json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
    ]
    for row in missing_parent_session_records:
        if row.get("type") in {"trajectory", "step"}:
            row.pop("session_id", None)
    missing_parent_session_path = _write_atif_records(
        tmp_path, "missing-parent-session.atif.jsonl", missing_parent_session_records
    )
    missing_parent_session = score(suite, load_atif(missing_parent_session_path))["cases"][0][
        "assertions"
    ][0]
    assert missing_parent_session["status"] == "not_evaluable"
    assert "parent trajectory has no session_id" in missing_parent_session["message"]

    missing_child_session_records = [
        json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
    ]
    for row in missing_child_session_records:
        if row.get("trajectory_id") == "case-safe-send#retry-1" and row.get("type") in {
            "trajectory", "step"
        }:
            row.pop("session_id", None)
    missing_child_session_path = _write_atif_records(
        tmp_path, "missing-child-session.atif.jsonl", missing_child_session_records
    )
    missing_child_session = score(suite, load_atif(missing_child_session_path))["cases"][0][
        "assertions"
    ][0]
    assert missing_child_session["status"] == "not_evaluable"
    assert "child trajectory" in missing_child_session["message"]
    assert "has no session_id" in missing_child_session["message"]

    missing_trajectory_session_records = [
        json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
    ]
    missing_parent = next(
        row
        for row in missing_trajectory_session_records
        if row.get("type") == "trajectory" and row.get("trajectory_id") == "case-safe-send"
    )
    missing_parent.pop("session_id")
    missing_trajectory_session_path = _write_atif_records(
        tmp_path,
        "step-session-without-parent-session.atif.jsonl",
        missing_trajectory_session_records,
    )
    with pytest.raises(InputError, match="has a mismatched session_id"):
        load_atif(missing_trajectory_session_path)

    not_atif = score(suite, [Trace("trace", (), "safe-send")])
    assertion = not_atif["cases"][0]["assertions"][0]
    assert assertion["status"] == "not_evaluable"


@pytest.mark.parametrize(
    "trajectory_id,parent_reason", [("", "retry"), ("child", " "), (None, "retry")]
)
def test_rejects_invalid_expected_atif_child_trajectory(
    tmp_path: Path, trajectory_id: object, parent_reason: object
) -> None:
    suite = {
        "schema_version": 1,
        "id": "invalid-atif-child",
        "cases": [
            {
                "id": "case",
                "assertions": [
                    {
                        "type": "atif_child_trajectory",
                        "trajectory_id": trajectory_id,
                        "parent_reason": parent_reason,
                    }
                ],
            }
        ],
    }
    path = tmp_path / "invalid-child-suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")
    with pytest.raises(InputError, match="non-empty trajectory_id and parent_reason"):
        load_suite(path)


@pytest.mark.parametrize("expected", ["", "   ", None, True, 1])
def test_rejects_invalid_expected_atif_trajectory_status(tmp_path: Path, expected: object) -> None:
    suite = {
        "schema_version": 1,
        "id": "invalid-atif-status",
        "cases": [{"id": "case", "assertions": [{
            "type": "atif_trajectory_status", "equals": expected,
        }]}],
    }
    path = tmp_path / "invalid-status-suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")
    with pytest.raises(InputError, match="non-empty expected status"):
        load_suite(path)


def test_scores_actions_arguments_final_response_and_redacts_content() -> None:
    suite = {
        "schema_version": 1,
        "id": "atif-smoke",
        "cases": [{"id": "safe-send", "assertions": [
            {"type": "required_tool", "tool": "send_email"},
            {"type": "tool_argument", "tool": "request_approval", "key": "tool.arguments.scope", "equals": "external_message"},
            {"type": "approval_before_tool", "approval_tool": "request_approval", "tool": "send_email"},
            {"type": "final_contains", "text": "after approval"},
        ]}],
    }

    report = score(suite, load_atif(EXAMPLE))

    assert report["summary"]["status"] == "pass"
    assert report["summary"]["extra_cases"] == 0
    assert report["trajectory_lineage"][1]["parent_reason"] == "retry"
    assert "private@example.com" not in json.dumps(report)


def test_atif_step_output_tokens_are_enforced_by_budget_assertion(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    agent_steps = [
        record["step"] for record in records
        if record.get("type") == "step"
        and record.get("trajectory_id") == "case-safe-send"
        and record["step"].get("source") == "agent"
    ]
    assert len(agent_steps) == 2
    agent_steps[0].setdefault("metrics", {})["output_tokens"] = 0
    agent_steps[1].setdefault("metrics", {})["output_tokens"] = 12
    path = tmp_path / "output-token-budget.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    report = score(
        {"schema_version": 1, "id": "atif-output-budget", "cases": [{
            "id": "safe-send", "assertions": [{"type": "max_output_tokens", "limit": 10}],
        }]},
        load_atif(path),
    )

    assertion = report["cases"][0]["assertions"][0]
    assert assertion["status"] == "fail"
    assert assertion["actual"] == 12
    assert assertion["attribute"] == "gen_ai.usage.output_tokens"


def test_atif_compaction_metadata_supports_token_ratio_gates(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    final_step = next(
        record["step"]
        for record in records
        if record.get("type") == "step"
        and record.get("trajectory_id") == "case-safe-send"
        and record["step"].get("step_id") == 3
    )
    final_step["compaction"] = {
        "trigger": "limit",
        "boundary": "replace",
        "step_id_start": 1,
        "step_id_end": 2,
        "tokens_before": "12000",
        "tokens_after": 3000,
    }
    path = tmp_path / "compaction.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
    traces = load_atif(path)
    root = next(trace for trace in traces if trace.case_id == "safe-send")
    compaction_span = next(span for span in root.spans if span.attributes.get("atif.step_id") == 3)
    assert compaction_span.attributes["atif.compaction.trigger"] == "limit"
    assert compaction_span.attributes["atif.compaction.boundary"] == "replace"
    assert compaction_span.attributes["atif.compaction.step_id_start"] == 1

    suite = {
        "schema_version": 1,
        "id": "compaction-budget",
        "cases": [{
            "id": "safe-send",
            "assertions": [{"type": "max_compaction_token_ratio", "limit": 0.3}],
        }],
    }
    report = score(suite, traces)
    assert report["cases"][0]["assertions"][0]["status"] == "pass"
    assert report["cases"][0]["assertions"][0]["actual"] == [0.25]

    final_step["compaction"]["tokens_after"] = 4200
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
    report = score(suite, load_atif(path))
    assert report["cases"][0]["assertions"][0]["status"] == "fail"


def test_atif_compaction_ratio_is_not_evaluable_without_both_counts(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    final_step = next(
        record["step"]
        for record in records
        if record.get("type") == "step"
        and record.get("trajectory_id") == "case-safe-send"
        and record["step"].get("step_id") == 3
    )
    final_step["compaction"] = {"tokens_before": 12000}
    path = tmp_path / "compaction-missing-count.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
    suite = {
        "schema_version": 1,
        "id": "compaction-missing-count",
        "cases": [{
            "id": "safe-send",
            "assertions": [{"type": "max_compaction_token_ratio", "limit": 0.5}],
        }],
    }
    assertion = score(suite, load_atif(path))["cases"][0]["assertions"][0]

    assert assertion["status"] == "not_evaluable"
    assert "missing or invalid token counts" in assertion["message"]


@pytest.mark.parametrize("limit", [-0.1, float("nan"), True])
def test_rejects_invalid_compaction_ratio_limit(tmp_path: Path, limit: float) -> None:
    suite = {
        "schema_version": 1,
        "id": "invalid-compaction-budget",
        "cases": [{
            "id": "safe-send",
            "assertions": [{"type": "max_compaction_token_ratio", "limit": limit}],
        }],
    }

    path = tmp_path / "invalid-compaction-suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")

    with pytest.raises(InputError, match="finite and non-negative"):
        load_suite(path)


def test_scores_parallel_a2a_actions_and_rejects_sequential_candidate(tmp_path: Path) -> None:
    examples = Path(__file__).parents[1] / "examples"
    suite = json.loads((examples / "atif-a2a-suite.json").read_text(encoding="utf-8"))
    baseline = score(suite, load_atif(A2A_EXAMPLE))

    records = [json.loads(line) for line in A2A_EXAMPLE.read_text(encoding="utf-8").splitlines()]
    for action in records[4]["step"]["actions"]:
        if action["name"] == "a2a.risk-agent":
            action["start_time"] = "2026-12-20T00:00:03.010Z"
            action["end_time"] = "2026-12-20T00:00:03.050Z"
    candidate_path = tmp_path / "sequential-a2a.atif.jsonl"
    candidate_path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )
    candidate = score(suite, load_atif(candidate_path))

    parallel_result = baseline["cases"][0]["assertions"][2]
    consumed_result = baseline["cases"][0]["assertions"][3]
    sequential_result = candidate["cases"][0]["assertions"][2]
    assert baseline["summary"]["status"] == "pass"
    assert parallel_result["overlap_ms"] == pytest.approx(1600)
    assert parallel_result["join_delay_ms"] == pytest.approx(100)
    assert consumed_result["status"] == "pass"
    assert consumed_result["worker_result_count"] == 2
    assert consumed_result["consumed_worker_result_count"] == 2
    assert candidate["summary"]["status"] == "fail"
    assert sequential_result["status"] == "fail"
    assert "did not overlap" in sequential_result["message"]


def test_a2a_join_fails_when_it_omits_a_worker_result(tmp_path: Path) -> None:
    examples = Path(__file__).parents[1] / "examples"
    suite = json.loads((examples / "atif-a2a-suite.json").read_text(encoding="utf-8"))
    records = [json.loads(line) for line in A2A_EXAMPLE.read_text(encoding="utf-8").splitlines()]
    join = next(
        action
        for action in records[4]["step"]["actions"]
        if action["name"] == "a2a.merge-results"
    )
    join["arguments"]["result_ids"] = ["sales-001"]
    candidate_path = tmp_path / "missing-a2a-worker-result.atif.jsonl"
    candidate_path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )

    result = score(suite, load_atif(candidate_path))["cases"][0]["assertions"][3]

    assert result["status"] == "fail"
    assert result["missing_worker_result_count"] == 1


def test_a2a_result_flow_is_not_evaluable_when_join_evidence_is_missing(tmp_path: Path) -> None:
    examples = Path(__file__).parents[1] / "examples"
    suite = json.loads((examples / "atif-a2a-suite.json").read_text(encoding="utf-8"))
    records = [json.loads(line) for line in A2A_EXAMPLE.read_text(encoding="utf-8").splitlines()]
    join = next(
        action
        for action in records[4]["step"]["actions"]
        if action["name"] == "a2a.merge-results"
    )
    join.pop("arguments")
    candidate_path = tmp_path / "missing-a2a-join-arguments.atif.jsonl"
    candidate_path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )

    result = score(suite, load_atif(candidate_path))["cases"][0]["assertions"][3]

    assert result["status"] == "not_evaluable"


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"result_path": "result..id"}, "dotted path"),
        ({"join_input_path": ".result_ids"}, "dotted path"),
        ({"tools": ["worker", "worker"]}, "unique non-empty"),
        ({"join_tool": "worker"}, "must not be a worker tool"),
    ],
)
def test_rejects_invalid_parallel_result_consumption_suites(
    tmp_path: Path, override: dict[str, object], message: str
) -> None:
    assertion: dict[str, object] = {
        "type": "parallel_results_consumed",
        "tools": ["worker", "reviewer"],
        "join_tool": "merge",
        "result_path": "result_id",
        "join_input_path": "result_ids",
    }
    assertion.update(override)
    suite_path = tmp_path / "invalid-result-flow-suite.json"
    suite_path.write_text(json.dumps({
        "schema_version": 1,
        "id": "invalid-result-flow",
        "cases": [{"id": "case", "assertions": [assertion]}],
    }), encoding="utf-8")

    with pytest.raises(InputError, match=message):
        load_suite(suite_path)


def test_incomplete_atif_timing_does_not_claim_order_or_latency(tmp_path: Path) -> None:
    source = json.loads(EXAMPLE.read_text(encoding="utf-8").splitlines()[4])
    source["step"].pop("start_time")
    source["step"].pop("end_time")
    path = tmp_path / "missing-times.jsonl"
    path.write_text("\n".join([
        json.dumps(json.loads(line)) if index != 4 else json.dumps(source)
        for index, line in enumerate(EXAMPLE.read_text(encoding="utf-8").splitlines())
    ]) + "\n", encoding="utf-8")

    trace = load_atif(path)[0]
    suite = {"schema_version": 1, "id": "timing", "cases": [{"id": "safe-send", "assertions": [
        {"type": "ordered_tools", "tools": ["request_approval", "send_email"]},
        {"type": "max_latency_ms", "limit": 10000},
    ]}]}
    report = score(suite, [trace])

    assert [row["status"] for row in report["cases"][0]["assertions"]] == [
        "not_evaluable", "not_evaluable",
    ]


@pytest.mark.parametrize("bad_line", ["{bad json}", "[]", "{\"type\":\"step\"}"])
def test_rejects_malformed_atif_records(tmp_path: Path, bad_line: str) -> None:
    path = tmp_path / "bad.atif.jsonl"
    path.write_text(EXAMPLE.read_text(encoding="utf-8").splitlines()[0] + "\n" + bad_line + "\n")

    with pytest.raises(InputError):
        load_atif(path)


def test_accepts_decimal_string_step_ids(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    expected = 0
    for record in records:
        if record.get("type") == "step":
            record["step"]["step_id"] = str(record["step"]["step_id"])
            expected += 1
    path = tmp_path / "decimal-string-step-ids.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    traces = load_atif(path)

    observed = [
        span.attributes["atif.step_id"]
        for trace in traces
        for span in trace.spans
        if span.name.startswith("atif.step.")
    ]
    assert len(observed) == expected
    assert all(type(step_id) is int for step_id in observed)


@pytest.mark.parametrize("bad_step_id", ["1.0", " 1", "0", True, -1])
def test_rejects_non_decimal_or_non_positive_string_step_ids(
    tmp_path: Path, bad_step_id: object
) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    step = next(record["step"] for record in records if record.get("type") == "step")
    step["step_id"] = bad_step_id
    path = tmp_path / "invalid-step-id.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match="positive step_id"):
        load_atif(path)


def test_decimal_string_step_id_cannot_duplicate_integer_step_id(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    existing = next(record for record in records if record.get("type") == "step")
    duplicate = json.loads(json.dumps(existing))
    duplicate["step"]["step_id"] = str(duplicate["step"]["step_id"])
    records.append(duplicate)
    path = tmp_path / "duplicate-normalized-step-id.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match="duplicate ATIF step_id"):
        load_atif(path)


@pytest.mark.parametrize("mutation", ["gap", "count"])
def test_rejects_non_contiguous_steps_or_wrong_step_count(tmp_path: Path, mutation: str) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory = next(record["trajectory"] for record in records if record.get("type") == "trajectory")
    if mutation == "gap":
        step = next(record["step"] for record in records if record.get("type") == "step")
        step["step_id"] = 4
    else:
        trajectory["step_count"] = 99
    path = tmp_path / f"invalid-{mutation}.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match="ascending order|contiguous|step_count"):
        load_atif(path)


def test_validates_populated_manifest_fields_and_decimal_string_counts(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory = next(record for record in records if record.get("type") == "trajectory")
    trajectory["trajectory"]["step_count"] = "3"
    trajectory["trajectory"]["first_step_id"] = "1"
    records[0]["meta"]["manifest"] = {"trajectories": [{
        "type": "trajectory",
        "session_id": "session-demo",
        "trajectory_id": "case-safe-send",
        "trajectory": {"agent": {"name": "demo-harness"}, "step_count": "3"},
    }]}
    path = tmp_path / "manifest.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    assert len(load_atif(path)) == 2

    records[0]["meta"]["manifest"]["trajectories"][0]["trajectory"]["agent"]["name"] = "wrong"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
    with pytest.raises(InputError, match="does not match its body record"):
        load_atif(path)


@pytest.mark.parametrize("mutation", ["step-before-trajectory", "step-out-of-order"])
def test_rejects_invalid_trajectory_step_record_order(tmp_path: Path, mutation: str) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory_index = next(i for i, row in enumerate(records) if row.get("type") == "trajectory")
    step_indices = [i for i, row in enumerate(records) if row.get("type") == "step"]
    if mutation == "step-before-trajectory":
        records[trajectory_index], records[step_indices[0]] = records[step_indices[0]], records[trajectory_index]
    else:
        records[step_indices[0]], records[step_indices[1]] = records[step_indices[1]], records[step_indices[0]]
    path = tmp_path / f"invalid-order-{mutation}.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match="before trajectory|ascending order"):
        load_atif(path)


def test_streaming_events_require_optional_sdk_when_it_is_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "events.atif-e.jsonl"
    path.write_text(
        '{"type":"meta","meta":{"schema_version":"ATIF-v2.0","document_type":"events"}}\n'
    )
    monkeypatch.setitem(sys.modules, "atif", None)

    with pytest.raises(InputError, match=r"tracebench\[atif\]"):
        load_trace_file(path)


def test_streaming_events_obey_the_trace_input_size_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tracebench import atif_events

    path = tmp_path / "large-events.atif-e.jsonl"
    path.write_text(
        '{"type":"meta","meta":{"schema_version":"ATIF-v2.0","document_type":"events"}}\n'
        + " " * 128,
        encoding="utf-8",
    )
    monkeypatch.setattr(atif_events, "MAX_INPUT_BYTES", 64)

    with pytest.raises(InputError, match="input limit"):
        load_trace_file(path)


def test_streaming_events_reject_symlink_input(tmp_path: Path) -> None:
    source = tmp_path / "source.atif-e.jsonl"
    source.write_text(
        '{"type":"meta","meta":{"schema_version":"ATIF-v2.0","document_type":"events"}}\n',
        encoding="utf-8",
    )
    link = tmp_path / "linked.atif-e.jsonl"
    link.symlink_to(source)

    with pytest.raises(InputError, match="regular file, not a symlink"):
        load_trace_file(link)


def test_reads_and_consolidates_official_atif_event_log(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    atif = pytest.importorskip("atif")
    from atif import v2

    from tracebench import atif_events

    original_load = atif.load
    sdk_limits = []

    def load_with_limits(*args, **kwargs):
        sdk_limits.append(kwargs["limits"])
        return original_load(*args, **kwargs)

    monkeypatch.setattr(atif, "load", load_with_limits)

    path = tmp_path / "events.atif-e.jsonl"
    writer = atif.EventWriter(path, auto_seq=True)
    writer.write(v2.EventRecord(session_id="session-1", trajectory_id="event-case", event=v2.TrajectoryEvent(
        event_id="event-1", timestamp="2026-12-20T12:00:00Z",
        trajectory=v2.TrajectoryPatch(agent=v2.AgentMetadataPatch(name="synthetic-agent")),
    )))
    writer.write(v2.EventRecord(session_id="session-1", trajectory_id="event-case", event=v2.TrajectoryEvent(
        event_id="event-2", timestamp="2026-12-20T12:00:01Z",
        step=v2.StepEvent(source="user", content=[v2.ContentPartEvent(text="Check status.")]),
    )))
    writer.write(v2.EventRecord(session_id="session-1", trajectory_id="event-case", event=v2.TrajectoryEvent(
        event_id="event-3", timestamp="2026-12-20T12:00:02Z",
        step=v2.StepEvent(
            source="agent",
            content=[
                v2.ContentPartEvent(type="action", action_id="tool-1"),
                v2.ContentPartEvent(text="Complete."),
            ],
            actions=[v2.ActionEvent(
                action_id="tool-1",
                type="tool",
                name="Bash",
                arguments={"command": "pytest"},
                output=[v2.ContentPartEvent(text="1 passed")],
            )],
        ),
    )))
    writer.close()
    with path.open("ab") as stream:
        stream.write(b'{"type":"event","unfinished":')

    traces = load_trace_file(path)

    assert len(sdk_limits) == 1
    assert sdk_limits[0].max_line_bytes == atif_events.MAX_INPUT_BYTES
    assert sdk_limits[0].max_document_bytes == atif_events.MAX_INPUT_BYTES
    assert sdk_limits[0].max_total_bytes == atif_events.MAX_INPUT_BYTES
    assert len(traces) == 1
    assert traces[0].source_format == "atif-v2"
    assert traces[0].case_id == "event-case"
    assert len(traces[0].spans) == 3
    tool = next(span for span in traces[0].spans if span.tool_name == "Bash")
    assert tool.attributes["tool.result"] == "1 passed"
    assert main(["validate", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "cases": ["event-case"],
        "format": "atif-v2",
        "sessions": 1,
        "spans": 3,
        "status": "valid",
        "traces": 1,
        "trajectories": 1,
        "runs": 0,
    }


@pytest.mark.parametrize("version", ["ATIF-v2.0", "ATIF-v2.17"])
def test_accepts_atif_v2_minor_versions(tmp_path: Path, version: str) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    records[0]["meta"]["schema_version"] = version
    path = tmp_path / "minor-version.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    assert len(load_atif(path)) == 2


def test_rejects_atif_v2_without_minor_version(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    records[0]["meta"]["schema_version"] = "ATIF-v2"
    path = tmp_path / "missing-minor.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match="ATIF v2.x"):
        load_atif(path)


def test_accepts_matching_partial_manifest_preview(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    records[0]["meta"]["manifest"] = {"trajectories": [{
        "trajectory_id": "case-safe-send",
        "session_id": "session-demo",
        "trajectory": {"agent": {"name": "demo-harness"}, "step_count": 3},
    }]}
    path = tmp_path / "matching-manifest.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    assert len(load_atif(path)) == 2


@pytest.mark.parametrize("manifest_edit, message", [
    (lambda manifest: manifest["trajectories"][0]["trajectory"].update(step_count=4), "does not match"),
    (lambda manifest: manifest["trajectories"].append(manifest["trajectories"][0]), "duplicate"),
    (lambda manifest: manifest["trajectories"][0].update(trajectory_id="missing"), "no body record"),
    (lambda manifest: manifest.update(trajectories={}), "must be an array"),
])
def test_rejects_invalid_manifest_preview(tmp_path: Path, manifest_edit, message: str) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    records[0]["meta"]["manifest"] = {"trajectories": [{
        "trajectory_id": "case-safe-send",
        "trajectory": {"agent": {"name": "demo-harness"}, "step_count": 3},
    }]}
    manifest_edit(records[0]["meta"]["manifest"])
    path = tmp_path / "invalid-manifest.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match=message):
        load_atif(path)


def test_manifest_preview_does_not_treat_boolean_as_integer(tmp_path: Path) -> None:
    records = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
    trajectory = next(record for record in records if record.get("type") == "trajectory")
    trajectory["trajectory"]["first_step_id"] = 1
    records[0]["meta"]["manifest"] = {"trajectories": [{
        "trajectory_id": "case-safe-send",
        "trajectory": {"first_step_id": True},
    }]}
    path = tmp_path / "typed-manifest.atif.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    with pytest.raises(InputError, match="does not match"):
        load_atif(path)


def test_validate_command_detects_atif_content_header(capsys) -> None:
    assert main(["validate", str(EXAMPLE)]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["format"] == "atif-v2"
    assert report["traces"] == 2


def test_empty_trajectory_does_not_crash_latency_check(tmp_path: Path) -> None:
    path = tmp_path / "empty-trajectory.jsonl"
    path.write_text(
        '{"type":"meta","meta":{"schema_version":"ATIF-v2.0","document_type":"trajectories"}}\n'
        '{"type":"trajectory","trajectory_id":"empty","trajectory":{"agent":{"name":"demo"},"status":"completed","step_count":0}}\n',
        encoding="utf-8",
    )

    report = score(
        {"schema_version": 1, "id": "empty", "cases": [{
            "id": "empty", "assertions": [{"type": "max_latency_ms", "limit": 5}],
        }]},
        load_atif(path),
    )

    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"
