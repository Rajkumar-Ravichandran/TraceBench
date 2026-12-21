from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.evaluate import load_suite, score
from tracebench.otel import Span, Trace
from tracebench.report import write_html


def _trace(case_id: str, status: str) -> Trace:
    trace_id = ("a" if case_id == "local" else "b") * 32
    return Trace(
        trace_id,
        (Span(trace_id, "1" * 16, None, "tool", 1, 2, status, {"tool.name": "lookup"}),),
        case_id,
    )


def test_dimension_summary_reports_pass_rate_and_unlabelled_cases():
    suite = {
        "schema_version": 1,
        "id": "dimension-summary",
        "cases": [
            {"id": "local", "dimensions": {"runtime": "local"}, "assertions": [{"type": "no_tool_errors"}]},
            {"id": "hosted", "dimensions": {"runtime": "hosted"}, "assertions": [{"type": "no_tool_errors"}]},
            {"id": "unknown", "assertions": [{"type": "no_tool_errors"}]},
        ],
    }

    report = score(suite, [_trace("local", "UNSET"), _trace("hosted", "ERROR")])

    runtime = report["summary"]["dimensions"]["runtime"]
    assert runtime["unlabelled_cases"] == 1
    assert runtime["groups"]["local"] == {
        "cases": 1, "assertions": 1, "passed": 1, "failed": 0,
        "not_evaluable": 0, "pass_rate": 1.0,
    }
    assert runtime["groups"]["hosted"]["pass_rate"] == 0.0
    assert report["cases"][0]["dimensions"] == {"runtime": "local"}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.html"
        write_html(report, path)
        rendered = path.read_text(encoding="utf-8")
    assert "Results by runtime" in rendered
    assert "Unlabelled cases: 1" in rendered
    assert "Not evaluable" in rendered


@pytest.mark.parametrize("dimensions", [None, [], {"": "local"}, {"runtime": " "}])
def test_suite_rejects_invalid_case_dimensions(dimensions):
    suite = {
        "schema_version": 1,
        "id": "invalid-dimensions",
        "cases": [{"id": "case", "dimensions": dimensions, "assertions": [{"type": "no_tool_errors"}]}],
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "suite.json"
        path.write_text(json.dumps(suite), encoding="utf-8")
        with pytest.raises(InputError, match="dimensions"):
            load_suite(path)
