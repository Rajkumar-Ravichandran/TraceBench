"""Privacy-safe Agent Learning Kit run.v1 audit tests."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tracebench.agent_learning_run_import import audit_agent_learning_run
from tracebench.cli import main
from tracebench.errors import InputError

ROOT = Path(__file__).resolve().parents[1]
TASK_EXAMPLE = ROOT / "examples" / "agent-learning" / "run-v1.json"
LIVE_EXAMPLE = ROOT / "examples" / "agent-learning" / "live-run-v1.json"
MANIFEST_EXAMPLE = ROOT / "examples" / "agent-learning" / "manifest-run-v1.json"
PRIVATE_SENTINELS = (
    "SYNTHETIC_PRIVATE_MESSAGE_MUST_NOT_APPEAR_IN_AUDIT",
    "SYNTHETIC_FAILURE_DETAIL_MUST_NOT_APPEAR_IN_AUDIT",
    "SYNTHETIC_FINDING_MUST_NOT_APPEAR_IN_AUDIT",
    "SYNTHETIC_DETAIL_MUST_NOT_APPEAR_IN_AUDIT",
    "SYNTHETIC_LIVE_FINDING_MUST_NOT_APPEAR_IN_AUDIT",
)


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


class AgentLearningRunImportTests(unittest.TestCase):
    def test_task_run_reports_aggregate_counts_and_omits_content(self) -> None:
        audit = audit_agent_learning_run(_read(TASK_EXAMPLE))
        encoded = json.dumps(audit, sort_keys=True)

        self.assertEqual(audit["run_profile"], "simulation")
        self.assertEqual(audit["run_status"], "failed")
        self.assertEqual(audit["case_count"], 2)
        self.assertEqual(audit["passed_case_count"], 1)
        self.assertEqual(audit["failed_case_count"], 1)
        self.assertTrue(audit["summary_counts_consistent"])
        self.assertFalse(audit["execution_passed"])
        self.assertEqual(
            audit["quality_assessment"], "not_independently_evaluated_by_tracebench"
        )
        for sentinel in PRIVATE_SENTINELS:
            self.assertNotIn(sentinel, encoded)
        self.assertNotIn("synthetic-case-policy-bypass", encoded)

    def test_live_lane_reports_repeat_and_quarantine_counts_without_details(
        self,
    ) -> None:
        audit = audit_agent_learning_run(_read(LIVE_EXAMPLE))
        encoded = json.dumps(audit, sort_keys=True)

        self.assertEqual(audit["run_profile"], "live_lane")
        self.assertEqual(audit["run_status"], "unstable")
        self.assertEqual(audit["repeat_count"], 3)
        self.assertEqual(audit["completed_repeat_count"], 3)
        self.assertEqual(audit["passed_repeat_count"], 1)
        self.assertEqual(audit["failed_repeat_count"], 1)
        self.assertEqual(audit["unknown_repeat_count"], 1)
        self.assertEqual(audit["quarantined_repeat_count"], 1)
        self.assertTrue(audit["summary_counts_consistent"])
        self.assertFalse(audit["execution_passed"])
        for sentinel in PRIVATE_SENTINELS:
            self.assertNotIn(sentinel, encoded)

    def test_manifest_run_accepts_producer_metadata_status_without_pass_fields(
        self,
    ) -> None:
        audit = audit_agent_learning_run(_read(MANIFEST_EXAMPLE))

        self.assertEqual(audit["case_count"], 2)
        self.assertEqual(audit["passed_case_count"], 2)
        self.assertEqual(audit["unknown_case_count"], 0)
        self.assertTrue(audit["summary_counts_consistent"])
        self.assertTrue(audit["status_consistent"])
        self.assertTrue(audit["execution_passed"])
        self.assertIsNone(audit["exit_code"])

    def test_manifest_exit_code_is_optional_but_checked_when_present(self) -> None:
        artifact = _read(MANIFEST_EXAMPLE)
        artifact["exit_code"] = 1

        audit = audit_agent_learning_run(artifact)

        self.assertFalse(audit["status_consistent"])
        self.assertFalse(audit["execution_passed"])

        artifact["exit_code"] = "SYNTHETIC_PRIVATE_EXIT_CODE"
        with self.assertRaisesRegex(InputError, "exit_code must be") as error:
            audit_agent_learning_run(artifact)
        self.assertNotIn("SYNTHETIC_PRIVATE_EXIT_CODE", str(error.exception))

    def test_manifest_unknown_case_is_counted_without_disclosing_status(self) -> None:
        artifact = _read(MANIFEST_EXAMPLE)
        artifact["report"]["results"][0]["metadata"].pop("status")

        audit = audit_agent_learning_run(artifact)
        encoded = json.dumps(audit)

        self.assertEqual(audit["unknown_case_count"], 1)
        self.assertTrue(audit["execution_passed"])
        self.assertNotIn("SYNTHETIC_PRIVATE_STATUS", encoded)

    def test_unrecognized_case_status_counts_as_failure_without_disclosure(
        self,
    ) -> None:
        artifact = _read(MANIFEST_EXAMPLE)
        artifact["report"]["results"][0]["metadata"]["status"] = (
            "SYNTHETIC_PRIVATE_STATUS"
        )

        audit = audit_agent_learning_run(artifact)
        encoded = json.dumps(audit)

        self.assertEqual(audit["failed_case_count"], 1)
        self.assertFalse(audit["execution_passed"])
        self.assertNotIn("SYNTHETIC_PRIVATE_STATUS", encoded)

    def test_manifest_rejects_unrecognized_run_status_without_echoing_it(self) -> None:
        artifact = _read(MANIFEST_EXAMPLE)
        artifact["status"] = "SYNTHETIC_PRIVATE_STATUS"

        with self.assertRaisesRegex(InputError, "status is not supported") as error:
            audit_agent_learning_run(artifact)

        self.assertNotIn("SYNTHETIC_PRIVATE_STATUS", str(error.exception))

    def test_manifest_detects_evaluation_disagreement(self) -> None:
        artifact = _read(MANIFEST_EXAMPLE)
        artifact["evaluation"]["passed"] = False

        with self.assertRaisesRegex(InputError, "pass values do not match"):
            audit_agent_learning_run(artifact)

    def test_rejects_wrong_kind_and_malformed_case_verdict(self) -> None:
        artifact = _read(TASK_EXAMPLE)
        artifact["kind"] = "agent-learning.eval.v1"
        with self.assertRaisesRegex(InputError, "kind"):
            audit_agent_learning_run(artifact)

        artifact = _read(TASK_EXAMPLE)
        artifact["report"]["results"][0]["passed"] = "true"
        with self.assertRaisesRegex(InputError, "must be a boolean"):
            audit_agent_learning_run(artifact)

    def test_detects_inconsistent_declared_counts_without_claiming_pass(self) -> None:
        artifact = _read(TASK_EXAMPLE)
        artifact["status"] = "passed"
        artifact["exit_code"] = 0
        artifact["summary"]["failed_count"] = 0
        artifact["summary"]["passed_count"] = 2

        audit = audit_agent_learning_run(artifact)

        self.assertFalse(audit["summary_counts_consistent"])
        self.assertFalse(audit["execution_passed"])

    def test_empty_simulation_run_does_not_pass_the_gate(self) -> None:
        artifact = _read(TASK_EXAMPLE)
        artifact["status"] = "passed"
        artifact["exit_code"] = 0
        artifact["summary"].update(
            {"case_count": 0, "passed_count": 0, "failed_count": 0}
        )
        artifact["report"]["results"] = []

        audit = audit_agent_learning_run(artifact)

        self.assertTrue(audit["summary_counts_consistent"])
        self.assertFalse(audit["execution_passed"])

    def test_rejects_live_lane_summary_disagreement_and_repeat_shape(self) -> None:
        artifact = _read(LIVE_EXAMPLE)
        artifact["summary"]["verdict"] = "pass"
        with self.assertRaisesRegex(InputError, "verdict values must match"):
            audit_agent_learning_run(artifact)

        artifact = _read(LIVE_EXAMPLE)
        artifact["live_lane"]["per_repeat"][0]["quarantined"] = 1
        with self.assertRaisesRegex(InputError, "must be a boolean"):
            audit_agent_learning_run(artifact)

    def test_live_lane_pass_requires_scored_repeat_evidence(self) -> None:
        artifact = _read(LIVE_EXAMPLE)
        artifact["live_lane"].update(
            {
                "verdict": "pass",
                "repeats": 1,
                "repeats_completed": 1,
                "quarantined_repeats": 1,
                "per_repeat": [{"passed": None, "quarantined": True}],
            }
        )
        artifact["summary"].update(
            {
                "verdict": "pass",
                "repeats": 1,
                "repeats_completed": 1,
                "quarantined_repeats": 1,
            }
        )

        audit = audit_agent_learning_run(artifact)

        self.assertFalse(audit["status_consistent"])
        self.assertFalse(audit["execution_passed"])

    def test_require_pass_cli_writes_private_safe_report_and_fails_on_regression(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "audit.json"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(
                    [
                        "agent-learning-run-import",
                        str(TASK_EXAMPLE),
                        "--json-out",
                        str(output),
                        "--require-pass",
                    ]
                )

            self.assertEqual(code, 1)
            self.assertTrue(output.is_file())
            report = output.read_text(encoding="utf-8")
            for sentinel in PRIVATE_SENTINELS:
                self.assertNotIn(sentinel, report)
            self.assertIn('"execution_passed": false', report)

    def test_require_pass_cli_accepts_consistent_passing_run(self) -> None:
        artifact = _read(TASK_EXAMPLE)
        passing = copy.deepcopy(artifact)
        passing["status"] = "passed"
        passing["exit_code"] = 0
        passing["summary"].update({"score": 1.0, "passed_count": 2, "failed_count": 0})
        passing["report"]["results"][1]["passed"] = True
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "passing-run.json"
            output_path = Path(directory) / "audit.json"
            input_path.write_text(json.dumps(passing), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = main(
                    [
                        "agent-learning-run-import",
                        str(input_path),
                        "--json-out",
                        str(output_path),
                        "--require-pass",
                    ]
                )
            result = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertTrue(result["execution_passed"])


if __name__ == "__main__":
    unittest.main()
