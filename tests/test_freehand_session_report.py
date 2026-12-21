from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.freehand_session_report import (
    evaluate_freehand_session,
    render_freehand_session_html,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "freehand-session-demo"


def _copy_session(tmp_path: Path) -> Path:
    target = tmp_path / "session"
    shutil.copytree(EXAMPLE, target)
    return target


def _meta(session: Path) -> Path:
    return session / ".state" / "meta.json"


def _journal(session: Path) -> Path:
    return session / "log" / "journal.jsonl"


def test_report_summarizes_metrics_and_journal_counts_without_session_content() -> None:
    report = evaluate_freehand_session(EXAMPLE)

    assert report["status"] == "done"
    assert report["metrics"]["tokens"]["input_tokens"] == 900
    assert report["metrics"]["cost_usd"] == 0.004
    assert report["journal_events"]["tool_call"] == 1
    assert report["gate_status"] == "not_requested"
    assert "Never-export-phrase" not in json.dumps(report)
    assert "/Users/example/private.txt" not in json.dumps(report)


def test_budget_limits_pass_and_fail_from_reported_values() -> None:
    passed = evaluate_freehand_session(
        EXAMPLE,
        max_input_tokens=900,
        max_output_tokens=120,
        max_cost_usd=0.01,
        max_elapsed_seconds=20,
        max_tool_calls=1,
    )
    failed = evaluate_freehand_session(EXAMPLE, max_input_tokens=899)

    assert passed["gate_status"] == "pass"
    assert {check["status"] for check in passed["budget_checks"]} == {"pass"}
    assert failed["gate_status"] == "fail"
    assert failed["budget_checks"][0]["status"] == "fail"


def test_unknown_cost_is_not_zero_and_cannot_pass_a_cost_limit(tmp_path: Path) -> None:
    session = _copy_session(tmp_path)
    data = json.loads(_meta(session).read_text(encoding="utf-8"))
    data["cost_usd"] = 0
    data["cost_known"] = False
    _meta(session).write_text(json.dumps(data), encoding="utf-8")

    report = evaluate_freehand_session(session, max_cost_usd=0.01)

    assert report["metrics"]["cost_usd"] is None
    assert report["budget_checks"][0]["status"] == "not_evaluable"
    assert report["gate_status"] == "fail"


def test_html_escapes_metadata_and_omits_journal_content(tmp_path: Path) -> None:
    session = _copy_session(tmp_path)
    data = json.loads(_meta(session).read_text(encoding="utf-8"))
    data["version"] = "<script>alert('x')</script>"
    _meta(session).write_text(json.dumps(data), encoding="utf-8")

    page = render_freehand_session_html(evaluate_freehand_session(session))

    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in page
    assert "Never-export-phrase" not in page
    assert "/Users/example/private.txt" not in page


@pytest.mark.parametrize(
    ("field", "value"),
    [("tool_calls", True), ("input_tokens", -1), ("elapsed_s", float("inf"))],
)
def test_report_rejects_invalid_metadata(
    tmp_path: Path, field: str, value: object
) -> None:
    session = _copy_session(tmp_path)
    data = json.loads(_meta(session).read_text(encoding="utf-8"))
    data[field] = value
    _meta(session).write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(InputError):
        evaluate_freehand_session(session)


@pytest.mark.parametrize("limit", [-1, float("inf"), float("nan")])
def test_report_rejects_invalid_budget_limits(limit: float) -> None:
    with pytest.raises(InputError, match="max_cost_usd"):
        evaluate_freehand_session(EXAMPLE, max_cost_usd=limit)


def test_report_warns_on_metadata_journal_count_mismatch(tmp_path: Path) -> None:
    session = _copy_session(tmp_path)
    data = json.loads(_meta(session).read_text(encoding="utf-8"))
    data["tool_calls"] = 2
    _meta(session).write_text(json.dumps(data), encoding="utf-8")

    report = evaluate_freehand_session(session)

    assert any("tool_calls is 2" in warning for warning in report["warnings"])


def test_incomplete_final_journal_record_is_not_counted(tmp_path: Path) -> None:
    session = _copy_session(tmp_path)
    with _journal(session).open("a", encoding="utf-8") as stream:
        stream.write('{"kind":"tool_call"')

    report = evaluate_freehand_session(session)

    assert report["journal_events"]["tool_call"] == 1
    assert any(
        "final journal line is incomplete" in warning for warning in report["warnings"]
    )


def test_report_rejects_symlinked_session_subdirectory(tmp_path: Path) -> None:
    session = tmp_path / "session"
    session.mkdir()
    (session / "log").symlink_to(EXAMPLE / "log", target_is_directory=True)
    (session / ".state").symlink_to(EXAMPLE / ".state", target_is_directory=True)

    with pytest.raises(InputError, match="real directory"):
        evaluate_freehand_session(session)


def test_cli_writes_json_and_html_reports(tmp_path: Path) -> None:
    session = _copy_session(tmp_path)
    json_out = tmp_path / "report.json"
    html_out = tmp_path / "report.html"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "freehand-session-report",
            str(session),
            "--max-cost-usd",
            "0.01",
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
    assert json.loads(json_out.read_text(encoding="utf-8"))["gate_status"] == "pass"
    assert "FreeHand session budget report" in html_out.read_text(encoding="utf-8")


def test_cli_returns_one_when_a_budget_is_exceeded() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "freehand-session-report",
            str(EXAMPLE),
            "--max-input-tokens",
            "899",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert '"gate_status": "fail"' in result.stdout


def test_cli_refuses_to_overwrite_session_metadata() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "freehand-session-report",
            str(EXAMPLE),
            "--json-out",
            str(_meta(EXAMPLE)),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "would overwrite input" in result.stderr
