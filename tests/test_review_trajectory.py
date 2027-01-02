from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.review_trajectory import (
    load_review_trajectory,
    render_review_trajectory_html,
)


def _benchmark(benchmark_id: str, defect_ids: list[str]) -> dict:
    return {
        "schema_version": 1,
        "id": benchmark_id,
        "files": [
            {
                "path": "src/app.py",
                "content": "first\nsecond\nthird\n",
                "changed_ranges": [{"start_line": 1, "end_line": 3}],
            }
        ],
        "defects": [
            {
                "id": defect_id,
                "file": "src/app.py",
                "start_line": index,
                "end_line": index,
                "category": "logic",
                "evidence_lines": [index],
            }
            for index, defect_id in enumerate(defect_ids, 1)
        ],
    }


def _results(
    benchmark_id: str, detected: list[tuple[str, int]], reviewer: str = "reviewer"
) -> dict:
    return {
        "schema_version": 1,
        "benchmark_id": benchmark_id,
        "runs": [
            {
                "id": "run-1",
                "reviewer": reviewer,
                "findings": [
                    {
                        "id": defect_id,
                        "file": "src/app.py",
                        "start_line": line,
                        "end_line": line,
                        "category": "logic",
                        "summary": "Detected labelled behavior.",
                    }
                    for defect_id, line in detected
                ],
            }
        ],
    }


class ReviewTrajectoryTests(unittest.TestCase):
    def _write_json(self, root: Path, name: str, value: dict) -> None:
        (root / name).write_text(json.dumps(value), encoding="utf-8")

    def test_reports_new_persistent_and_resolved_defect_transitions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_json(
                root, "base.json", _benchmark("base", ["existing", "resolved"])
            )
            self._write_json(
                root,
                "base-results.json",
                _results("base", [("existing", 1), ("resolved", 2)]),
            )
            self._write_json(root, "next.json", _benchmark("next", ["existing", "new"]))
            next_results = _results("next", [("existing", 1)])
            next_results["runs"].append(
                {"id": "run-2", "reviewer": "reviewer", "findings": []}
            )
            self._write_json(root, "next-results.json", next_results)
            self._write_json(
                root,
                "trajectory.json",
                {
                    "schema_version": 1,
                    "id": "sample",
                    "checkpoints": [
                        {
                            "id": "before",
                            "benchmark": "base.json",
                            "results": "base-results.json",
                        },
                        {
                            "id": "after",
                            "benchmark": "next.json",
                            "results": "next-results.json",
                        },
                    ],
                },
            )

            report = load_review_trajectory(root / "trajectory.json")

        first, second = report["checkpoints"]
        self.assertIsNone(first["new_defect_count"])
        self.assertEqual(second["new_defect_count"], 1)
        self.assertEqual(second["persistent_defect_count"], 1)
        self.assertEqual(second["resolved_defect_count"], 1)
        reviewer = second["reviewers"][0]
        self.assertEqual(reviewer["precision"], 0.5)
        self.assertAlmostEqual(reviewer["f1"], 1 / 3)
        self.assertEqual(reviewer["new_defect_recall"], 0.0)
        self.assertEqual(reviewer["persistent_defect_recall"], 0.5)
        self.assertEqual(reviewer["run_count"], 2)

    def test_manifest_rejects_paths_that_escape_its_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_json(
                root,
                "trajectory.json",
                {
                    "schema_version": 1,
                    "id": "sample",
                    "checkpoints": [
                        {
                            "id": "a",
                            "benchmark": "../outside.json",
                            "results": "r.json",
                        },
                        {"id": "b", "benchmark": "b.json", "results": "s.json"},
                    ],
                },
            )
            with self.assertRaisesRegex(InputError, "safe path"):
                load_review_trajectory(root / "trajectory.json")

    def test_manifest_rejects_symlinks_that_escape_its_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outside = root.parent / f"{root.name}-outside.json"
            outside.write_text("{}", encoding="utf-8")
            try:
                (root / "link.json").symlink_to(outside)
                self._write_json(
                    root,
                    "trajectory.json",
                    {
                        "schema_version": 1,
                        "id": "sample",
                        "checkpoints": [
                            {"id": "a", "benchmark": "link.json", "results": "r.json"},
                            {"id": "b", "benchmark": "b.json", "results": "s.json"},
                        ],
                    },
                )
                with self.assertRaisesRegex(InputError, "resolve to a file below"):
                    load_review_trajectory(root / "trajectory.json")
            finally:
                outside.unlink(missing_ok=True)

    def test_manifest_rejects_duplicate_checkpoint_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_json(
                root,
                "trajectory.json",
                {
                    "schema_version": 1,
                    "id": "sample",
                    "checkpoints": [
                        {"id": "same", "benchmark": "a.json", "results": "r.json"},
                        {"id": "same", "benchmark": "b.json", "results": "s.json"},
                    ],
                },
            )
            with self.assertRaisesRegex(InputError, "duplicate review checkpoint"):
                load_review_trajectory(root / "trajectory.json")

    def test_html_escapes_user_controlled_labels_and_shows_unknown_baseline(self):
        report = {
            "scope": "A <script> is not markup.",
            "checkpoints": [
                {
                    "checkpoint_id": "<base>",
                    "reviewers": [
                        {
                            "reviewer": "<reviewer>",
                            "mean": {"precision": None, "recall": None, "f1": None},
                            "new_defect_recall": None,
                            "persistent_defect_recall": None,
                            "run_count": 1,
                        }
                    ],
                }
            ],
        }
        rendered = render_review_trajectory_html(report)
        self.assertIn("&lt;base&gt;", rendered)
        self.assertIn("&lt;reviewer&gt;", rendered)
        self.assertIn("Not available", rendered)
        self.assertIn("Overall precision", rendered)
        self.assertIn("Overall F1", rendered)
        self.assertNotIn("A <script> is not markup", rendered)
        self.assertIn(r"A \u003cscript\u003e is not markup.", rendered)

    def test_cli_writes_json_and_html_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_json(root, "base.json", _benchmark("base", ["d1"]))
            self._write_json(root, "base-results.json", _results("base", [("d1", 1)]))
            self._write_json(root, "next.json", _benchmark("next", ["d1", "d2"]))
            self._write_json(root, "next-results.json", _results("next", [("d1", 1)]))
            manifest = root / "trajectory.json"
            self._write_json(
                root,
                "trajectory.json",
                {
                    "schema_version": 1,
                    "id": "cli-demo",
                    "checkpoints": [
                        {
                            "id": "base",
                            "benchmark": "base.json",
                            "results": "base-results.json",
                        },
                        {
                            "id": "next",
                            "benchmark": "next.json",
                            "results": "next-results.json",
                        },
                    ],
                },
            )
            json_out = root / "report.json"
            html_out = root / "report.html"
            with redirect_stdout(StringIO()):
                status = main(
                    [
                        "review-trajectory",
                        str(manifest),
                        "--json-out",
                        str(json_out),
                        "--html-out",
                        str(html_out),
                    ]
                )

            self.assertEqual(status, 0)
            self.assertEqual(
                json.loads(json_out.read_text())["trajectory_id"], "cli-demo"
            )
            self.assertIn("Review trajectory", html_out.read_text())


if __name__ == "__main__":
    unittest.main()
