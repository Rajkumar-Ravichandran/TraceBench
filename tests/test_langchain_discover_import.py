"""langchain-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.langchain_discover_import import relai_audit_from_langchain_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "langchain" / "hold-sketch.json"


class LangchainDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_emits_runnable_step_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_langchain_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("langchain:step_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("langchain:tool_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("langchain:latency_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()