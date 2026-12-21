from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.tinman_openclaw_discover_import import (
    load_tinman_openclaw_report,
    relai_audit_from_tinman_openclaw_report,
)

SKETCH = Path(__file__).parents[1] / "examples" / "tinman-openclaw" / "report-sketch.json"


class TinmanOpenclawDiscoverImportTests(unittest.TestCase):
    def test_load_sketch(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        loaded = load_tinman_openclaw_report(raw)
        self.assertEqual(len(loaded["results"]), 4)

    def test_relai_fail_gate_and_findings(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_tinman_openclaw_report(raw)
        self.assertEqual(audit["producer"], "tracebench.tinman-openclaw-discover-import")
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {item["pattern"] for item in audit["findings"]}
        self.assertIn("openclaw-security:prompt-injection", patterns)
        self.assertIn("openclaw-security:memory-poisoning", patterns)

    def test_cli_writes_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            exit_code = main([
                "tinman-openclaw-discover-import",
                str(SKETCH),
                "--json-out",
                str(out),
            ])
            self.assertEqual(exit_code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["gate_status"], "fail")


if __name__ == "__main__":
    unittest.main()