from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.errors import InputError
from tracebench.cli import main
from tracebench.harness2_import import (
    harness2_summaries_to_sequence_benchmark,
    load_harness2_summaries,
)
from tracebench.sequential_harness_benchmark import evaluate_sequential_harness_benchmark


def summary(task_id: str, repository_id: str = "repo-a", seed: int = 1, *, chosen: str = "c1") -> dict:
    return {
        "task_id": task_id,
        "task_fingerprint": f"sha256:{task_id}",
        "repository_id": repository_id,
        "seed": seed,
        "experiment": {
            "benchmark": "Synthetic Harness² tasks",
            "model": "offline-model-label",
            "executor": "offline-demo",
            "subset": "synthetic",
            "k": 1,
            "tag": "test",
        },
        "status": "ok",
        "modes": {
            "agg": {"ok": True, "finals": ["agg1"], "stages": [{"label": "INV"}], "fell_back": []},
            "seq": {"ok": True, "finals": ["c1"], "stages": [{"label": "DOM"}], "fell_back": []},
        },
        "selections": {
            "agg": {"ok": True, "chosen_label": "agg1"},
            "seq": {"ok": True, "chosen_label": chosen},
        },
        "measurements": {
            "agg1": {"success": True, "cost_usd": 0.4, "duration_seconds": 12, "evidence": {"verifier": "offline-check", "reference": f"artifact://checks/{repository_id}/{task_id}/agg1.json"}},
            "c1": {"success": False, "cost_usd": 0.3, "duration_seconds": 10, "evidence": {"verifier": "offline-check", "reference": f"artifact://checks/{repository_id}/{task_id}/c1.json"}},
        },
    }


def convert(rows: list[dict]) -> dict:
    return harness2_summaries_to_sequence_benchmark(
        rows,
        benchmark_id="demo",
        benchmark="Synthetic Harness² tasks",
        model="offline-model-label",
        baseline="agg",
        candidate="seq",
    )


def valid_rows() -> list[dict]:
    return [
        summary("inspect", "repo-a", 1),
        summary("change", "repo-a", 1),
        summary("inspect", "repo-b", 1),
        summary("change", "repo-b", 1),
    ]


