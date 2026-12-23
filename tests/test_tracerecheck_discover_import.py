from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.tracerecheck_discover_import import relai_audit_from_tracerecheck_recheck

SKETCH = Path(__file__).parents[1] / "examples" / "tracerecheck" / "recheck-sketch.json"


class TracerecheckDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_version_mismatch(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_tracerecheck_recheck(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 1)
        self.assertIn("release-claim", audit["findings"][0]["pattern"])

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "tracerecheck-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.tracerecheck-discover-import")