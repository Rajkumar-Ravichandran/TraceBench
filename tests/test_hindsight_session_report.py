from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.hindsight_session_report import (
    evaluate_hindsight_sessions,
    render_hindsight_html,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "hindsight-session-demo.json"


def _session() -> dict:
    return {
        "session_id": "private-session-marker",
        "document_id": "private-document-marker",
        "thought_count": 4,
        "checked_count": 6,
        "outcomes": {
            "thought": 3,
            "silent": 1,
            "skipped: private skip reason": 1,
            "not checked: private pending reason": 1,
        },
        "thoughts": [
            {
                "seq": 1,
                "number": 1,
                "text": "private thought marker",
                "trigger": "request",
                "memory_ids": ["m1", "m2"],
                "feedback": {"verdict": "used", "reason": "private feedback reason"},
                "trace": {
                    "question": "private question marker",
                    "context": "private context marker",
                    "answer": "private answer marker",
                    "reflect_ms": 840,
                    "memories": [
                        {"id": "private-memory-id-1", "text": "private memory text marker"},
                        {"id": "private-memory-id-2", "text": "private memory text marker"},
                    ],
                    "steps": [
                        {"kind": "search", "ms": 80, "input_tokens": 400, "output_tokens": 0},
                        {"kind": "final", "ms": 760, "input_tokens": 200, "output_tokens": 107},
                    ],
                },
            },
            {
                "seq": 2,
                "number": 2,
                "text": "ignored",
                "trigger": "work",
                "feedback": {"verdict": "known"},
                "trace": {
                    "reflect_ms": 400,
                    "memories": [{"id": "m3", "text": "ignored"}],
                    "steps": [{"kind": "final", "ms": 400, "input_tokens": 100, "output_tokens": 30}],
                },
            },
            {
                "seq": 3,
                "number": 3,
                "text": "ignored",
                "trigger": "request",
                "feedback": {"verdict": "outdated"},
                "trace": {
                    "reflect_ms": 1_000,
                    "memories": [{"id": "m4", "text": "ignored"} for _ in range(5)],
                    "steps": [{"kind": "final", "ms": 1_000, "input_tokens": None, "output_tokens": 40}],
                },
            },
            {
                "seq": 4,
                "number": 4,
                "text": "ignored",
                "trigger": "request",
                "feedback": None,
                "trace": None,
            },
        ],
    }


def test_session_report_uses_feedback_and_keeps_denominators_explicit(tmp_path: Path) -> None:
    source = tmp_path / "session.json"
    source.write_text(json.dumps(_session()), encoding="utf-8")

    report = evaluate_hindsight_sessions([source])

    summary = report["summary"]
    assert report["sessions"] == 1
    assert summary["thought_records"] == 4
    assert summary["feedback_records"] == 3
    assert summary["feedback_coverage"] == 0.75
    assert summary["verdict_counts"] == {
        "used": 1,
        "known": 1,
        "all_clear": 0,
        "outdated": 1,
    }
    assert summary["used_share_of_recognized_feedback"] == pytest.approx(1 / 3, abs=0.0001)
    assert summary["outdated_share_of_recognized_feedback"] == pytest.approx(1 / 3, abs=0.0001)
    assert report["outcome_counts"] == {
        "thought": 3,
        "silent": 1,
        "repeat": 0,
        "error": 0,
        "skipped": 1,
        "not_checked": 1,
        "other": 0,
    }


def test_report_groups_feedback_by_trigger_and_observed_memory_count(tmp_path: Path) -> None:
    source = tmp_path / "session.json"
    source.write_text(json.dumps(_session()), encoding="utf-8")

    summary = evaluate_hindsight_sessions([source])["summary"]

    assert summary["trigger_groups"]["request"]["thought_records"] == 3
    assert summary["trigger_groups"]["request"]["used_share"] == 0.5
    assert summary["trigger_groups"]["work"]["used_share"] == 0.0
    assert summary["memory_count_groups"]["2-4"]["used_count"] == 1
    assert summary["memory_count_groups"]["5+"]["outdated_count"] == 1
    assert summary["memory_count_groups"]["unknown"]["feedback_records"] == 0
    assert summary["memory_evidence"]["thoughts_with_memory_list"] == 3
    assert summary["memory_evidence"]["thoughts_without_memory_list"] == 1
    assert summary["memory_evidence"]["records_in_reported_memory_lists"] == 8


def test_trigger_labels_are_normalized_to_fixed_report_categories(tmp_path: Path) -> None:
    data = _session()
    data["thoughts"][0]["trigger"] = "REQUEST"
    source = tmp_path / "session.json"
    source.write_text(json.dumps(data), encoding="utf-8")

    summary = evaluate_hindsight_sessions([source])["summary"]

    assert summary["trigger_groups"]["request"]["thought_records"] == 3
    assert summary["trigger_groups"]["other"]["thought_records"] == 0


def test_missing_token_measurements_are_not_estimated(tmp_path: Path) -> None:
    source = tmp_path / "session.json"
    source.write_text(json.dumps(_session()), encoding="utf-8")

    tokens = evaluate_hindsight_sessions([source])["summary"]["reported_tokens"]

    assert tokens["input_tokens"]["reported_total"] == 700
    assert tokens["input_tokens"]["steps_with_measurements"] == 3
    assert tokens["input_tokens"]["steps_without_measurements"] == 1
    assert not tokens["input_tokens"]["complete_for_all_steps"]
    assert tokens["output_tokens"]["reported_total"] == 177


def test_report_omits_all_session_content_and_identifiers(tmp_path: Path) -> None:
    source = tmp_path / "session.json"
    source.write_text(json.dumps(_session()), encoding="utf-8")
    report = evaluate_hindsight_sessions([source])
    serialized = json.dumps(report) + render_hindsight_html(report)

    for private_value in (
        "private-session-marker",
        "private-document-marker",
        "private thought marker",
        "private feedback reason",
        "private question marker",
        "private context marker",
        "private answer marker",
        "private-memory-id-1",
        "private memory text marker",
    ):
        assert private_value not in serialized


def test_multiple_exports_aggregate_without_revealing_session_ids(tmp_path: Path) -> None:
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    first.write_text(json.dumps(_session()), encoding="utf-8")
    second_session = _session()
    second_session["session_id"] = "second-private-session"
    second.write_text(json.dumps(second_session), encoding="utf-8")

    report = evaluate_hindsight_sessions([first, second])

    assert report["sessions"] == 2
    assert len(report["session_summary"]) == 2
    assert report["summary"]["thought_records"] == 8
    assert "second-private-session" not in json.dumps(report)


def test_duplicate_session_exports_are_rejected_without_echoing_id(tmp_path: Path) -> None:
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    first.write_text(json.dumps(_session()), encoding="utf-8")
    second.write_text(json.dumps(_session()), encoding="utf-8")

    with pytest.raises(InputError, match="duplicate Hindsight session_id"):
        evaluate_hindsight_sessions([first, second])


def test_duplicate_json_keys_and_oversized_exports_are_rejected(tmp_path: Path) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"session_id":"a","session_id":"b","thoughts":[]}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate JSON key"):
        evaluate_hindsight_sessions([duplicate])

    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b" " * (25 * 1024 * 1024 + 1))
    with pytest.raises(InputError, match="exceeds 26214400 bytes"):
        evaluate_hindsight_sessions([oversized])


