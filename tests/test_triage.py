from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.triage import render_triage_html, triage_comparisons


def _assertion(assertion_id: str, assertion_type: str, status: str, message: str) -> dict:
    return {
        "id": assertion_id,
        "type": assertion_type,
        "status": status,
        "message": message,
        "evidence": [{"user.email": "private@example.test", "text": "secret trace text"}],
    }


def _report(run: int = 1, suite_id: str = "demo-suite") -> dict:
    cases = [
        {"case_id": "private-case-a", "candidate": {"assertions": [
            _assertion("approval-before-send", "approval_before_tool", "fail", "private reason a"),
        ]}},
        {"case_id": "private-case-b", "candidate": {"assertions": [
            _assertion("approval-before-send", "approval_before_tool", "fail", "private reason b"),
        ]}},
        {"case_id": "private-case-c", "candidate": {"assertions": [
            _assertion("tool-succeeds", "no_tool_errors", "not_evaluable", "private reason c"),
        ]}},
    ]
    if run == 2:
        cases[1]["candidate"]["assertions"][0]["status"] = "pass"
        cases.append({"case_id": "private-case-d", "candidate": None})
    return {"schema_version": 1, "suite_id": suite_id, "cases": cases}


class TriageTests(unittest.TestCase):
    def test_groups_recurrent_failures_and_counts_runs_and_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / f"run-{index}.json" for index in (1, 2)]
            first, second = _report(1), _report(2)
            second["cases"][2]["candidate"]["assertions"].append(
                _assertion("another-approval-check", "approval_before_tool", "fail", "private reason d")
            )
            for path, report in zip(paths, (first, second), strict=True):
                path.write_text(json.dumps(report), encoding="utf-8")

            result = triage_comparisons(paths)

        self.assertEqual(result["run_count"], 2)
        self.assertEqual(result["case_count"], 7)
        self.assertEqual(result["candidate_issue_case_occurrences"], 6)
        self.assertEqual(result["missing_candidate_case_occurrences"], 1)
        approval = next(row for row in result["patterns"] if row["assertion_type"] == "approval_before_tool")
        self.assertEqual(approval["run_count"], 2)
        self.assertEqual(approval["case_occurrences"], 4)
        self.assertEqual(approval["run_rate"], 1.0)
        self.assertEqual(approval["case_rate"], 4 / 7)
        missing = next(row for row in result["patterns"] if row["assertion_type"] == "missing_case")
        self.assertEqual(missing["case_occurrences"], 1)

    def test_report_omits_case_ids_assertion_ids_messages_and_trace_evidence(self):
        report = {"suite_id": "suite", "run_count": 2, "case_count": 4,
            "candidate_issue_case_occurrences": 1, "patterns": [
            {"pattern_id": "failure-123", "assertion_type": "required_tool", "status": "fail", "run_count": 1,
             "affected_runs": [1], "case_occurrences": 1, "run_rate": 0.5, "case_rate": 0.25},
        ]}
        rendered = render_triage_html(report)
        self.assertNotIn("private-case", rendered)
        self.assertNotIn("approval-before-send", rendered)
        self.assertNotIn("secret trace text", rendered)
        self.assertNotIn("private reason", rendered)
        self.assertIn("aggregate view, not a causal diagnosis", rendered)

    def test_case_ids_require_opt_in_and_html_escapes_them(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp) / "first.json", Path(temp) / "second.json"
            first_report, second_report = _report(1), _report(2)
            first_report["cases"][0]["case_id"] = "<private-case>"
            first.write_text(json.dumps(first_report), encoding="utf-8")
            second.write_text(json.dumps(second_report), encoding="utf-8")

            default = triage_comparisons([first, second])
            detailed = triage_comparisons([first, second], include_case_ids=True)

        self.assertFalse(default["case_ids_included"])
        self.assertNotIn("case_references", default["patterns"][0])
        self.assertTrue(detailed["case_ids_included"])
        approval = next(
            row for row in detailed["patterns"]
            if row["assertion_type"] == "approval_before_tool"
        )
        self.assertEqual(
            approval["case_references"],
            [
                {"run": 1, "case_id": "<private-case>"},
                {"run": 1, "case_id": "private-case-b"},
                {"run": 2, "case_id": "private-case-a"},
            ],
        )
        rendered = render_triage_html(detailed)
        self.assertIn("Case IDs were explicitly requested", rendered)
        self.assertIn("&lt;private-case&gt;", rendered)
        self.assertNotIn("<private-case>", rendered)

    def test_case_references_are_bounded_and_oversized_ids_are_omitted(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = []
            for index in range(27):
                path = Path(temp) / f"run-{index}.json"
                report = _report()
                report["run_token"] = index
                if index == 0:
                    report["cases"][0]["case_id"] = "x" * 257
                path.write_text(json.dumps(report), encoding="utf-8")
                paths.append(path)

            result = triage_comparisons(paths, include_case_ids=True)

        approval = next(
            row for row in result["patterns"]
            if row["assertion_type"] == "approval_before_tool"
        )
        self.assertEqual(len(approval["case_references"]), 25)
        self.assertEqual(approval["case_references_omitted"], 29)

    def test_rejects_one_report_and_reports_from_different_suites(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp) / "first.json", Path(temp) / "second.json"
            first.write_text(json.dumps(_report()), encoding="utf-8")
            second.write_text(json.dumps(_report(suite_id="other-suite")), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "at least two"):
                triage_comparisons([first])
            with self.assertRaisesRegex(InputError, "distinct runs"):
                triage_comparisons([first, first])
            with self.assertRaisesRegex(InputError, "same suite_id"):
                triage_comparisons([first, second])

    def test_rejects_duplicate_case_and_assertion_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run.json"
            other_path = Path(temp) / "other.json"
            other_path.write_text(json.dumps(_report(2)), encoding="utf-8")
            report = _report()
            report["cases"].append(report["cases"][0])
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate case IDs"):
                triage_comparisons([path, other_path])

            report = _report()
            report["cases"][0]["candidate"]["assertions"].append(
                _assertion("approval-before-send", "required_tool", "fail", "x")
            )
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate assertion IDs"):
                triage_comparisons([path, other_path])

    def test_cli_writes_json_and_html_and_does_not_treat_findings_as_gate_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp) / "a.json", Path(temp) / "b.json"
            output_json, output_html = Path(temp) / "triage.json", Path(temp) / "triage.html"
            first.write_text(json.dumps(_report(1)), encoding="utf-8")
            second.write_text(json.dumps(_report(2)), encoding="utf-8")
            status = main([
                "triage",
                str(first),
                str(second),
                "--json-out",
                str(output_json),
                "--html-out",
                str(output_html),
                "--include-case-ids",
            ])

            self.assertEqual(status, 0)
            saved = json.loads(output_json.read_text(encoding="utf-8"))
            self.assertEqual(saved["run_count"], 2)
            self.assertTrue(saved["case_ids_included"])
            self.assertIn("Run rate", output_html.read_text(encoding="utf-8"))
            self.assertIn("Case rate", output_html.read_text(encoding="utf-8"))
            self.assertTrue(output_html.read_text(encoding="utf-8").startswith("<!doctype html>"))
            self.assertIn("private-case-a", output_json.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
