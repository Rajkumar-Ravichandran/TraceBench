"""llama-cpp-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.llama_cpp_discover_import import relai_audit_from_llama_cpp_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "llama-cpp" / "hold-sketch.json"


class LlamaCppDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_llama_cpp_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("llama_cpp:ctx_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("llama_cpp:batch_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("llama_cpp:thermal_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()