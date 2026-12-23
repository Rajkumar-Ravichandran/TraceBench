from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.bloom_rollout_discover_import import relai_audit_from_bloom_run_summary
from tracebench.discover_ship_receipt import grade_relai_discover_for_ship

SKETCH = Path(__file__).parents[1] / "examples" / "bloom" / "run-summary-sketch.json"


class BloomRolloutDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_elicited_rollouts(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_bloom_run_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)

    def test_discover_ship_gate_holds(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        receipt = grade_relai_discover_for_ship(relai_audit_from_bloom_run_summary(raw))
        self.assertEqual(receipt.decision, "hold")

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "bloom-rollout-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.bloom-rollout-discover-import")


if __name__ == "__main__":
    unittest.main()