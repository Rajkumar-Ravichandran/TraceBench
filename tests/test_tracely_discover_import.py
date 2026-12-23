from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.tracely_discover_import import relai_audit_from_tracely_gate

SKETCH = Path(__file__).parents[1] / "examples" / "tracely" / "gate-run-sketch.json"


class TracelyDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_regression_case(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_tracely_gate(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertGreaterEqual(len(audit["findings"]), 1)
        self.assertTrue(any("promoted_regression" in f["pattern"] for f in audit["findings"]))

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "tracely-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.tracely-discover-import")


if __name__ == "__main__":
    unittest.main()