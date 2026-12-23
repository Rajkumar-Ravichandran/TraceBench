from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.discover_ship_receipt import grade_relai_discover_for_ship
from tracebench.inspect_eval_discover_import import relai_audit_from_inspect_run_summary

SKETCH = Path(__file__).parents[1] / "examples" / "inspect" / "run-summary-sketch.json"


class InspectEvalDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_failed_samples(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_inspect_run_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        self.assertIn("inspect-eval:inspect_evals/gaia:", audit["findings"][0]["pattern"])

    def test_discover_ship_gate_holds(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_inspect_run_summary(raw)
        receipt = grade_relai_discover_for_ship(audit)
        self.assertEqual(receipt.decision, "hold")

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "inspect-eval-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.inspect-eval-discover-import")


if __name__ == "__main__":
    unittest.main()