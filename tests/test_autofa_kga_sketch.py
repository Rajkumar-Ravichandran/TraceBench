"""Pinned KGA-produced AutoFA export imports cleanly."""

from __future__ import annotations

import unittest
from pathlib import Path

from tracebench.autofa_discover_import import (
    load_autofa_discover_export,
    relai_audit_from_autofa_discover,
)
from tracebench.cli import main

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "autofa" / "kga-skillevaluator-tier1-sketch.json"


class AutofaKgaSketchTests(unittest.TestCase):
    def test_load_and_audit(self):
        import json

        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        loaded = load_autofa_discover_export(raw)
        self.assertEqual(loaded["export_id"], "kga-skillevaluator-tier1-sketch")
        audit = relai_audit_from_autofa_discover(raw)
        self.assertEqual(len(audit["findings"]), 1)
        self.assertIn("kg-resolver", audit["findings"][0]["id"])

    def test_cli_import(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "discover.json"
            code = main(
                ["autofa-discover-import", str(SKETCH), "--json-out", str(out)]
            )
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()