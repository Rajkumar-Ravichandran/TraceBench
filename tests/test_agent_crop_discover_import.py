from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.agent_crop_discover_import import relai_audit_from_agent_crop_events
from tracebench.cli import main

SKETCH = Path(__file__).parents[1] / "examples" / "agent-crop" / "events-sketch.jsonl"


class AgentCropDiscoverImportTests(unittest.TestCase):
    def test_relai_shape(self):
        text = SKETCH.read_text(encoding="utf-8")
        audit = relai_audit_from_agent_crop_events(text, export_id="agent-crop-sketch-v1")
        self.assertEqual(audit["producer"], "tracebench.agent-crop-discover-import")
        patterns = {item["pattern"] for item in audit["findings"]}
        self.assertIn("no-evidence", patterns)
        self.assertIn("tool_churn", patterns)

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            exit_code = main([
                "agent-crop-discover-import",
                str(SKETCH),
                "--export-id",
                "agent-crop-sketch-v1",
                "--json-out",
                str(out),
            ])
            self.assertEqual(exit_code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["findings"]), 2)


if __name__ == "__main__":
    unittest.main()