from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "acg" / "summary-sketch.json"


class AcgDiscoverImportTests(unittest.TestCase):
    def test_sketch_import_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main(["acg-discover-import", str(SKETCH), "--json-out", str(out)]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.acg-discover-import")
            self.assertEqual(payload["gate_status"], "pass")


if __name__ == "__main__":
    unittest.main()