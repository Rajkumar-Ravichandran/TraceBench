from __future__ import annotations

import json
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.worktree_plan import audit_worktree_plan


def _write_plan(path: Path, workers: list[dict], schema_version: int = 1) -> Path:
    path.write_text(
        json.dumps({"schema_version": schema_version, "workers": workers}),
        encoding="utf-8",
    )
    return path


def test_disjoint_sibling_scopes_have_no_planned_risk(tmp_path: Path) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {"id": "worker-a", "planned_paths": ["src/a.py", "tests/a.py"]},
            {"id": "worker-b", "planned_paths": ["src/b.py", "docs/readme.md"]},
        ],
    )

    report = audit_worktree_plan(manifest)

    assert report["status"] == "pass"
    assert report["review_required"] is False
    assert report["planned_scope_risks"] == []
    assert report["workers"][0]["planned_paths"] == ["src/a.py", "tests/a.py"]
    assert report["execution_waves"] == [["worker-a", "worker-b"]]


def test_reports_exact_and_parent_child_overlaps_by_worker_pair(tmp_path: Path) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {"id": "worker-a", "planned_paths": ["src/app.py"]},
            {
                "id": "worker-b",
                "planned_paths": ["src/app.py/child", "src/app.py"],
            },
        ],
    )

    report = audit_worktree_plan(manifest)

    assert report["planned_scope_risks"] == [
        {
            "status": "review",
            "workers": ["worker-a", "worker-b"],
            "overlap_count": 2,
            "overlapping_paths": [
                {"left": "src/app.py", "right": "src/app.py"},
                {"left": "src/app.py", "right": "src/app.py/child"},
            ],
            "truncated": False,
            "reason": (
                "Planned scopes contain the same path or a parent/child path; "
                "review ownership before starting these workers."
            ),
        }
    ]


def test_reports_parent_scope_when_child_was_declared_first(tmp_path: Path) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {"id": "worker-a", "planned_paths": ["src/module/config.toml"]},
            {"id": "worker-b", "planned_paths": ["src/module"]},
        ],
    )

    report = audit_worktree_plan(manifest)

    assert report["planned_scope_risks"][0]["overlapping_paths"] == [
        {"left": "src/module/config.toml", "right": "src/module"}
    ]


def test_caps_overlap_examples_and_keeps_the_total_count(tmp_path: Path) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {"id": "worker-a", "planned_paths": ["src"]},
            {
                "id": "worker-b",
                "planned_paths": [f"src/file-{index:03}.py" for index in range(101)],
            },
        ],
    )

    risk = audit_worktree_plan(manifest)["planned_scope_risks"][0]

    assert risk["overlap_count"] == 101
    assert len(risk["overlapping_paths"]) == 100
    assert risk["truncated"] is True


def test_dependency_chain_is_scheduled_in_order(tmp_path: Path) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {
                "id": "worker-c",
                "planned_paths": ["docs/c.md"],
                "depends_on": ["worker-b"],
            },
            {"id": "worker-a", "planned_paths": ["src/a.py"]},
            {
                "id": "worker-b",
                "planned_paths": ["src/b.py"],
                "depends_on": ["worker-a"],
            },
        ],
    )

    report = audit_worktree_plan(manifest)

    assert report["execution_waves"] == [["worker-a"], ["worker-b"], ["worker-c"]]
    assert report["workers"][0]["depends_on"] == ["worker-b"]


def test_path_conflicts_are_serialized_but_disjoint_worker_runs_in_parallel(
    tmp_path: Path,
) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {"id": "worker-a", "planned_paths": ["src/shared.py"]},
            {"id": "worker-b", "planned_paths": ["src/shared.py"]},
            {"id": "worker-c", "planned_paths": ["docs/guide.md"]},
        ],
    )

    report = audit_worktree_plan(manifest)

    assert report["execution_waves"] == [["worker-a", "worker-c"], ["worker-b"]]
    assert report["review_required"] is True
    assert "does not infer semantic dependencies" in report["schedule_limit"]
    assert "undeclared dependencies" in report["path_match_limit"]


@pytest.mark.parametrize(
    ("dependency_value", "message"),
    [
        ("worker-b", "must be an array"),
        ([""], "non-empty, trimmed"),
        ([" worker-b"], "non-empty, trimmed"),
        (["worker-b", "worker-b"], "duplicate worker IDs"),
        (["worker-a"], "own worker ID"),
        (["missing"], "unknown worker"),
    ],
)
def test_rejects_invalid_dependencies(
    tmp_path: Path, dependency_value: object, message: str
) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {
                "id": "worker-a",
                "planned_paths": ["src/a.py"],
                "depends_on": dependency_value,
            },
            {"id": "worker-b", "planned_paths": ["src/b.py"]},
        ],
    )

    with pytest.raises(InputError, match=message):
        audit_worktree_plan(manifest)


def test_rejects_dependency_cycles(tmp_path: Path) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {
                "id": "worker-a",
                "planned_paths": ["src/a.py"],
                "depends_on": ["worker-b"],
            },
            {
                "id": "worker-b",
                "planned_paths": ["src/b.py"],
                "depends_on": ["worker-a"],
            },
        ],
    )

    with pytest.raises(InputError, match="dependencies contain a cycle"):
        audit_worktree_plan(manifest)


@pytest.mark.parametrize(
    "planned_path",
    [
        "",
        " /src/main.py",
        "/src/main.py",
        "C:/repo/file.py",
        "src/../secret",
        "./src/file.py",
        "src//file.py",
        "src/*.py",
        "src\\file.py",
        "src/file.py\x00",
    ],
)
def test_rejects_unsafe_or_ambiguous_paths(tmp_path: Path, planned_path: str) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json", [{"id": "worker-a", "planned_paths": [planned_path]}]
    )

    with pytest.raises(InputError):
        audit_worktree_plan(manifest)


@pytest.mark.parametrize(
    "workers",
    [
        [
            {"id": "same", "planned_paths": ["src/a.py"]},
            {"id": "same", "planned_paths": ["src/b.py"]},
        ],
        [{"id": "worker-a", "planned_paths": ["src/a.py", "src/a.py"]}],
        [{"id": "worker-a", "planned_paths": []}],
    ],
)
def test_rejects_duplicate_or_empty_worker_scopes(
    tmp_path: Path, workers: list[dict]
) -> None:
    manifest = _write_plan(tmp_path / "plan.json", workers)

    with pytest.raises(InputError):
        audit_worktree_plan(manifest)


def test_cli_writes_preflight_report(tmp_path: Path, capsys) -> None:
    manifest = _write_plan(
        tmp_path / "plan.json",
        [
            {"id": "worker-a", "planned_paths": ["src/app.py"]},
            {"id": "worker-b", "planned_paths": ["src/app.py"]},
        ],
    )
    output = tmp_path / "report.json"

    assert main(["worktree-plan", str(manifest), "--json-out", str(output)]) == 0

    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["planned_scope_risks"][0]["workers"] == ["worker-a", "worker-b"]
    assert json.loads(capsys.readouterr().out)["status"] == "pass"
    assert main(["worktree-plan", str(manifest), "--fail-on-overlap"]) == 1
    assert json.loads(capsys.readouterr().out)["review_required"] is True
