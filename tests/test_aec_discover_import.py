from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.aec_discover_import import relai_audit_from_aec_bundle
from tracebench.cli import main

SKETCH = Path(__file__).parents[1] / "examples" / "agent-eval-contract" / "hold-sketch.json"


class AecDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_verification_gap(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_aec_bundle(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertGreaterEqual(len(audit["findings"]), 1)
        self.assertIn("verification_gap", audit["findings"][0]["pattern"])

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "aec-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.aec-discover-import")