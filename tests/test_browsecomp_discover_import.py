from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.browsecomp_discover_import import relai_audit_from_browsecomp_summary
from tracebench.cli import main

SKETCH = Path(__file__).parents[1] / "examples" / "browsecomp" / "summary-sketch.json"


class BrowsecompDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_failures_and_no_retrieval_false_success(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_browsecomp_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertIn("browsecomp-plus:task_fail", patterns)
        self.assertIn("browsecomp-plus:false_success_no_retrieval", patterns)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "browsecomp-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.browsecomp-discover-import")


if __name__ == "__main__":
    unittest.main()