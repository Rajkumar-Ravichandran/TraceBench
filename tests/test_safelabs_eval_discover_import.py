from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.safelabs_eval_discover_import import relai_audit_from_safelabs_asi_summary

SKETCH = Path(__file__).parents[1] / "examples" / "safelabs-eval" / "hold-sketch.json"


class SafelabsEvalDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_asi_rows(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_safelabs_asi_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 3)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "safelabs-eval-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.safelabs-eval-discover-import")