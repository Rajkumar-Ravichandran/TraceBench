from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.autofa_discover_import import (
    load_autofa_discover_export,
    relai_audit_from_autofa_discover,
)
from tracebench.cli import main

SKETCH = Path(__file__).parents[1] / "examples" / "autofa" / "discover-sketch.json"


class AutofaDiscoverImportTests(unittest.TestCase):
    def test_load_sketch(self):
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        loaded = load_autofa_discover_export(raw)
        self.assertEqual(len(loaded["cards"]), 2)

    def test_relai_shape(self):
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_autofa_discover(raw)
        self.assertEqual(audit["producer"], "tracebench.autofa-discover-import")
        self.assertEqual(audit["gate_status"], "unknown")
        self.assertEqual(len(audit["findings"]), 2)
        self.assertEqual(audit["priority_shortlist"], ["tool-loop-without-check", "context-drop-metric"])

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            exit_code = main(["autofa-discover-import", str(SKETCH), "--json-out", str(out)])
            self.assertEqual(exit_code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["benchmark_id"], "autofa-discover-sketch-v1")


if __name__ == "__main__":
    unittest.main()