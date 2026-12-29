from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.gcpu_branch_benchmark import (
    evaluate_gcpu_branch_results,
    load_gcpu_branch_results,
    render_gcpu_branch_html,
)


def _task(
    task_id: str,
    *,
    greedy: bool,
    selected: bool,
    oracle: bool,
    winner: int,
    cancelled: int,
    wall: float,
    calls: int,
) -> dict:
    branch_one_passed = selected if winner == 1 else oracle and not greedy
    return {
        "task": task_id,
        "k": 2,
        "verify_mode": "visible",
        "greedy_passed": greedy,
        "kway_passed": selected,
        "oracle_pass_at_k": oracle,
        "winner_branch": winner,
        "cancelled_branches": cancelled,
        "wall_s": wall,
        "pass_wall_s": wall - 1 if selected else None,
        "gpu_calls": calls,
        "total_calls": calls + 2,
        "branches": {
            "0": {
                "wall_s": wall - 1,
                "stats": {"calls": calls - 1, "gpu": calls - 2},
                "hidden_passed": greedy,
                "visible_passed": greedy,
                "cancelled": cancelled == 1 and winner != 0,
            },
            "1": {
                "wall_s": wall,
                "stats": {"calls": 3, "gpu": 2},
                "hidden_passed": branch_one_passed,
                "visible_passed": None,
                "cancelled": cancelled == 1 and winner == 0,
            },
        },
    }


def _result() -> dict:
    tasks = {
        "task-a": _task("task-a", greedy=True, selected=True, oracle=True, winner=0, cancelled=1, wall=4, calls=6),
        "task-b": _task("task-b", greedy=False, selected=True, oracle=True, winner=1, cancelled=1, wall=6, calls=7),
        "task-c": _task("task-c", greedy=False, selected=False, oracle=True, winner=0, cancelled=0, wall=8, calls=8),
        "task-d": _task("task-d", greedy=True, selected=False, oracle=True, winner=1, cancelled=1, wall=10, calls=9),
    }
    return {"summary": {"tasks": 4, "k": 2, "verify_mode": "visible", "passed": 2, "branches_cancelled": 3}, "tasks": tasks}


class GcpuBranchBenchmarkTests(unittest.TestCase):
    def _load(self, value: dict) -> dict:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            return load_gcpu_branch_results(path)

    def test_reports_selected_lift_oracle_gap_and_branch_cost(self) -> None:
        result = evaluate_gcpu_branch_results(self._load(_result()), bootstrap_draws=500, seed=7)
        self.assertEqual(result["pass_rates"]["greedy"]["passed"], 2)
        self.assertEqual(result["pass_rates"]["selected_branch"]["passed"], 2)
        self.assertEqual(result["pass_rates"]["oracle_pass_at_k_upper_bound"]["passed"], 4)
        self.assertEqual(result["selection"]["rescued_greedy_failures"], 1)
        self.assertEqual(result["selection"]["regressed_greedy_passes"], 1)
        self.assertEqual(result["selection"]["oracle_passes_missed_by_selection"], 2)
        self.assertEqual(result["resource_summary"]["mean_cancelled_branches_per_task"], 0.75)
        self.assertEqual(
            result["paired_effect"]["bootstrap_95_pct"],
            evaluate_gcpu_branch_results(self._load(_result()), bootstrap_draws=500, seed=7)[
                "paired_effect"
            ]["bootstrap_95_pct"],
        )
        self.assertLessEqual(
            result["paired_effect"]["bootstrap_95_pct"][0],
            result["paired_effect"]["bootstrap_95_pct"][1],
        )

    def test_bootstrap_and_html_are_deterministic_and_escape_task_ids(self) -> None:
        value = _result()
        task = value["tasks"].pop("task-a")
        task["task"] = "<script>alert(1)</script>"
        value["tasks"][task["task"]] = task
        report = evaluate_gcpu_branch_results(self._load(value), bootstrap_draws=250, seed=9)
        self.assertEqual(
            report,
            evaluate_gcpu_branch_results(self._load(value), bootstrap_draws=250, seed=9),
        )
        rendered = render_gcpu_branch_html(report)
        self.assertNotIn("<script>alert(1)</script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertIn("Oracle pass@k upper bound", rendered)

    def test_wide_report_tables_are_keyboard_scrollable_and_show_mobile_hint(self) -> None:
        report = evaluate_gcpu_branch_results(
            self._load(_result()), bootstrap_draws=100, seed=3
        )
        rendered = render_gcpu_branch_html(report)
        self.assertEqual(rendered.count('role="region"'), 3)
        self.assertEqual(rendered.count('tabindex="0"'), 3)
        self.assertEqual(rendered.count("Focus the table and press left or right arrow"), 3)
        self.assertIn('class="task-results"', rendered)
        self.assertIn("table.task-results{min-width:58rem}", rendered)
        self.assertIn('event.key === "ArrowRight"', rendered)
        self.assertIn('event.key === "Home" || event.key === "End"', rendered)

    def test_rejects_oracle_mode_and_summary_mismatch(self) -> None:
        oracle = _result()
        oracle["summary"]["verify_mode"] = "oracle"
        with self.assertRaisesRegex(InputError, "oracle mode is an upper bound"):
            self._load(oracle)
        mismatch = _result()
        mismatch["summary"]["passed"] = 3
        with self.assertRaisesRegex(InputError, "does not match"):
            self._load(mismatch)

    def test_rejects_bad_branch_counts_and_boolean_measurements(self) -> None:
        bad_branches = _result()
        bad_branches["tasks"]["task-a"]["branches"].pop("1")
        with self.assertRaisesRegex(InputError, "exactly k"):
            self._load(bad_branches)
        bad_count = _result()
        bad_count["tasks"]["task-a"]["total_calls"] = True
        with self.assertRaisesRegex(InputError, "total_calls must be an integer"):
            self._load(bad_count)
        bad_cancelled = _result()
        bad_cancelled["tasks"]["task-a"]["branches"]["1"]["cancelled"] = False
        with self.assertRaisesRegex(InputError, "does not match branch records"):
            self._load(bad_cancelled)
        bad_timing = _result()
        bad_timing["tasks"]["task-a"]["pass_wall_s"] = 5
        with self.assertRaisesRegex(InputError, "must not exceed wall_s"):
            self._load(bad_timing)

    def test_rejects_duplicate_json_keys_and_symlink_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "bad.json"
            path.write_text('{"summary":{},"summary":{},"tasks":{}}', encoding="utf-8")
            with self.assertRaises(InputError):
                load_gcpu_branch_results(path)
            real = root / "real.json"
            real.write_text(json.dumps(_result()), encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(real)
            with self.assertRaisesRegex(InputError, "regular file"):
                load_gcpu_branch_results(link)

    def test_cli_writes_json_and_html_reports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "result.json"
            source.write_text(json.dumps(_result()), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main([
                    "branch-search-benchmark",
                    str(source),
                    "--bootstrap",
                    "100",
                    "--seed",
                    "11",
                    "--json-out",
                    str(root / "report.json"),
                    "--html-out",
                    str(root / "report.html"),
                ])
            self.assertEqual(code, 0)
            report = json.loads((root / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["task_count"], 4)
            self.assertIn("Oracle pass@k upper bound", (root / "report.html").read_text(encoding="utf-8"))
            self.assertEqual(json.loads(output.getvalue())["k"], 2)


if __name__ == "__main__":
    unittest.main()
