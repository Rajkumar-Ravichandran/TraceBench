from __future__ import annotations

import json
import os
import shutil
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tracebench.archive_benchmark import evaluate_archive_benchmark, render_archive_html
from tracebench.cli import main
from tracebench.errors import InputError


class ArchiveBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.inputs = self.root / "private-agent-session-logs"
        self.inputs.mkdir()
        (self.inputs / "customer-secret.jsonl").write_bytes(
            b'{"kind":"tool","value":"synthetic-private-canary"}\n' * 50
        )
        (self.inputs / "nested").mkdir()
        (self.inputs / "nested" / "second.log").write_bytes(b"repeated agent output\n" * 20)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_local_codecs_restore_all_files_and_omit_names_and_content(self) -> None:
        report = evaluate_archive_benchmark(self.inputs)

        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["input"]["file_count"], 2)
        self.assertEqual([item["codec"] for item in report["results"]], ["gzip-9", "xz-9"])
        self.assertTrue(all(item["round_trip_verified"] for item in report["results"]))
        self.assertTrue(all(item["source_unchanged"] for item in report["results"]))
        serialized = json.dumps(report)
        self.assertNotIn("customer-secret", serialized)
        self.assertNotIn("synthetic-private-canary", serialized)
        self.assertNotIn(str(self.inputs), serialized)

    def test_optional_ilogs_reports_amortized_model_storage(self) -> None:
        observed_devices = []

        def compress_file(source, archive, **kwargs):
            observed_devices.append(os.environ.get("ILOGS_DEVICE"))
            return shutil.copyfile(source, archive)

        fake_ilogs = types.SimpleNamespace(
            compress_file=compress_file,
            decompress_file=lambda archive, restored: shutil.copyfile(archive, restored),
        )
        with (
            patch.dict(os.environ, {"ILOGS_DEVICE": "mps"}),
            patch("tracebench.archive_benchmark.importlib.import_module", return_value=fake_ilogs),
        ):
            report = evaluate_archive_benchmark(
                self.inputs, include_ilogs=True, model_share_count=5, ilogs_device="cpu"
            )
            self.assertEqual(os.environ["ILOGS_DEVICE"], "mps")

        ilogs = report["results"][2]
        self.assertEqual(ilogs["codec"], "ilogs-default")
        self.assertEqual(ilogs["model_bytes"], 405_000_000)
        self.assertEqual(ilogs["model_allocation_bytes"], 81_000_000)
        self.assertIn("startup", report["model_assumption"]["timing_scope"])
        self.assertEqual(
            ilogs["total_storage_bytes"], ilogs["archive_bytes"] + 81_000_000
        )
        self.assertTrue(ilogs["round_trip_verified"])
        self.assertEqual(observed_devices, ["cpu", "cpu"])

    def test_failed_restore_does_not_pass_gate(self) -> None:
        from tracebench.archive_benchmark import (
            _compress_gzip,
            _file_fingerprint,
            _measure_codec,
        )

        def corrupt_decompress(archive: Path, restored: Path) -> None:
            restored.write_bytes(b"corrupt output")

        result = _measure_codec(
            [self.inputs / "customer-secret.jsonl"],
            expected_fingerprints=[_file_fingerprint(self.inputs / "customer-secret.jsonl")],
            label="fault-injected",
            compress=_compress_gzip,
            decompress=corrupt_decompress,
        )

        self.assertFalse(result["round_trip_verified"])

    def test_empty_directory_and_symlinks_are_rejected(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(InputError, "contains no regular files"):
            evaluate_archive_benchmark(empty)

        link = self.inputs / "linked.log"
        link.symlink_to(self.inputs / "customer-secret.jsonl")
        with self.assertRaisesRegex(InputError, "symbolic links"):
            evaluate_archive_benchmark(self.inputs)

    def test_output_cannot_be_written_inside_input_directory(self) -> None:
        report_path = self.inputs / "report.json"
        with patch("sys.argv", ["tracebench", "archive-benchmark", str(self.inputs), "--json-out", str(report_path)]):
            self.assertEqual(main(), 2)
        self.assertFalse(report_path.exists())

    def test_missing_ilogs_install_has_an_install_command(self) -> None:
        with patch(
            "tracebench.archive_benchmark.importlib.import_module",
            side_effect=ImportError("missing optional package"),
        ), self.assertRaisesRegex(InputError, "tracebench\\[compression\\]"):
            evaluate_archive_benchmark(self.inputs, include_ilogs=True)

    def test_html_report_escapes_codec_and_omits_file_names(self) -> None:
        report = evaluate_archive_benchmark(self.inputs)
        report["results"][0]["codec"] = "<script>bad()</script>"

        rendered = render_archive_html(report)

        self.assertIn("&lt;script&gt;bad()&lt;/script&gt;", rendered)
        self.assertNotIn("customer-secret", rendered)
        self.assertIn("scope=\"col\"", rendered)


if __name__ == "__main__":
    unittest.main()
