"""seclaw-discover-import portable summary validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.seclaw_discover_import import relai_audit_from_seclaw_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "seclaw" / "hold-sketch.json"


class SeclawDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_subthreshold_tasks(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_seclaw_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)


if __name__ == "__main__":
    unittest.main()