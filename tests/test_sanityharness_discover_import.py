from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.sanityharness_discover_import import relai_audit_from_sanityharness_summary

SKETCH = Path(__file__).parents[1] / "examples" / "sanityharness" / "summary-sketch.json"


class SanityHarnessDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_failed_tasks(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_sanityharness_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertTrue(any("integrity_violation" in p for p in patterns))

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "sanityharness-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.sanityharness-discover-import")


if __name__ == "__main__":
    unittest.main()