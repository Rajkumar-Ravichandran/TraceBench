from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.agent_skills_eval_discover_import import (
    load_agent_skills_eval_portable_report,
    relai_audit_from_agent_skills_eval_report,
)
from tracebench.cli import main
from tracebench.errors import InputError

SKETCH = Path(__file__).parents[1] / "examples" / "agent-skills-eval" / "report-sketch.json"


class AgentSkillsEvalDiscoverImportTests(unittest.TestCase):
    def test_relai_fail_on_with_skill_and_negative_delta(self) -> None:
        raw = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_agent_skills_eval_report(raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertGreaterEqual(len(audit["findings"]), 1)

    def test_rejects_non_finite_and_impossible_pass_rate_deltas(self) -> None:
        for delta in (float("nan"), float("inf"), float("-inf"), -1.01, 1.01, 10**400):
            with self.subTest(delta=delta):
                raw = json.loads(SKETCH.read_text(encoding="utf-8"))
                raw["summary"]["delta_pass_rate"] = delta
                with self.assertRaises(InputError):
                    load_agent_skills_eval_portable_report(raw)

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            self.assertEqual(
                main([
                    "agent-skills-eval-discover-import",
                    str(SKETCH),
                    "--json-out",
                    str(out),
                ]),
                0,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(
                payload["producer"],
                "tracebench.agent-skills-eval-discover-import",
            )


if __name__ == "__main__":
    unittest.main()
