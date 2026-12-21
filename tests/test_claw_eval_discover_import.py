from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.claw_eval_discover_import import relai_audit_from_claw_eval_summary

SKETCH = Path(__file__).parents[1] / "examples" / "claw-eval" / "pass3-summary-sketch.json"


class ClawEvalDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_pass3_misses(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_claw_eval_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "claw-eval-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.claw-eval-discover-import")


if __name__ == "__main__":
    unittest.main()