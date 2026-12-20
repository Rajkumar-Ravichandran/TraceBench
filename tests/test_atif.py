"""ATIF v2 adapter tests. Inputs stay local and contain synthetic data only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.atif import load_atif
from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.evaluate import score
from tracebench.otel import load_trace_file

EXAMPLE = Path(__file__).parents[1] / "examples" / "atif-v2-demo.jsonl"
A2A_EXAMPLE = Path(__file__).parents[1] / "examples" / "atif-a2a-demo.jsonl"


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
    assert {span.tool_name for span in root.spans} >= {"request_approval", "send_email"}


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
    sequential_result = candidate["cases"][0]["assertions"][2]
    assert baseline["summary"]["status"] == "pass"
    assert parallel_result["overlap_ms"] == pytest.approx(1600)
    assert parallel_result["join_delay_ms"] == pytest.approx(100)
    assert candidate["summary"]["status"] == "fail"
    assert sequential_result["status"] == "fail"
    assert "did not overlap" in sequential_result["message"]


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

    with pytest.raises(InputError, match="contiguous|step_count"):
        load_atif(path)


def test_rejects_streaming_events_with_consolidation_guidance(tmp_path: Path) -> None:
    path = tmp_path / "events.atif-e.jsonl"
    path.write_text(
        '{"type":"meta","meta":{"schema_version":"ATIF-v2.0","document_type":"events"}}\n'
    )

    with pytest.raises(InputError, match="consolidate .atif-e.jsonl"):
        load_trace_file(path)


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


def test_validate_command_detects_atif_content_header(capsys) -> None:
    assert main(["validate", str(EXAMPLE)]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["format"] == "atif-v2"
    assert report["traces"] == 2


def test_empty_trajectory_does_not_crash_latency_check(tmp_path: Path) -> None:
    path = tmp_path / "empty-trajectory.jsonl"
    path.write_text("\n".join([
        '{"type":"meta","meta":{"schema_version":"ATIF-v2.0","document_type":"trajectories"}}',
        '{"type":"trajectory","trajectory_id":"empty","trajectory":{"agent":{"name":"demo"},"status":"completed","step_count":0}}',
    ]) + "\n", encoding="utf-8")

    report = score(
        {"schema_version": 1, "id": "empty", "cases": [{
            "id": "empty", "assertions": [{"type": "max_latency_ms", "limit": 5}],
        }]},
        load_atif(path),
    )

    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"
