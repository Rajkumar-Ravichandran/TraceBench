from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.skillevaluator_discover_import import (
    relai_audit_from_skillevaluator_summary,
)

SKETCH = Path(__file__).parents[1] / "examples" / "skillevaluator" / "summary-sketch.json"


class SkillevaluatorDiscoverImportTests(unittest.TestCase):
    def test_relai_fails_on_failed_skills(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_skillevaluator_summary(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)

    def test_free_text_failure_reason_is_not_copied_to_audit(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        raw["skill_results"][1]["failure_reason"] = "private marker CUSTOMER-SECRET-DO-NOT-EXPORT"
        audit = relai_audit_from_skillevaluator_summary(raw)
        rendered = json.dumps(audit)
        self.assertNotIn("CUSTOMER-SECRET-DO-NOT-EXPORT", rendered)
        self.assertIn("harness.description_budget", rendered)
        self.assertIn("SkillEvaluator gate did not pass", rendered)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "skillevaluator-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.skillevaluator-discover-import")


if __name__ == "__main__":
    unittest.main()
