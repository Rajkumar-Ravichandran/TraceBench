from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.mlflow_issue_diff import diff_mlflow_issue_snapshots


def _issue(
    issue_id: str,
    *,
    status: str = "pending",
    severity: str | None = "medium",
    categories: list[str] | None = None,
    trace_count: int | None = 3,
    name: str | None = None,
    description: str = "Private issue narrative",
) -> dict:
    return {
        "issue_id": issue_id,
        "experiment_id": "exp-1",
        "name": name or f"Issue {issue_id}",
        "description": description,
        "status": status,
        "severity": severity,
        "categories": categories or ["correctness"],
        "trace_count": trace_count,
        "created_timestamp": 1,
        "last_updated_timestamp": 2,
    }


def _snapshot(
    issues: list[dict],
    *,
    captured_at: str,
    experiment_id: str = "exp-1",
    scope: str = "all-issues",
) -> dict:
    return {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "scope": scope,
        "captured_at": captured_at,
        "issues": issues,
    }


def _write(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_reports_new_absent_status_and_field_changes_without_issue_text(
    tmp_path: Path,
) -> None:
    baseline = _write(
        tmp_path / "before.json",
        _snapshot(
            [
                _issue("resolved", status="pending"),
                _issue("edited", severity="low"),
                _issue("absent"),
            ],
            captured_at="2026-12-28T10:00:00Z",
        ),
    )
    candidate = _write(
        tmp_path / "after.json",
        _snapshot(
            [
                _issue("resolved", status="resolved"),
                _issue(
                    "edited",
                    severity="high",
                    trace_count=8,
                    description="Changed private narrative",
                ),
                _issue("new"),
            ],
            captured_at="2026-12-29T10:00:00Z",
        ),
    )

    report = diff_mlflow_issue_snapshots(baseline, candidate)

    assert report["counts"] == {
        "baseline": 3,
        "candidate": 3,
        "new": 1,
        "absent_from_candidate": 1,
        "status_changed": 1,
        "other_fields_changed": 1,
        "unchanged": 0,
    }
    assert report["new_issue_ids"] == ["new"]
    assert report["absent_from_candidate_issue_ids"] == ["absent"]
    assert report["status_changes"] == [
        {"issue_id": "resolved", "from": "pending", "to": "resolved"}
    ]
    assert all("description" not in item for item in report["field_changes"])
    assert "Private issue narrative" not in json.dumps(report)
    assert any(
        "description" in item["changed_fields"] for item in report["field_changes"]
    )


def test_include_text_requires_explicit_opt_in(tmp_path: Path) -> None:
    baseline = _write(
        tmp_path / "before.json",
        _snapshot([_issue("x")], captured_at="2026-12-28T10:00:00Z"),
    )
    candidate = _write(
        tmp_path / "after.json",
        _snapshot(
            [_issue("x", description="Updated private narrative")],
            captured_at="2026-12-29T10:00:00Z",
        ),
    )

    report = diff_mlflow_issue_snapshots(baseline, candidate, include_text=True)

    assert report["text_included"] is True
    assert report["field_changes"][0]["text_changes"]["description"] == {
        "before": "Private issue narrative",
        "after": "Updated private narrative",
    }


def test_unchanged_snapshot_records_are_counted(tmp_path: Path) -> None:
    issue = _issue("same")
    baseline = _write(
        tmp_path / "before.json",
        _snapshot([issue], captured_at="2026-12-28T10:00:00Z"),
    )
    candidate = _write(
        tmp_path / "after.json",
        _snapshot([issue], captured_at="2026-12-29T10:00:00Z"),
    )

    report = diff_mlflow_issue_snapshots(baseline, candidate)

    assert report["counts"]["unchanged"] == 1
    assert report["field_changes"] == []


@pytest.mark.parametrize(
    ("candidate_overrides", "message"),
    [
        ({"experiment_id": "other"}, "same experiment_id"),
        ({"scope": "pending-only"}, "same scope"),
        ({"captured_at": "2026-12-28T09:00:00Z"}, "must be later"),
    ],
)
def test_rejects_incompatible_snapshots(
    tmp_path: Path, candidate_overrides: dict, message: str
) -> None:
    baseline = _write(
        tmp_path / "before.json",
        _snapshot([_issue("x")], captured_at="2026-12-28T10:00:00Z"),
    )
    candidate_data = _snapshot([_issue("x")], captured_at="2026-12-29T10:00:00Z")
    candidate_data.update(candidate_overrides)
    if "experiment_id" in candidate_overrides:
        candidate_data["issues"][0]["experiment_id"] = candidate_overrides[
            "experiment_id"
        ]
    candidate = _write(tmp_path / "after.json", candidate_data)

    with pytest.raises(InputError, match=message):
        diff_mlflow_issue_snapshots(baseline, candidate)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda value: value["issues"].append(value["issues"][0]),
            "duplicate issue_id",
        ),
        (
            lambda value: value["issues"][0].update(status="open"),
            "status must be one of",
        ),
        (
            lambda value: value["issues"][0].update(trace_count=True),
            "trace_count must be",
        ),
        (
            lambda value: value.update(captured_at="2026-12-28T10:00:00"),
            "with a timezone",
        ),
    ],
)
def test_rejects_malformed_snapshot_rows(tmp_path: Path, mutate, message: str) -> None:
    base = _snapshot([_issue("x")], captured_at="2026-12-28T10:00:00Z")
    mutate(base)
    baseline = _write(tmp_path / "before.json", base)
    candidate = _write(
        tmp_path / "after.json",
        _snapshot([_issue("x")], captured_at="2026-12-29T10:00:00Z"),
    )

    with pytest.raises(InputError, match=message):
        diff_mlflow_issue_snapshots(baseline, candidate)


def test_cli_writes_a_diff_report_and_rejects_output_overwrite(
    tmp_path: Path, capsys
) -> None:
    baseline = _write(
        tmp_path / "before.json",
        _snapshot([_issue("x")], captured_at="2026-12-28T10:00:00Z"),
    )
    candidate = _write(
        tmp_path / "after.json",
        _snapshot([_issue("x", status="resolved")], captured_at="2026-12-29T10:00:00Z"),
    )
    output = tmp_path / "diff.json"

    assert (
        main(
            [
                "mlflow-issue-diff",
                str(baseline),
                str(candidate),
                "--json-out",
                str(output),
            ]
        )
        == 0
    )
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["counts"]["status_changed"] == 1
    assert report["text_included"] is False

    assert (
        main(
            [
                "mlflow-issue-diff",
                str(baseline),
                str(candidate),
                "--json-out",
                str(baseline),
            ]
        )
        == 2
    )
    assert "would overwrite input" in capsys.readouterr().err
