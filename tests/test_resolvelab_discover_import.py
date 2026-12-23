from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.resolvelab_discover_import import relai_audit_from_resolvelab_summary

SKETCH = Path(__file__).parents[1] / "examples" / "resolvelab" / "episode-summary-sketch.json"


class ResolveLabDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_failed_episodes(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_resolvelab_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertTrue(any("false_success" in p for p in patterns))

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "resolvelab-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.resolvelab-discover-import")


if __name__ == "__main__":
    unittest.main()