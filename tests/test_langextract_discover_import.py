from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.discover_ship_receipt import grade_relai_discover_for_ship
from tracebench.langextract_discover_import import relai_audit_from_langextract_run_summary

SKETCH = Path(__file__).parents[1] / "examples" / "langextract" / "run-summary-sketch.json"


class LangextractDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_bad_chunks(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_langextract_run_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        self.assertIn("langextract-chunk:clinical-entities-v1", audit["findings"][0]["pattern"])

    def test_discover_ship_gate_holds(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_langextract_run_summary(raw)
        receipt = grade_relai_discover_for_ship(audit)
        self.assertEqual(receipt.decision, "hold")

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "langextract-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.langextract-discover-import")


if __name__ == "__main__":
    unittest.main()