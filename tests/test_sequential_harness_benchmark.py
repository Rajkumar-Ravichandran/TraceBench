from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.sequential_harness_benchmark import (
    evaluate_sequential_harness_benchmark,
    load_sequential_harness_benchmark,
    render_sequential_harness_html,
)

EXAMPLE = Path(__file__).parents[1] / "examples" / "harness-sequence-benchmark.json"


class SequentialHarnessBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.benchmark = load_sequential_harness_benchmark(EXAMPLE)

    def test_reports_overall_position_and_cumulative_effects(self) -> None:
        report = evaluate_sequential_harness_benchmark(
            self.benchmark, bootstrap_draws=200, seed=17
        )
        self.assertEqual(report["counts"], {
            "repository_clusters": 3,
            "sequences": 3,
            "tasks_per_sequence": 3,
        })
        self.assertEqual(
            report["overall"]["strategies"]["static-harness"]["success_rate"],
            66.666667,
        )
        self.assertEqual(
            report["overall"]["strategies"]["adaptive-harness"]["cost_usd"],
            0.6,
        )
        self.assertEqual(
            report["position_results"][1]["paired_effects"]["cost_usd"][
                "candidate_minus_baseline"
            ],
            -0.2,
        )
        self.assertEqual(
            report["cumulative_results"][1]["paired_effects"]["cost_usd"][
                "candidate_minus_baseline"
            ],
            -0.1,
        )
        self.assertEqual(
            report["guardrails"]["success_non_inferiority"]["status"], "pass"
        )
        self.assertEqual(report["guardrails"]["cost_direction"]["status"], "lower_cost_supported")

    def test_bootstrap_is_deterministic(self) -> None:
        first = evaluate_sequential_harness_benchmark(
            self.benchmark, bootstrap_draws=300, seed=7
        )
        second = evaluate_sequential_harness_benchmark(
            self.benchmark, bootstrap_draws=300, seed=7
        )
        self.assertEqual(first, second)

    def test_repository_clusters_have_equal_weight(self) -> None:
        benchmark = json.loads(json.dumps(self.benchmark))
        extra = json.loads(json.dumps(benchmark["sequences"][0]))
        extra["id"] = "repo-a-seed-2"
        extra["seed"] = 2
        for task in extra["tasks"]:
            task["static-harness"]["cost_usd"] += 1.5
            task["adaptive-harness"]["cost_usd"] += 1.5
        benchmark["sequences"].append(extra)
        report = evaluate_sequential_harness_benchmark(benchmark, bootstrap_draws=100)
        self.assertEqual(
            report["overall"]["strategies"]["static-harness"]["cost_usd"], 1.0
        )

    def test_quality_guardrail_fails_when_candidate_is_worse_in_every_cluster(self) -> None:
        benchmark = json.loads(json.dumps(self.benchmark))
        for sequence in benchmark["sequences"]:
            for task in sequence["tasks"]:
                task["static-harness"]["success"] = True
                task["adaptive-harness"]["success"] = False
        report = evaluate_sequential_harness_benchmark(benchmark, bootstrap_draws=100)
        self.assertEqual(
            report["guardrails"]["success_non_inferiority"]["status"], "fail"
        )

    def test_rejects_bad_cluster_and_pairing_designs(self) -> None:
        cases = []
        one_repository = json.loads(json.dumps(self.benchmark))
        for sequence in one_repository["sequences"]:
            sequence["repository_id"] = "same-repo"
        cases.append(one_repository)
        changed_order = json.loads(json.dumps(self.benchmark))
        changed_order["sequences"][1]["repository_id"] = "repo-a"
        changed_order["sequences"][1]["seed"] = 2
        changed_order["sequences"][1]["tasks"][0]["id"] = "different"
        cases.append(changed_order)
        short_sequence = json.loads(json.dumps(self.benchmark))
        short_sequence["sequences"][0]["tasks"].pop()
        cases.append(short_sequence)
        duplicate_seed = json.loads(json.dumps(self.benchmark))
        duplicate_seed["sequences"][0]["repository_id"] = "repo-b"
        cases.append(duplicate_seed)
        for benchmark in cases:
            with self.subTest(benchmark=benchmark), self.assertRaises(InputError):
                evaluate_sequential_harness_benchmark(benchmark, bootstrap_draws=100)

    def test_rejects_invalid_measurements_and_bootstrap_options(self) -> None:
        cases = []
        boolean_cost = json.loads(json.dumps(self.benchmark))
        boolean_cost["sequences"][0]["tasks"][0]["static-harness"]["cost_usd"] = True
        cases.append(boolean_cost)
        invalid_success = json.loads(json.dumps(self.benchmark))
        invalid_success["sequences"][0]["tasks"][0]["adaptive-harness"]["success"] = 1
        cases.append(invalid_success)
        negative_time = json.loads(json.dumps(self.benchmark))
        negative_time["sequences"][0]["tasks"][0]["static-harness"]["duration_seconds"] = -1
        cases.append(negative_time)
        huge_value = json.loads(json.dumps(self.benchmark))
        huge_value["sequences"][0]["tasks"][0]["static-harness"]["cost_usd"] = 10**1000
        cases.append(huge_value)
        for benchmark in cases:
            with self.subTest(benchmark=benchmark), self.assertRaises(InputError):
                evaluate_sequential_harness_benchmark(benchmark, bootstrap_draws=100)
        with self.assertRaises(InputError):
            evaluate_sequential_harness_benchmark(self.benchmark, bootstrap_draws=99)
        with self.assertRaises(InputError):
            evaluate_sequential_harness_benchmark(self.benchmark, seed=True)

    def test_loader_rejects_duplicate_keys_bad_nesting_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "bad.json"
            path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaises(InputError):
                load_sequential_harness_benchmark(path)
            path.write_text("[" * 130 + "0" + "]" * 130, encoding="utf-8")
            with self.assertRaises(InputError):
                load_sequential_harness_benchmark(path)
            target = root / "valid.json"
            target.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(target)
            with self.assertRaises(InputError):
                load_sequential_harness_benchmark(link)

    def test_html_escapes_labels_and_shows_sequence_curves(self) -> None:
        benchmark = json.loads(json.dumps(self.benchmark))
        benchmark["benchmark"] = "<img src=x onerror=alert(1)>"
        benchmark["candidate"] = "<script>alert(1)</script>"
        for sequence in benchmark["sequences"]:
            for task in sequence["tasks"]:
                task[benchmark["candidate"]] = task.pop("adaptive-harness")
        page = render_sequential_harness_html(
            evaluate_sequential_harness_benchmark(benchmark, bootstrap_draws=100)
        )
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("Cumulative results", page)
        self.assertIn("Position results", page)

    def test_cli_writes_reports_and_uses_quality_gate_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main([
                    "harness-sequence-benchmark", str(EXAMPLE),
                    "--bootstrap", "100", "--seed", "9",
                    "--json-out", str(root / "report.json"),
                    "--html-out", str(root / "report.html"),
                ])
            self.assertEqual(code, 0)
            self.assertIn('"repository_clusters": 3', output.getvalue())
            report = json.loads((root / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["guardrails"]["success_non_inferiority"]["status"], "pass")
            self.assertIn(
                "Sequential harness benchmark",
                (root / "report.html").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                main(["harness-sequence-benchmark", str(EXAMPLE), "--json-out", str(EXAMPLE)]),
                2,
            )


if __name__ == "__main__":
    unittest.main()
