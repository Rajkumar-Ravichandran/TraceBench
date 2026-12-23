"""adr-detector-discover-import portable summary validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.adr_detector_discover_import import relai_audit_from_adr_detector_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "adr-detector" / "hold-sketch.json"


class AdrDetectorDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_detector_errors(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_adr_detector_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 3)


if __name__ == "__main__":
    unittest.main()