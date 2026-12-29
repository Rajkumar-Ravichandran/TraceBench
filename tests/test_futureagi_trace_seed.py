from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.futureagi_trace_seed import futureagi_traces_to_seed


def _row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "trace_id": "trace-1",
        "trace_name": "support-agent",
        "span_name": "root",
        "input": {"question": "private question"},
        "output": "candidate answer",
        "status": "OK",
        "latency_ms": 12.5,
        "model": "example-model",
    }
    row.update(overrides)
    return row


def _write(path: Path, rows: object) -> Path:
    path.write_text(json.dumps(rows), encoding="utf-8")
    return path


def test_seed_omits_content_and_marks_output_unapproved(tmp_path: Path) -> None:
    seed = futureagi_traces_to_seed(_write(tmp_path / "traces.jsonl", [_row()]))

    assert seed["trace_count"] == 1
    assert seed["source_content_included"] is False
    case = seed["cases"][0]
    assert case["review_status"] == "needs_human_review"
    assert case["oracle_status"] == "not_approved"
    assert case["source"]["latency_ms"] == 12.5
    assert len(case["source"]["input_sha256"]) == 64
    assert "private question" not in json.dumps(seed)
    assert "candidate answer" not in json.dumps(seed)


def test_content_requires_explicit_opt_in(tmp_path: Path) -> None:
    seed = futureagi_traces_to_seed(
        _write(tmp_path / "traces.json", _row()), include_content=True
    )

    assert seed["source_content_included"] is True
    assert seed["cases"][0]["input"] == {"question": "private question"}
    assert seed["cases"][0]["candidate_expected_output"] == "candidate answer"
    assert seed["cases"][0]["oracle_status"] == "not_approved"


def test_jsonl_rows_are_accepted(tmp_path: Path) -> None:
    path = tmp_path / "traces.jsonl"
    path.write_text(
        json.dumps(_row()) + "\n" + json.dumps(_row(trace_id="trace-2")) + "\n",
        encoding="utf-8",
    )

    seed = futureagi_traces_to_seed(path)

    assert seed["trace_count"] == 2
    assert seed["cases"][0]["case_id"] != seed["cases"][1]["case_id"]


@pytest.mark.parametrize(
    "bad_row",
    [
        _row(trace_id=""),
        _row(status=3),
        _row(latency_ms=-1),
        _row(latency_ms=True),
        {"trace_id": "trace-1"},
    ],
)
def test_invalid_documented_fields_fail_closed(tmp_path: Path, bad_row: object) -> None:
    with pytest.raises(InputError):
        futureagi_traces_to_seed(_write(tmp_path / "bad.json", bad_row))


def test_duplicate_json_keys_and_non_finite_content_are_rejected(
    tmp_path: Path,
) -> None:
    duplicate = tmp_path / "duplicate.jsonl"
    duplicate.write_text('{"trace_id":"one","trace_id":"two"}', encoding="utf-8")
    with pytest.raises(InputError, match="invalid Future AGI JSONL"):
        futureagi_traces_to_seed(duplicate)

    bad_value = tmp_path / "non-finite.json"
    bad_value.write_text('{"input":NaN}', encoding="utf-8")
    with pytest.raises(InputError):
        futureagi_traces_to_seed(bad_value)


def test_cli_writes_seed_and_blocks_overwriting_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _write(tmp_path / "traces.json", _row())
    output = tmp_path / "seed.json"

    assert main(["futureagi-trace-seed", str(source), "--json-out", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["trace_count"] == 1
    assert '"source_content_included": false' in capsys.readouterr().out
    assert main(["futureagi-trace-seed", str(source), "--json-out", str(source)]) == 2
    assert "would overwrite input" in capsys.readouterr().err