class Harness2ImportTests(unittest.TestCase):
    def test_preserves_selected_run_lineage_and_adds_warning(self) -> None:
        result = convert(valid_rows())
        self.assertEqual(result["sequences"][0]["tasks"][1]["seq"]["success"], False)
        self.assertEqual(result["source"]["lineage"][0]["modes"]["seq"]["chosen_label"], "c1")
        self.assertIn("do not prove task correctness", result["source"]["evidence_warning"])
        by_repo = {row["repository_id"]: row for row in result["sequences"]}
        self.assertEqual(by_repo["repo-a"]["tasks"][1]["id"], "change")
        self.assertEqual(by_repo["repo-b"]["tasks"][0]["id"], "inspect")
        self.assertEqual(result["sequences"][0]["tasks"][0]["id"], "inspect")

    def test_stage_lineage_omits_free_text_notes_and_errors(self) -> None:
        private_note = "synthetic-private-note@example.invalid"
        raw_error = "ValueError: prompt contained synthetic-private-payload"
        rows = valid_rows()
        rows[0]["modes"]["agg"]["stages"] = [
            {
                "label": "INV",
                "dim": "invariant",
                "fell_back": True,
                "kept_base": False,
                "execution_failed": True,
                "attempts": 2,
                "usd": 0.25,
                "cached": False,
                "notes": private_note,
                "error": raw_error,
                "unexpected_output": "must not be copied",
            }
        ]
        rows[0]["modes"]["agg"]["fell_back"] = ["INV"]

        result = convert(rows)
        serialized = json.dumps(result)
        stage = result["source"]["lineage"][0]["modes"]["agg"]["stages"][0]

        self.assertNotIn(private_note, serialized)
        self.assertNotIn(raw_error, serialized)
        self.assertNotIn("must not be copied", serialized)
        self.assertEqual(
            stage,
            {
                "label": "INV",
                "dim": "invariant",
                "fell_back": True,
                "kept_base": False,
                "execution_failed": True,
                "attempts": 2,
                "usd": 0.25,
                "cached": False,
            },
        )
        self.assertEqual(result["source"]["lineage"][0]["modes"]["agg"]["fell_back"], ["INV"])

    def test_rejects_malformed_stage_metadata_and_fallback_mismatch(self) -> None:
        malformed_stage = summary("inspect")
        malformed_stage["modes"]["seq"]["stages"] = [{"label": "bad stage"}]
        mismatched_fallback = summary("inspect")
        mismatched_fallback["modes"]["seq"]["stages"] = [{"label": "DOM", "fell_back": True}]
        mismatched_fallback["modes"]["seq"]["fell_back"] = []
        for row in (malformed_stage, mismatched_fallback):
            with self.subTest(row=row), self.assertRaises(InputError):
                convert([row, summary("change"), *valid_rows()[2:]])

    def test_rejects_partial_or_unpaired_mode_data(self) -> None:
        partial = summary("inspect")
        partial["status"] = "partial"
        missing = summary("change")
        del missing["selections"]["seq"]
        for rows in ([partial, summary("change"), *valid_rows()[2:]], [summary("inspect"), missing, *valid_rows()[2:]]):
            with self.subTest(rows=rows), self.assertRaises(InputError):
                convert(list(rows))

    def test_rejects_malformed_selection_and_final_run_shapes(self) -> None:
        malformed_selections = summary("inspect")
        malformed_selections["selections"] = "seq"
        malformed_finals = summary("inspect")
        malformed_finals["modes"]["seq"]["finals"] = ["c1", {}]
        duplicate_finals = summary("inspect")
        duplicate_finals["modes"]["seq"]["finals"] = ["c1", "c1"]
        for row in (malformed_selections, malformed_finals, duplicate_finals):
            with self.subTest(row=row), self.assertRaises(InputError):
                convert([row, summary("change"), *valid_rows()[2:]])

    def test_rejects_missing_selected_measure_and_duplicate_task(self) -> None:
        no_measure = summary("inspect")
        del no_measure["measurements"]["c1"]
        for rows in ([no_measure, summary("change"), *valid_rows()[2:]], [summary("same"), summary("same"), *valid_rows()[2:]]):
            with self.subTest(rows=rows), self.assertRaises(InputError):
                convert(list(rows))

    def test_rejects_single_repository_cluster(self) -> None:
        with self.assertRaisesRegex(InputError, "two repositories"):
            convert([summary("one"), summary("two")])

    def test_rejects_mixed_experiment_and_nonfinal_selection(self) -> None:
        mixed = summary("change", "repo-a")
        mixed["experiment"]["executor"] = "different-executor"
        bad_selection = summary("change", "repo-a")
        bad_selection["selections"]["seq"]["chosen_label"] = "not-a-final"
        mismatched_task = summary("inspect", "repo-b")
        mismatched_task["task_fingerprint"] = "sha256:changed"
        no_evidence = summary("change", "repo-a")
        del no_evidence["measurements"]["c1"]["evidence"]
        for rows in (
            [summary("inspect"), mixed, *valid_rows()[2:]],
            [summary("inspect"), bad_selection, *valid_rows()[2:]],
            [summary("inspect"), summary("change"), mismatched_task, summary("change", "repo-b")],
            [summary("inspect"), no_evidence, *valid_rows()[2:]],
        ):
            with self.subTest(rows=rows), self.assertRaises(InputError):
                convert(list(rows))

    def test_loader_rejects_symlinks_and_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "summary.json"
            target.write_text(json.dumps(summary("inspect")), encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(target)
            with self.assertRaises(InputError):
                load_harness2_summaries([link])
            target.write_text("{broken", encoding="utf-8")
            with self.assertRaises(InputError):
                load_harness2_summaries([target])

    def test_cli_writes_manifest_and_rejects_overwriting_any_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = []
            for index, row in enumerate(valid_rows()):
                path = root / f"summary-{index}.json"
                path.write_text(json.dumps(row), encoding="utf-8")
                paths.append(path)
            args = [
                "harness-import-harness2",
                *map(str, paths),
                "--id", "demo",
                "--benchmark", "Synthetic Harness² tasks",
                "--model", "offline-model-label",
                "--baseline", "agg",
                "--candidate", "seq",
                "--json-out", str(root / "import.json"),
            ]
            self.assertEqual(main(args), 0)
            output = json.loads((root / "import.json").read_text(encoding="utf-8"))
            self.assertEqual(len(output["source"]["lineage"]), 4)
            report = evaluate_sequential_harness_benchmark(output, bootstrap_draws=100)
            self.assertEqual(report["counts"]["repository_clusters"], 2)
            overwrite = args.copy()
            overwrite[-1] = str(paths[-1])
            self.assertEqual(main(overwrite), 2)


if __name__ == "__main__":
    unittest.main()
