from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.evalview_discover_import import (
    load_evalview_portable_diff,
    relai_audit_from_evalview_diff,
)

SKETCH = Path(__file__).parents[1] / "examples" / "evalview" / "diff-sketch.json"


class EvalviewDiscoverImportTests(unittest.TestCase):
    def test_relai_fail_on_regression(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_evalview_diff(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main(["evalview-discover-import", str(SKETCH), "--json-out", str(out)]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.evalview-discover-import")


if __name__ == "__main__":
    unittest.main()