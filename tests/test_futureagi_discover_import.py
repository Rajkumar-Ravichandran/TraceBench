"""Future AGI simulation rollup validation and privacy checks."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.futureagi_discover_import import (
    load_futureagi_portable_summary,
    relai_audit_from_futureagi_summary,
)

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "futureagi" / "hold-sketch.json"


class FutureAGIDiscoverImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = json.loads(SKETCH.read_text(encoding="utf-8"))

    def test_hold_sketch_derives_gate_and_scenario_findings(self) -> None:
        loaded = load_futureagi_portable_summary(self.report)
        audit = relai_audit_from_futureagi_summary(self.report)

        self.assertEqual(loaded["summary"]["scenarios_fulfilled"], 1)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        self.assertEqual(audit["findings"][0]["pattern"], "futureagi:goal_shortfall")
        self.assertEqual(audit["findings"][1]["pattern"], "futureagi:persona_dropout")

    def test_free_text_and_labels_do_not_enter_the_audit(self) -> None:
        payload = json.dumps(relai_audit_from_futureagi_summary(self.report))

        self.assertNotIn("Angry chargeback", payload)
        self.assertNotIn("Voice persona", payload)
        self.assertNotIn("support-bot-persona-sketch", payload)
        self.assertNotIn("ecommerce-agent-sketch", payload)
        self.assertNotIn("refund-happy-path", payload)
        self.assertRegex(relai_audit_from_futureagi_summary(self.report)["benchmark_id"], r"^futureagi:[0-9a-f]{16}$")

    def test_summary_counts_must_match_scenario_rows(self) -> None:
        report = copy.deepcopy(self.report)
        report["summary"]["scenarios_fulfilled"] = 3

        with self.assertRaisesRegex(InputError, "scenarios_fulfilled does not match"):
            load_futureagi_portable_summary(report)

    def test_gate_must_match_derived_outcome(self) -> None:
        report = copy.deepcopy(self.report)
        report["summary"]["gate_verdict"] = "pass"

        with self.assertRaisesRegex(InputError, "gate_verdict does not match"):
            load_futureagi_portable_summary(report)

    def test_passed_scenario_cannot_include_failure_fields(self) -> None:
        report = copy.deepcopy(self.report)
        report["scenario_results"][0]["failure_summary"] = "private detail"

        with self.assertRaisesRegex(InputError, "passed scenarios must not include gap fields"):
            load_futureagi_portable_summary(report)

    def test_failed_scenario_needs_consistent_gap_and_failure_evidence(self) -> None:
        report = copy.deepcopy(self.report)
        report["scenario_results"][1]["gap_verdict"] = "unknown"

        with self.assertRaisesRegex(InputError, "supported failed-scenario label"):
            load_futureagi_portable_summary(report)

        report["scenario_results"][1]["gap_verdict"] = "goal_shortfall"
        report["scenario_results"][1]["goals_passed"] = 3
        report["scenario_results"][1]["passed"] = False
        with self.assertRaisesRegex(InputError, "passed must match"):
            load_futureagi_portable_summary(report)

    def test_duplicate_scenario_ids_are_rejected(self) -> None:
        report = copy.deepcopy(self.report)
        report["scenario_results"][1]["scenario_id"] = report["scenario_results"][0]["scenario_id"]

        with self.assertRaisesRegex(InputError, "scenario_id .* duplicated"):
            load_futureagi_portable_summary(report)

    def test_cli_writes_relai_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main(["futureagi-discover-import", str(SKETCH), "--json-out", str(out)]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.futureagi-discover-import")
            self.assertEqual(payload["gate_status"], "fail")


if __name__ == "__main__":
    unittest.main()
