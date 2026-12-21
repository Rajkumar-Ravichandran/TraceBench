from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.hindsight_benchmark_report import (
    evaluate_hindsight_benchmark,
    render_hindsight_benchmark_html,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "hindsight-benchmark-results.json"


def _data() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, value: object, name: str = "results.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_report_keeps_operation_results_and_denominators_separate() -> None:
    report = evaluate_hindsight_benchmark(EXAMPLE)

    assert report["models"] == 2
    assert report["operation_names"] == ["consolidation", "reflect", "retain"]
    general, local = report["rows"]
    assert general["operations"]["retain"]["passed"] == 4
    assert general["operations"]["retain"]["total"] == 5
    assert general["operations"]["retain"]["pass_rate"] == pytest.approx(0.8)
    assert "reflect" not in general["operations"]
    assert local["decision_model"] == "demo-decision-model"
    assert local["operations"]["retain"]["cost_usd"] is None
    assert "overall_score" not in report


def test_report_keeps_category_counts_but_omits_failed_case_names() -> None:
    report = evaluate_hindsight_benchmark(EXAMPLE)
    category = report["rows"][0]["operations"]["retain"]["categories"]["temporal"]

    assert category == {
        "passed": 1,
        "total": 2,
        "pass_rate": 0.5,
        "failed_count": 1,
    }
    assert "private-case-reference" not in json.dumps(report)


def test_html_escapes_source_labels_and_states_limits(tmp_path: Path) -> None:
    data = _data()
    data["rows"][0]["model"] = "<script>alert('x')</script>"
    report = evaluate_hindsight_benchmark(_write(tmp_path, data))

    page = render_hindsight_benchmark_html(report)

    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in page
    assert "private-case-reference" not in page
    assert "does not combine them into one score" in page


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("passed", True),
        ("passed", -1),
        ("passed", 6),
        ("total", 0),
        ("cost_usd", float("inf")),
        ("calls", 1.5),
    ],
)
def test_report_rejects_invalid_operation_metrics(tmp_path: Path, field: str, value: object) -> None:
    data = _data()
    data["rows"][0]["operations"]["retain"][field] = value

    with pytest.raises(InputError):
        evaluate_hindsight_benchmark(_write(tmp_path, data))


def test_report_keeps_duplicate_model_variants_as_separate_snapshot_rows(tmp_path: Path) -> None:
    data = _data()
    data["rows"].append(copy.deepcopy(data["rows"][0]))

    report = evaluate_hindsight_benchmark(_write(tmp_path, data))

    assert report["models"] == 3
    assert [row["snapshot_row"] for row in report["rows"]] == [1, 2, 3]


def test_report_rejects_malformed_decision_metadata(tmp_path: Path) -> None:
    data = _data()
    data["rows"][1]["decision"]["model"] = " "

    with pytest.raises(InputError, match="decision.model"):
        evaluate_hindsight_benchmark(_write(tmp_path, data))


def test_report_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    source = tmp_path / "duplicate.json"
    source.write_text('{"rows": [], "rows": []}', encoding="utf-8")

    with pytest.raises(InputError, match="duplicate JSON key"):
        evaluate_hindsight_benchmark(source)


def test_cli_writes_json_and_html_reports(tmp_path: Path) -> None:
    json_out = tmp_path / "report.json"
    html_out = tmp_path / "report.html"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "hindsight-benchmark-report",
            str(EXAMPLE),
            "--json-out",
            str(json_out),
            "--html-out",
            str(html_out),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(json_out.read_text(encoding="utf-8"))["models"] == 2
    assert "Hindsight benchmark report" in html_out.read_text(encoding="utf-8")


def test_cli_refuses_to_overwrite_input() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "hindsight-benchmark-report",
            str(EXAMPLE),
            "--json-out",
            str(EXAMPLE),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "would overwrite input" in result.stderr
