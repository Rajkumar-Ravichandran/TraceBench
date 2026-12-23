from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.hindsight_session_discover_import import relai_audit_from_hindsight_session_summary

SKETCH = Path(__file__).parents[1] / "examples" / "hindsight-session" / "hold-sketch.json"


class HindsightSessionDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_outdated_thought(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_hindsight_session_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 1)
        self.assertIn("outdated", audit["findings"][0]["pattern"])

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "hindsight-session-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.hindsight-session-discover-import")