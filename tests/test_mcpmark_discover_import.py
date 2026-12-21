from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.mcpmark_discover_import import (
    load_mcpmark_portable_report,
    relai_audit_from_mcpmark_report,
)

SKETCH = Path(__file__).parents[1] / "examples" / "mcpmark" / "report-sketch.json"


class McpmarkDiscoverImportTests(unittest.TestCase):
    def test_load_sketch(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        loaded = load_mcpmark_portable_report(raw)
        self.assertEqual(loaded["summary"]["total_tasks"], 4)

    def test_relai_fail_gate(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_mcpmark_report(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {item["pattern"] for item in audit["findings"]}
        self.assertIn("mcpmark-task:github", patterns)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            code = main(["mcpmark-discover-import", str(SKETCH), "--json-out", str(out)])
            self.assertEqual(code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.mcpmark-discover-import")


if __name__ == "__main__":
    unittest.main()