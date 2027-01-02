from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.scbench_trajectory import (
    load_scbench_trajectory,
    render_scbench_trajectory_html,
)


def _row(
    problem: str,
    checkpoint: str,
    idx: int,
    *,
    strict: float = 1.0,
    core: float = 1.0,
    regression_total: int = 4,
    regression_passed: int = 4,
    verbosity: float | None = 0.2,
    erosion: float | None = 0.1,
    version: str | None = "0.1.3",
) -> dict:
    return {
        "problem": problem,
        "version": 1,
        "checkpoint": checkpoint,
        "idx": idx,
        "state": "ran",
        "strict_pass_rate": strict,
        "core_pass_rate": core,
        "regression_total": regression_total,
        "regression_passed": regression_passed,
        "verbosity": verbosity,
        "erosion": erosion,
        "cc_max": 5 + idx,
        "cost": 0.01 * idx,
        "duration": 12.0 * idx,
        "steps": 3 * idx,
        "scb_check_version": version,
        "path": "/private/run/path/must-not-be-copied",
    }


class ScbenchTrajectoryTests(unittest.TestCase):
    def _load(self, *rows: dict) -> dict:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint_results.jsonl"
            path.write_text(
                "\n".join(json.dumps(row) for row in rows), encoding="utf-8"
            )
            return load_scbench_trajectory(path)

    def test_sorts_per_problem_and_reports_adjacent_outcome_and_quality_changes(self):
        report = self._load(
            _row(
                "alpha",
                "checkpoint_2",
                2,
                strict=0.75,
                regression_passed=3,
                verbosity=0.35,
                erosion=0.4,
            ),
            _row("beta", "checkpoint_1", 1),
            _row("alpha", "checkpoint_1", 1),
        )

        alpha = report["problems"][0]["checkpoints"]
        self.assertEqual(report["row_count"], 3)
        self.assertEqual(
            [row["checkpoint"] for row in alpha], ["checkpoint_1", "checkpoint_2"]
        )
        self.assertIsNone(alpha[0]["quality_delta_from_previous"])
        self.assertEqual(alpha[1]["quality_comparison_status"], "comparable")
        self.assertAlmostEqual(
            alpha[1]["outcome_delta_from_previous"]["strict_pass_rate"], -0.25
        )
        self.assertAlmostEqual(
            alpha[1]["outcome_delta_from_previous"]["regression_pass_rate"], -0.25
        )
        self.assertAlmostEqual(
            alpha[1]["quality_delta_from_previous"]["verbosity"], 0.15
        )
        self.assertAlmostEqual(alpha[1]["quality_delta_from_previous"]["erosion"], 0.3)
        self.assertEqual(alpha[1]["quality_delta_from_previous"]["cc_max"], 1.0)
        self.assertNotIn("path", json.dumps(report))

    def test_does_not_compare_code_metrics_across_scb_check_versions(self):
        report = self._load(
            _row("alpha", "checkpoint_1", 1, version="0.1.2"),
            _row("alpha", "checkpoint_2", 2, strict=0.8, version="0.1.3"),
        )
        second = report["problems"][0]["checkpoints"][1]
        self.assertEqual(
            second["quality_comparison_status"], "scb_check_version_changed"
        )
        self.assertIsNone(second["quality_delta_from_previous"])
        self.assertAlmostEqual(
            second["outcome_delta_from_previous"]["strict_pass_rate"], -0.2
        )

    def test_does_not_compare_across_checkpoint_gaps(self):
        report = self._load(
            _row("alpha", "checkpoint_1", 1),
            _row("alpha", "checkpoint_3", 3, strict=0.5),
        )
        second = report["problems"][0]["checkpoints"][1]
        self.assertEqual(second["quality_comparison_status"], "checkpoint_gap")
        self.assertIsNone(second["quality_delta_from_previous"])
        self.assertIsNone(second["outcome_delta_from_previous"])

    def test_does_not_compare_rows_when_a_checkpoint_did_not_run(self):
        previous = _row("alpha", "checkpoint_1", 1)
        current = _row("alpha", "checkpoint_2", 2, strict=0.5)
        current["state"] = "failed"
        second = self._load(previous, current)["problems"][0]["checkpoints"][1]
        self.assertEqual(
            second["outcome_comparison_status"], "current_checkpoint_not_ran"
        )
        self.assertEqual(
            second["quality_comparison_status"], "current_checkpoint_not_ran"
        )
        self.assertIsNone(second["outcome_delta_from_previous"])
        self.assertIsNone(second["quality_delta_from_previous"])

    def test_zero_regression_tests_are_not_reported_as_full_success(self):
        report = self._load(
            _row("alpha", "checkpoint_1", 1, regression_total=0, regression_passed=0)
        )
        row = report["problems"][0]["checkpoints"][0]
        self.assertIsNone(row["regression_pass_rate"])

    def test_html_explains_missing_delta_denominators(self):
        report = self._load(
            _row("alpha", "checkpoint_1", 1, regression_total=0, regression_passed=0),
            _row("alpha", "checkpoint_2", 2, erosion=None),
        )
        second = report["problems"][0]["checkpoints"][1]
        self.assertIn(
            "no regression tests at previous checkpoint",
            second["outcome_delta_unavailable"]["regression_pass_rate"],
        )
        self.assertEqual(
            second["quality_delta_unavailable"]["erosion"],
            "erosion not measured at current checkpoint",
        )
        rendered = render_scbench_trajectory_html(report)
        self.assertIn("no regression tests at previous checkpoint", rendered)
        self.assertIn("erosion not measured at current checkpoint", rendered)

    def test_rejects_duplicate_json_keys_and_invalid_measurements(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.jsonl"
            path.write_text('{"problem":"a","problem":"b"}', encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate JSON key"):
                load_scbench_trajectory(path)

        for field, value in (
            ("strict_pass_rate", 1.1),
            ("erosion", -0.1),
            ("regression_passed", 5),
        ):
            with self.subTest(field=field):
                row = _row("alpha", "checkpoint_1", 1)
                row[field] = value
                with self.assertRaises(InputError):
                    self._load(row)

    def test_rejects_json_integer_beyond_runtime_parser_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "large-integer.jsonl"
            row = json.dumps(_row("alpha", "checkpoint_1", 1))
            row = row.replace('"cost": 0.01', '"cost":' + "9" * 5_000)
            path.write_text(row, encoding="utf-8")
            with self.assertRaisesRegex(InputError, "invalid SlopCodeBench JSON"):
                load_scbench_trajectory(path)

    def test_html_renders_large_maximum_complexity_as_an_integer(self):
        row = _row("alpha", "checkpoint_1", 1)
        row["cc_max"] = 10**400
        rendered = render_scbench_trajectory_html(self._load(row))
        self.assertIn(str(10**400), rendered)

    def test_rejects_duplicate_checkpoint_indices(self):
        with self.assertRaisesRegex(InputError, "duplicate checkpoint indices"):
            self._load(
                _row("alpha", "checkpoint_1", 1),
                _row("alpha", "checkpoint_other", 1),
            )

    def test_requires_core_fields_and_rejects_overflowing_measurements(self):
        row = _row("alpha", "checkpoint_1", 1)
        del row["strict_pass_rate"]
        with self.assertRaisesRegex(
            InputError, "missing required fields: strict_pass_rate"
        ):
            self._load(row)

        row = _row("alpha", "checkpoint_1", 1)
        row["cost"] = 10**400
        with self.assertRaisesRegex(InputError, "cost must be finite"):
            self._load(row)

    def test_rejects_mixed_problem_versions(self):
        first = _row("alpha", "checkpoint_1", 1)
        second = _row("alpha", "checkpoint_2", 2)
        second["version"] = 2
        with self.assertRaisesRegex(InputError, "mixes problem versions"):
            self._load(first, second)

    def test_input_size_is_bounded_before_jsonl_parsing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "too-large.jsonl"
            path.write_bytes(b" " * 11)
            with (
                patch("tracebench.scbench_trajectory.MAX_INPUT_BYTES", 10),
                self.assertRaisesRegex(InputError, "input limit"),
            ):
                load_scbench_trajectory(path)

    def test_html_escapes_labels_and_states_scope(self):
        report = self._load(
            _row("alpha", "checkpoint_1", 1),
            _row(
                "alpha", "checkpoint_2", 2, verbosity=None, erosion=None, version=None
            ),
        )
        report["problems"][0]["problem"] = "<unsafe>"
        rendered = render_scbench_trajectory_html(report)
        self.assertIn("&lt;unsafe&gt;", rendered)
        self.assertNotIn("<unsafe>", rendered)
        self.assertIn("same scb-check version", rendered)
        self.assertIn("Not measured", rendered)
        self.assertIn("Not compared: missing scb-check version for current", rendered)
        self.assertIn("Core change (pp)", rendered)
        self.assertIn("scb-check version", rendered)
        self.assertIn("Not compared: missing scb-check version for current", rendered)
        self.assertIn('role="region" tabindex="0"', rendered)
        self.assertIn("Scroll horizontally to view all 16 columns", rendered)
        self.assertIn(
            "Focus the table below and use the arrow keys to scroll", rendered
        )
        self.assertIn('aria-describedby="scbench-scroll-hint-1"', rendered)
        self.assertIn("thead th:first-child{position:sticky;left:0", rendered)
        self.assertIn("tbody th[scope=row]{position:sticky;left:0", rendered)
        self.assertIn("event.key!=='ArrowLeft'&&event.key!=='ArrowRight'", rendered)
        self.assertIn("region.scrollBy", rendered)

    def test_cli_writes_json_and_html_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "checkpoint_results.jsonl"
            source.write_text(
                "\n".join(
                    json.dumps(row)
                    for row in (
                        _row("alpha", "checkpoint_1", 1),
                        _row("alpha", "checkpoint_2", 2, strict=0.75),
                    )
                ),
                encoding="utf-8",
            )
            json_out = root / "trajectory.json"
            html_out = root / "trajectory.html"
            with redirect_stdout(StringIO()):
                status = main(
                    [
                        "scbench-trajectory",
                        str(source),
                        "--json-out",
                        str(json_out),
                        "--html-out",
                        str(html_out),
                    ]
                )

            self.assertEqual(status, 0)
            self.assertEqual(json.loads(json_out.read_text())["row_count"], 2)
            self.assertIn("SCBench checkpoint trajectory", html_out.read_text())

    def test_cli_requires_a_report_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "checkpoint_results.jsonl"
            source.write_text(json.dumps(_row("alpha", "checkpoint_1", 1)))
            error = StringIO()
            with redirect_stderr(error):
                status = main(["scbench-trajectory", str(source)])
            self.assertEqual(status, 2)
            self.assertIn("requires --json-out or --html-out", error.getvalue())
