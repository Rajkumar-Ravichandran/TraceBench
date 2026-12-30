"""OpenJarvis evaluation imports use synthetic, local-only rows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.evaluate import load_suite, score
from tracebench.otel import MAX_INPUT_BYTES, load_trace_file

EXAMPLE = Path(__file__).parents[1] / "examples" / "openjarvis-eval-demo.jsonl"
SUITE = Path(__file__).parents[1] / "examples" / "openjarvis-eval-suite.json"


def _row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "record_id": "local-qa-001",
        "benchmark": "local-assistant",
        "model": "qwen3.5:4b",
        "backend": "jarvis-direct",
        "model_answer": "private synthetic answer must not enter the trace",
        "is_correct": True,
        "score": 1.0,
        "latency_seconds": 0.84,
        "prompt_tokens": 237,
        "completion_tokens": 42,
        "cost_usd": 0.0,
        "energy_joules": 17.4,
        "cpu_energy_joules": 1.1,
        "gpu_energy_joules": 4.2,
        "dram_energy_joules": 2.3,
        "ane_energy_joules": 7.5,
        "soc_energy_joules": 17.4,
        "energy_basis": "soc",
        "energy_method": "hardware",
        "error": None,
    }
    row.update(changes)
    return row


def _write_rows(tmp_path: Path, rows: list[dict[str, object]]) -> Path:
    path = tmp_path / "openjarvis.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    return path


def _energy_suite(*, basis: str = "soc", method: str = "hardware") -> dict[str, object]:
    return {
        "schema_version": 1,
        "id": "energy-check",
        "cases": [{
            "id": "local-qa-001",
            "assertions": [{
                "type": "max_energy_joules",
                "limit": 20,
                "basis": basis,
                "method": method,
            }],
        }],
    }


def test_openjarvis_result_jsonl_loads_and_omits_raw_answers() -> None:
    trace = load_trace_file(EXAMPLE)[0]
    attributes = trace.spans[0].attributes

    assert trace.source_format == "openjarvis-eval-jsonl"
    assert trace.case_id == "local-qa-001"
    assert trace.timing_complete is True
    assert trace.spans[0].end_ns == 840_000_000
    assert attributes["gen_ai.usage.input_tokens"] == 237
    assert attributes["gen_ai.usage.output_tokens"] == 42
    assert attributes["agentbus.cost.usd"] == 0.0
    assert attributes["openjarvis.energy_joules"] == 17.4
    assert attributes["openjarvis.ane_energy_joules"] == 7.5
    assert attributes["openjarvis.energy_basis"] == "soc"
    assert attributes["openjarvis.energy_method"] == "hardware"
    assert "model_answer" not in attributes
    assert "private synthetic answer" not in json.dumps(trace.spans[0].evidence())


def test_openjarvis_legacy_energy_defaults_to_documented_gpu_basis(tmp_path: Path) -> None:
    row = _row()
    row.pop("energy_basis")
    row.pop("energy_method")
    for rail in ("cpu", "gpu", "dram", "ane", "soc"):
        row.pop(f"{rail}_energy_joules")
    trace = load_trace_file(_write_rows(tmp_path, [row]))[0]

    assert trace.spans[0].attributes["openjarvis.energy_basis"] == "gpu"
    assert trace.spans[0].attributes["openjarvis.energy_basis_inferred"] is True


def test_openjarvis_rows_score_quality_and_efficiency_together() -> None:
    report = score(load_suite(SUITE), load_trace_file(EXAMPLE))

    assert report["summary"]["status"] == "pass"
    assert [item["status"] for item in report["cases"][0]["assertions"]] == [
        "pass", "pass", "pass", "pass", "pass", "pass"
    ]
    energy = report["cases"][0]["assertions"][-1]
    assert energy["actual_joules"] == 7.5
    assert energy["basis"] == "soc"
    assert energy["method"] == "hardware"
    assert energy["basis_inferred"] is False
    assert energy["rail"] == "ane"


def test_energy_gate_fails_when_sample_exceeds_limit(tmp_path: Path) -> None:
    report = score(_energy_suite(), load_trace_file(_write_rows(tmp_path, [_row(energy_joules=25)])))

    result = report["cases"][0]["assertions"][0]
    assert result["status"] == "fail"
    assert result["actual_joules"] == 25


def test_energy_gate_can_check_a_specific_rail(tmp_path: Path) -> None:
    suite = _energy_suite()
    assertion = suite["cases"][0]["assertions"][0]
    assertion.update({"limit": 8, "rail": "ane"})
    report = score(suite, load_trace_file(_write_rows(tmp_path, [_row()])))

    result = report["cases"][0]["assertions"][0]
    assert result["status"] == "pass"
    assert result["actual_joules"] == 7.5
    assert result["rail"] == "ane"
    assert "ane rail soc energy" in result["message"]


def test_zero_rail_energy_is_not_evaluable(tmp_path: Path) -> None:
    suite = _energy_suite()
    suite["cases"][0]["assertions"][0]["rail"] = "ane"
    report = score(suite, load_trace_file(_write_rows(tmp_path, [_row(ane_energy_joules=0.0)])))

    result = report["cases"][0]["assertions"][0]
    assert result["status"] == "not_evaluable"
    assert "default for unavailable" in result["message"]


def test_new_format_does_not_infer_gpu_from_blank_basis(tmp_path: Path) -> None:
    trace = load_trace_file(_write_rows(tmp_path, [_row(energy_basis="", energy_method="")]))[0]

    assert "openjarvis.energy_basis" not in trace.spans[0].attributes
    assert "openjarvis.energy_basis_inferred" not in trace.spans[0].attributes
    report = score(_energy_suite(), [trace])
    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"


@pytest.mark.parametrize(
    ("changes", "basis", "method"),
    [
        ({"energy_joules": None}, "soc", "hardware"),
        ({"energy_basis": "gpu"}, "soc", "hardware"),
        ({"energy_method": "modelled"}, "soc", "hardware"),
    ],
)
def test_energy_gate_fails_closed_for_missing_or_incomparable_measurements(
    tmp_path: Path,
    changes: dict[str, object],
    basis: str,
    method: str,
) -> None:
    report = score(
        _energy_suite(basis=basis, method=method),
        load_trace_file(_write_rows(tmp_path, [_row(**changes)])),
    )

    result = report["cases"][0]["assertions"][0]
    assert result["status"] == "not_evaluable"


@pytest.mark.parametrize(
    "redact_key",
    [
        "openjarvis.ane_energy_joules",
        "openjarvis.energy_basis",
        "openjarvis.energy_method",
    ],
)
def test_energy_gate_is_not_evaluable_after_metric_redaction(redact_key: str) -> None:
    suite = _energy_suite()
    suite["cases"][0]["assertions"][0]["rail"] = "ane"
    report = score(
        suite,
        load_trace_file(EXAMPLE),
        redact_keys=(redact_key,),
    )

    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"energy_joules": True}, "energy_joules"),
        ({"energy_joules": -1.0}, "energy_joules"),
        ({"latency_seconds": True}, "latency_seconds"),
        ({"prompt_tokens": 1.5}, "prompt_tokens"),
        ({"is_correct": 1}, "is_correct"),
    ],
)
def test_rejects_invalid_metrics(tmp_path: Path, changes: dict[str, object], field: str) -> None:
    with pytest.raises(InputError, match=field):
        load_trace_file(_write_rows(tmp_path, [_row(**changes)]))


def test_missing_latency_does_not_create_timing_evidence(tmp_path: Path) -> None:
    row = _row()
    row.pop("latency_seconds")
    trace = load_trace_file(_write_rows(tmp_path, [row]))[0]

    assert trace.timing_complete is False
    report = score(
        {
            "schema_version": 1,
            "id": "latency-check",
            "cases": [{"id": "local-qa-001", "assertions": [{"type": "max_latency_ms", "limit": 1000}]}],
        },
        [trace],
    )
    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"


@pytest.mark.parametrize(
    "content",
    [
        '{"record_id":"x","record_id":"y","benchmark":"b","model":"m","backend":"jarvis-direct","score":1}\n',
        '{"record_id":"x","benchmark":"b","model":"m","backend":"jarvis-direct","score":NaN}\n',
        '{"record_id":"x","benchmark":"b","model":"m","backend":"jarvis-direct"}\n',
        "[]\n",
    ],
)
def test_rejects_malformed_or_unrecognized_rows(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(InputError):
        load_trace_file(path)


def test_rejects_duplicate_record_ids(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="duplicate record_id"):
        load_trace_file(_write_rows(tmp_path, [_row(), _row()]))


def test_rejects_overflowing_json_measurement(tmp_path: Path) -> None:
    path = tmp_path / "overflow.jsonl"
    path.write_text(
        json.dumps(_row()).replace('"energy_joules": 17.4', '"energy_joules": 1e999'),
        encoding="utf-8",
    )

    with pytest.raises(InputError, match="energy_joules"):
        load_trace_file(path)


def test_rejects_oversized_input(tmp_path: Path) -> None:
    path = tmp_path / "too-large.jsonl"
    path.write_bytes(b" " * (MAX_INPUT_BYTES + 1))

    with pytest.raises(InputError, match="input limit"):
        load_trace_file(path)


def test_energy_assertion_requires_a_basis(tmp_path: Path) -> None:
    suite = _energy_suite()
    suite["cases"][0]["assertions"][0].pop("basis")
    path = tmp_path / "suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")

    with pytest.raises(InputError, match="requires a non-empty basis"):
        load_suite(path)


def test_energy_assertion_rejects_unknown_rail(tmp_path: Path) -> None:
    suite = _energy_suite()
    suite["cases"][0]["assertions"][0]["rail"] = "npu"
    path = tmp_path / "suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")

    with pytest.raises(InputError, match="rail must be cpu, gpu, dram, ane, or soc"):
        load_suite(path)