def test_report_flags_mismatch_between_reported_and_exported_thought_counts(tmp_path: Path) -> None:
    data = _session()
    data["thought_count"] = 5
    source = tmp_path / "session.json"
    source.write_text(json.dumps(data), encoding="utf-8")

    report = evaluate_hindsight_sessions([source])

    assert report["session_summary"][0]["reported_thought_count"] == 5
    assert report["session_summary"][0]["thought_count_matches_export"] is False


def test_unknown_verdict_and_outcome_are_counted_without_copying_values(tmp_path: Path) -> None:
    data = _session()
    data["thoughts"][0]["feedback"]["verdict"] = "private-custom-verdict"
    data["outcomes"]["private-custom-outcome"] = 9
    source = tmp_path / "session.json"
    source.write_text(json.dumps(data), encoding="utf-8")

    report = evaluate_hindsight_sessions([source])

    assert report["summary"]["unrecognized_feedback_records"] == 1
    assert report["outcome_counts"]["other"] == 9
    assert "private-custom-verdict" not in json.dumps(report)
    assert "private-custom-outcome" not in json.dumps(report)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "must be a JSON object"),
        ({"thoughts": []}, "session_id must be a non-empty string"),
        ({"thoughts": {}}, "thoughts must be an array"),
        ({"thoughts": [None]}, "thought 1 must be an object"),
        ({"thoughts": [{"feedback": {"verdict": 2}}]}, "feedback must have a string verdict"),
        ({"thoughts": [], "outcomes": {"error": -1}}, "must be an integer"),
        ({"thoughts": [{"trace": {"steps": [None]}}]}, "step 1 must be an object"),
        ({"thoughts": [{"trace": {"reflect_ms": True}}]}, "reflect_ms must be an integer"),
    ],
)
def test_malformed_session_exports_are_rejected(tmp_path: Path, payload: object, message: str) -> None:
    source = tmp_path / "session.json"
    if isinstance(payload, dict) and "session_id" not in payload and "session_id" not in message:
        payload["session_id"] = "synthetic-test-session"
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(InputError, match=message):
        evaluate_hindsight_sessions([source])


def test_demo_export_matches_report_and_html_is_standalone() -> None:
    report = evaluate_hindsight_sessions([EXAMPLE])
    page = render_hindsight_html(report)

    assert report["summary"]["verdict_counts"]["used"] == 2
    assert report["summary"]["verdict_counts"]["outdated"] == 1
    assert "Hindsight session review" in page
    assert "<script" not in page.lower()
    assert "https://" not in page
    assert json.loads((ROOT / "examples" / "hindsight-session-demo-report.json").read_text()) == report
    assert (ROOT / "examples" / "hindsight-session-demo-report.html").read_text() == page


def test_cli_writes_reports_and_rejects_overwriting_input(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    page = tmp_path / "report.html"
    command = [
        sys.executable,
        "-m",
        "tracebench.cli",
        "hindsight-session-report",
        str(EXAMPLE),
        "--json-out",
        str(output),
        "--html-out",
        str(page),
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert json.loads(output.read_text(encoding="utf-8"))["sessions"] == 1
    assert "Hindsight session review" in page.read_text(encoding="utf-8")

    overwrite = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench.cli",
            "hindsight-session-report",
            str(EXAMPLE),
            "--json-out",
            str(EXAMPLE),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert overwrite.returncode == 2
    assert "would overwrite input" in overwrite.stderr
