from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.harness2_import import (
    harness2_manifest_template,
    harness2_summaries_to_sequence_benchmark,
    load_harness2_native_inputs,
    load_harness2_summaries,
)
from tracebench.sequential_harness_benchmark import (
    evaluate_sequential_harness_benchmark,
)


def summary(
    task_id: str, repository_id: str = "repo-a", seed: int = 1, *, chosen: str = "c1"
) -> dict:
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
            "agg": {
                "ok": True,
                "finals": ["agg1"],
                "stages": [{"label": "INV"}],
                "fell_back": [],
            },
            "seq": {
                "ok": True,
                "finals": ["c1"],
                "stages": [{"label": "DOM"}],
                "fell_back": [],
            },
        },
        "selections": {
            "agg": {"ok": True, "chosen_label": "agg1"},
            "seq": {"ok": True, "chosen_label": chosen},
        },
        "measurements": {
            "agg1": {
                "success": True,
                "cost_usd": 0.4,
                "duration_seconds": 12,
                "evidence": {
                    "verifier": "offline-check",
                    "reference": f"artifact://checks/{repository_id}/{task_id}/agg1.json",
                },
            },
            "c1": {
                "success": False,
                "cost_usd": 0.3,
                "duration_seconds": 10,
                "evidence": {
                    "verifier": "offline-check",
                    "reference": f"artifact://checks/{repository_id}/{task_id}/c1.json",
                },
            },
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


def native_summary(task_id: str, seed: int | None = 7) -> dict:
    """Match the public TaskResult shape emitted by Harness² schedule.run_task."""
    return {
        "task_id": task_id,
        "domain": "synthetic",
        "k": 1,
        "seed": seed,
        "status": "ok",
        "base": [],
        "errors": [],
        "modes": {
            "agg": {
                "ok": True,
                "finals": ["final1"],
                "stages": [
                    {"label": "INV", "usd": 0.1, "notes": "private trace detail"}
                ],
                "fell_back": [],
            },
            "seq": {
                "ok": True,
                "finals": ["final1"],
                "stages": [
                    {"label": "SEQ", "usd": 0.2, "error": "private trace detail"}
                ],
                "fell_back": [],
            },
        },
        "selections": {
            "agg": {"ok": True, "chosen_label": "final1"},
            "seq": {"ok": True, "chosen_label": "final1"},
        },
    }


def native_measurement(success: bool, reference: str) -> dict:
    return {
        "run_label": "final1",
        "success": success,
        "cost_usd": 0.1,
        "duration_seconds": 5.0,
        "evidence": {"verifier": "offline-fixture-check", "reference": reference},
    }


class Harness2ImportTests(unittest.TestCase):
    def test_bundled_native_example_is_digest_bound_and_runnable(self) -> None:
        root = Path(__file__).parents[1] / "examples" / "harness2" / "native"
        paths = [
            root / "repo-a-inspect.summary.json",
            root / "repo-a-change.summary.json",
            root / "repo-b-inspect.summary.json",
            root / "repo-b-change.summary.json",
        ]
        rows = load_harness2_native_inputs(paths, root / "measurements.json")
        payload = harness2_summaries_to_sequence_benchmark(
            rows,
            benchmark_id="fixture-demo",
            benchmark="Synthetic Harness² repository maintenance",
            model="offline-synthetic-model",
            baseline="agg",
            candidate="seq",
        )
        report = evaluate_sequential_harness_benchmark(payload, bootstrap_draws=100)
        self.assertEqual(report["counts"]["repository_clusters"], 2)
        self.assertEqual(report["counts"]["tasks_per_sequence"], 2)

    def test_unseeded_native_summaries_keep_null_lineage_and_import(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths: list[Path] = []
            for repository, task in (
                ("repo-a", "inspect"),
                ("repo-a", "change"),
                ("repo-b", "inspect"),
                ("repo-b", "change"),
            ):
                path = root / f"{repository}-{task}.json"
                summary_record = native_summary(task, seed=None)
                summary_record["domain"] = repository
                path.write_text(json.dumps(summary_record), encoding="utf-8")
                paths.append(path)

            manifest = harness2_manifest_template(paths)
            manifest["experiment"].update(
                {
                    "benchmark": "Synthetic Harness² tasks",
                    "model": "offline-model-label",
                    "executor": "offline-demo",
                    "subset": "synthetic",
                    "tag": "unseeded",
                }
            )
            for index, record in enumerate(manifest["records"]):
                record["repository_id"] = "repo-a" if index < 2 else "repo-b"
                record["task_fingerprint"] = (
                    f"sha256:{'inspect' if index % 2 == 0 else 'change'}"
                )
                record["measurements"] = {
                    "agg": native_measurement(
                        True, f"artifact://unseeded/{index}/agg.json"
                    ),
                    "seq": native_measurement(
                        True, f"artifact://unseeded/{index}/seq.json"
                    ),
                }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            rows = load_harness2_native_inputs(paths, manifest_path)
            payload = harness2_summaries_to_sequence_benchmark(
                rows,
                benchmark_id="unseeded-demo",
                benchmark="Synthetic Harness² tasks",
                model="offline-model-label",
                baseline="agg",
                candidate="seq",
            )
            self.assertEqual(
                {sequence["seed"] for sequence in payload["sequences"]},
                {"unseeded"},
            )
            self.assertTrue(
                all(row["seed"] is None for row in payload["source"]["lineage"])
            )
            report = evaluate_sequential_harness_benchmark(payload, bootstrap_draws=100)
            self.assertEqual(report["counts"]["repository_clusters"], 2)

    def test_native_summary_template_and_manifest_import_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths: list[Path] = []
            for repository, task in (
                ("repo-a", "inspect"),
                ("repo-a", "change"),
                ("repo-b", "inspect"),
                ("repo-b", "change"),
            ):
                path = root / f"{repository}-{task}.json"
                summary_record = native_summary(task)
                summary_record["domain"] = repository
                path.write_text(json.dumps(summary_record), encoding="utf-8")
                paths.append(path)

            template_path = root / "measurement-template.json"
            self.assertEqual(
                main(
                    [
                        "harness2-manifest-template",
                        *map(str, paths),
                        "--json-out",
                        str(template_path),
                    ]
                ),
                0,
            )
            manifest = json.loads(template_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["experiment"]["k"], 1)
            self.assertEqual(
                manifest["records"][0]["measurements"]["agg"]["run_label"], "final1"
            )
            manifest["experiment"].update(
                {
                    "benchmark": "Synthetic Harness² tasks",
                    "model": "offline-model-label",
                    "executor": "offline-demo",
                    "subset": "synthetic",
                    "tag": "test",
                }
            )
            for index, record in enumerate(manifest["records"]):
                repository = "repo-a" if index < 2 else "repo-b"
                task = "inspect" if index % 2 == 0 else "change"
                record["repository_id"] = repository
                record["task_fingerprint"] = f"sha256:{task}"
                record["measurements"] = {
                    "agg": native_measurement(
                        True, f"artifact://synthetic/{index}/agg.json"
                    ),
                    "seq": native_measurement(
                        index != 1,
                        f"artifact://synthetic/{index}/seq.json",
                    ),
                }
            manifest_path = root / "measurement-manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            output_path = root / "benchmark.json"
            self.assertEqual(
                main(
                    [
                        "harness-import-harness2",
                        *map(str, paths),
                        "--manifest",
                        str(manifest_path),
                        "--id",
                        "native-demo",
                        "--benchmark",
                        "Synthetic Harness² tasks",
                        "--model",
                        "offline-model-label",
                        "--baseline",
                        "agg",
                        "--candidate",
                        "seq",
                        "--json-out",
                        str(output_path),
                    ]
                ),
                0,
            )
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(
                payload["sequences"][0]["tasks"][0]["agg"]["success"], True
            )
            self.assertEqual(
                payload["sequences"][0]["tasks"][0]["seq"]["success"], True
            )
            self.assertNotIn("private trace detail", json.dumps(payload))
            self.assertEqual(
                payload["source"]["lineage"][0]["modes"]["agg"]["chosen_label"],
                payload["source"]["lineage"][0]["modes"]["seq"]["chosen_label"],
            )

    def test_native_manifest_digest_mismatch_and_partial_run_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "summary.json"
            path.write_text(json.dumps(native_summary("inspect")), encoding="utf-8")
            manifest = harness2_manifest_template([path])
            manifest["records"][0]["summary_sha256"] = "0" * 64
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "does not match"):
                load_harness2_native_inputs([path], manifest_path)

            partial = native_summary("inspect")
            partial["status"] = "partial"
            path.write_text(json.dumps(partial), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "status must be 'ok'"):
                harness2_manifest_template([path])

    def test_identical_native_summary_bytes_can_map_to_distinct_repositories(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "repo-a-summary.json"
            second = root / "repo-b-summary.json"
            raw = json.dumps(native_summary("inspect"))
            first.write_text(raw, encoding="utf-8")
            second.write_text(raw, encoding="utf-8")
            manifest = harness2_manifest_template([first, second])
            self.assertEqual(
                manifest["records"][0]["summary_sha256"],
                manifest["records"][1]["summary_sha256"],
            )
            for index, record in enumerate(manifest["records"]):
                record["repository_id"] = f"repo-{index}"
                record["task_fingerprint"] = "sha256:inspect"
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            rows = load_harness2_native_inputs([first, second], manifest_path)
            self.assertEqual(
                [row["repository_id"] for row in rows], ["repo-0", "repo-1"]
            )

    def test_preserves_selected_run_lineage_and_adds_warning(self) -> None:
        result = convert(valid_rows())
        self.assertEqual(result["sequences"][0]["tasks"][1]["seq"]["success"], False)
        self.assertEqual(
            result["source"]["lineage"][0]["modes"]["seq"]["chosen_label"], "c1"
        )
        self.assertIn(
            "do not prove task correctness", result["source"]["evidence_warning"]
        )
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
        self.assertEqual(
            result["source"]["lineage"][0]["modes"]["agg"]["fell_back"], ["INV"]
        )

    def test_rejects_malformed_stage_metadata_and_fallback_mismatch(self) -> None:
        malformed_stage = summary("inspect")
        malformed_stage["modes"]["seq"]["stages"] = [{"label": "bad stage"}]
        mismatched_fallback = summary("inspect")
        mismatched_fallback["modes"]["seq"]["stages"] = [
            {"label": "DOM", "fell_back": True}
        ]
        mismatched_fallback["modes"]["seq"]["fell_back"] = []
        for row in (malformed_stage, mismatched_fallback):
            with self.subTest(row=row), self.assertRaises(InputError):
                convert([row, summary("change"), *valid_rows()[2:]])

    def test_rejects_partial_or_unpaired_mode_data(self) -> None:
        partial = summary("inspect")
        partial["status"] = "partial"
        missing = summary("change")
        del missing["selections"]["seq"]
        for rows in (
            [partial, summary("change"), *valid_rows()[2:]],
            [summary("inspect"), missing, *valid_rows()[2:]],
        ):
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
        for rows in (
            [no_measure, summary("change"), *valid_rows()[2:]],
            [summary("same"), summary("same"), *valid_rows()[2:]],
        ):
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
            [
                summary("inspect"),
                summary("change"),
                mismatched_task,
                summary("change", "repo-b"),
            ],
            [summary("inspect"), no_evidence, *valid_rows()[2:]],
        ):
            with self.subTest(rows=rows), self.assertRaises(InputError):
                convert(list(rows))

    def test_rejects_private_verifier_and_unsafe_artifact_references(self) -> None:
        invalid_values = (
            ("verifier", "reviewer@example.com"),
            ("reference", "artifact://user:secret@checks/run/result.json"),
            ("reference", "artifact://checks/run/result.json?token=secret"),
            ("reference", "artifact://checks/run/result.json#private"),
            ("reference", "artifact://[broken/run/result.json"),
        )
        for field, value in invalid_values:
            rows = valid_rows()
            target = rows[0]["measurements"]["agg1"]["evidence"]
            target[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(InputError):
                convert(rows)

    def test_native_manifest_rejects_measurement_modes_that_do_not_match(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "summary.json"
            path.write_text(json.dumps(native_summary("inspect")), encoding="utf-8")
            manifest = harness2_manifest_template([path])
            manifest["records"][0]["measurements"].pop("seq")
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "measurement modes must match"):
                load_harness2_native_inputs([path], manifest_path)

    def test_manifest_template_rejects_duplicate_summary_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(json.dumps(native_summary("inspect")), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate path"):
                harness2_manifest_template([path, path])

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
                "--id",
                "demo",
                "--benchmark",
                "Synthetic Harness² tasks",
                "--model",
                "offline-model-label",
                "--baseline",
                "agg",
                "--candidate",
                "seq",
                "--json-out",
                str(root / "import.json"),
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
