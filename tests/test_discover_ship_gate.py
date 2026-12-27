"""Discover import → ship gate compose (TraceBench CLI + portfolio sketches)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.discover_ship_receipt import grade_relai_discover_for_ship

ROOT = Path(__file__).resolve().parents[1]
SKILL_FAIL = ROOT / "examples" / "skillevaluator" / "summary-sketch.json"
AUTOFA_KGA = ROOT / "examples" / "autofa" / "kga-skillevaluator-tier1-sketch.json"
CHARTSCOPE_ABSTAIN = ROOT / "examples" / "abstain" / "chartscope-gemma-sketch.json"
FEED_HEALTH_RELAI = ROOT / "examples" / "feed-health" / "sketch-relai-audit.json"
DSAL = ROOT.parent / "ds-decision-agents"
DSAL_RECEIPT_MODULE = DSAL / "src" / "dsal" / "relai_discover_ship_receipt.py"


class DiscoverShipGateTests(unittest.TestCase):
    def test_context_mode_help_builds_parser(self) -> None:
        with self.assertRaises(SystemExit) as error:
            main(["context-mode-report", "--help"])
        self.assertEqual(error.exception.code, 0)

    def test_skillevaluator_fail_import_holds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            discover = Path(tmp) / "discover.json"
            self.assertEqual(
                main(
                    [
                        "skillevaluator-discover-import",
                        str(SKILL_FAIL),
                        "--json-out",
                        str(discover),
                    ]
                ),
                0,
            )
            audit = json.loads(discover.read_text(encoding="utf-8"))
            receipt = grade_relai_discover_for_ship(audit)
            self.assertEqual(receipt.decision, "hold")
            self.assertEqual(
                main(["discover-ship-gate", str(discover)]),
                1,
            )

    def test_feed_health_relai_sketch_holds(self) -> None:
        if not FEED_HEALTH_RELAI.is_file():
            self.skipTest("feed-health sketch not checked in")
        receipt = grade_relai_discover_for_ship(
            json.loads(FEED_HEALTH_RELAI.read_text(encoding="utf-8"))
        )
        self.assertEqual(receipt.decision, "hold")

    def test_chartscope_abstain_sketch_holds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            discover = Path(tmp) / "discover.json"
            self.assertEqual(
                main(
                    [
                        "abstain-discover-import",
                        str(CHARTSCOPE_ABSTAIN),
                        "--json-out",
                        str(discover),
                    ]
                ),
                0,
            )
            receipt = grade_relai_discover_for_ship(json.loads(discover.read_text()))
            self.assertEqual(receipt.decision, "hold")

    def test_autofa_kga_sketch_abstain_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            discover = Path(tmp) / "discover.json"
            self.assertEqual(
                main(
                    [
                        "autofa-discover-import",
                        str(AUTOFA_KGA),
                        "--json-out",
                        str(discover),
                    ]
                ),
                0,
            )
            receipt = grade_relai_discover_for_ship(json.loads(discover.read_text()))
            self.assertEqual(receipt.decision, "abstain_review")

    def test_tier1_pass_portable_ships(self) -> None:
        portable = {
            "schema_version": 1,
            "run_id": "ship-gate-pass",
            "evaluator_version": "1.5.0",
            "summary": {"total_skills": 1, "successful_skills": 1, "failed_skills": 0},
            "skill_results": [{"skill_id": "sql", "success": True, "tier": 1}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "portable.json"
            discover = Path(tmp) / "discover.json"
            path.write_text(json.dumps(portable), encoding="utf-8")
            self.assertEqual(
                main(
                    [
                        "skillevaluator-discover-import",
                        str(path),
                        "--json-out",
                        str(discover),
                    ]
                ),
                0,
            )
            self.assertEqual(main(["discover-ship-gate", str(discover)]), 0)

    @unittest.skipUnless(
        DSAL_RECEIPT_MODULE.is_file(), "ds-decision-agents receipt module"
    )
    def test_parity_with_ds_decision_module(self) -> None:
        import importlib.util
        import sys

        spec = importlib.util.spec_from_file_location(
            "dsal_relai",
            DSAL_RECEIPT_MODULE,
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["dsal_relai"] = mod
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as tmp:
            discover = Path(tmp) / "discover.json"
            main(
                [
                    "skillevaluator-discover-import",
                    str(SKILL_FAIL),
                    "--json-out",
                    str(discover),
                ]
            )
            audit = json.loads(discover.read_text(encoding="utf-8"))
            tb = grade_relai_discover_for_ship(audit)
            ds = mod.grade_relai_discover_for_ship(audit)
            self.assertEqual(tb.decision, ds.decision)
            self.assertEqual(tb.passed, ds.passed)


if __name__ == "__main__":
    unittest.main()
