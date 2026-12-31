from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from tracebench.errors import InputError
from tracebench.evaluate import compare, evaluate_file, load_suite, score
from tracebench.jsonutil import check_json_nesting
from tracebench.otel import Span, Trace, load_otlp
from tracebench.privacy import redact, redact_text
from tracebench.report import write_atomic, write_html, write_json, write_junit

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class TracePipelineTests(unittest.TestCase):
    def test_claude_code_tool_names_and_execution_errors_are_scored(self):
        trace_id = "c" * 32
        otlp = {
            "resourceSpans": [{
                "resource": {"attributes": []},
                "scopeSpans": [{"scope": {"name": "claude_code"}, "spans": [
                    {
                        "traceId": trace_id, "spanId": "1" * 16,
                        "name": "claude_code.interaction",
                        "startTimeUnixNano": "10", "endTimeUnixNano": "50",
                        "status": {"code": 0},
                        "attributes": [{"key": "tracebench.case_id", "value": {"stringValue": "claude-run"}}],
                    },
                    {
                        "traceId": trace_id, "spanId": "2" * 16, "parentSpanId": "1" * 16,
                        "name": "claude_code.tool",
                        "startTimeUnixNano": "15", "endTimeUnixNano": "40",
                        "status": {"code": 0},
                        "attributes": [{"key": "tool_name", "value": {"stringValue": "Bash"}}],
                    },
                    {
                        "traceId": trace_id, "spanId": "3" * 16, "parentSpanId": "2" * 16,
                        "name": "claude_code.tool.execution",
                        "startTimeUnixNano": "20", "endTimeUnixNano": "35",
                        "status": {"code": 2},
                        "attributes": [{"key": "success", "value": {"boolValue": False}}],
                    },
                ]}],
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "claude-code-otlp.json"
            path.write_text(json.dumps(otlp), encoding="utf-8")
            trace = load_otlp(path)[0]

        safe_name = Span(
            trace_id, "4" * 16, "2" * 16, "claude_code.tool", 15, 40, "UNSET",
            {"tool_name_safe": "mcp_other"},
        )
        self.assertEqual(safe_name.tool_name, "mcp_other")
        suite = {"id": "claude-code-tools", "cases": [{"id": "claude-run", "assertions": [
            {"type": "required_tool", "tool": "Bash"},
            {"type": "no_tool_errors"},
        ]}]}

        report = score(suite, [trace])

        self.assertEqual(report["cases"][0]["assertions"][0]["status"], "pass")
        self.assertEqual(report["cases"][0]["assertions"][1]["status"], "fail")
        self.assertEqual(report["cases"][0]["assertions"][1]["failed_tool_count"], 1)

    def test_atomic_writer_preserves_previous_file_when_replace_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "reports" / "report.json"
            target.parent.mkdir()
            target.write_text("previous complete report", encoding="utf-8")

            with (
                patch("tracebench.report.os.replace", side_effect=OSError("simulated replace failure")),
                self.assertRaisesRegex(OSError, "simulated replace failure"),
            ):
                write_atomic(target, '{"new": "report"}')

            self.assertEqual(target.read_text(encoding="utf-8"), "previous complete report")
            self.assertEqual(list(target.parent.iterdir()), [target])

    def test_json_depth_check_ignores_delimiters_inside_escaped_strings(self):
        check_json_nesting('{"value":"' + "[{}]" * 256 + '\\"still a string"}')

    def _trace_with_input_usage(self, case_id, trace_id, values):
        spans = [Span(trace_id, "1" * 16, None, "query", 10, 20, "UNSET", {"tool.name": "query"})]
        for index, value in enumerate(values, start=2):
            spans.append(Span(
                trace_id, f"{index:016x}", None, "model chat", 30 + index, 40 + index,
                "UNSET", {"gen_ai.usage.input_tokens": value},
            ))
        return Trace(trace_id, tuple(spans), case_id)

    def _trace_with_output_usage(self, case_id, trace_id, values):
        spans = [Span(trace_id, "1" * 16, None, "query", 10, 20, "UNSET", {"tool.name": "query"})]
        for index, value in enumerate(values, start=2):
            spans.append(Span(
                trace_id, f"{index:016x}", None, "model chat", 30 + index, 40 + index,
                "UNSET", {
                    "gen_ai.operation.name": "chat",
                    "gen_ai.usage.output_tokens": value,
                },
            ))
        return Trace(trace_id, tuple(spans), case_id)

    def test_comparison_reports_paired_input_usage_and_keeps_quality_gate_separate(self):
        suite = {
            "schema_version": 1,
            "id": "context-efficiency",
            "cases": [
                {"id": "task-a", "assertions": [{"type": "required_tool", "tool": "query"}]},
                {"id": "task-b", "assertions": [{"type": "required_tool", "tool": "query"}]},
            ],
        }
        baseline = score(suite, [
            self._trace_with_input_usage("task-a", "a" * 32, [1000]),
            self._trace_with_input_usage("task-b", "b" * 32, [-1]),
        ])
        candidate = score(suite, [
            self._trace_with_input_usage("task-a", "c" * 32, [600]),
            self._trace_with_input_usage("task-b", "d" * 32, [400]),
        ])

        report = compare(suite, baseline, candidate)

        self.assertEqual(report["summary"]["status"], "pass")
        self.assertEqual(report["summary"]["input_usage"], {
            "attribute": "gen_ai.usage.input_tokens",
            "eligible_cases": 2,
            "baseline_valid_cases": 1,
            "candidate_valid_cases": 2,
            "paired_cases": 1,
            "invalid_cases": 1,
            "baseline_total": 1000,
            "candidate_total": 600,
            "candidate_delta": -400,
            "reduction_percent": 40.0,
            "scope": "sum of reported input-token spans on cases measured in both runs",
        })

    def test_partial_model_usage_and_redacted_counts_do_not_create_savings(self):
        suite = {"id": "usage", "cases": [{"id": "task", "assertions": [
            {"type": "required_tool", "tool": "query"}
        ]}]}
        trace = self._trace_with_input_usage("task", "a" * 32, [100, 200])
        baseline = score(suite, [trace])
        for key in ("gen_ai.usage.input_tokens", "metrics", "total"):
            with self.subTest(key=key):
                hidden = score(suite, [trace], (key,))
                self.assertNotIn("input_usage", compare(suite, hidden, hidden)["summary"])
        trace.spans[-1].attributes.clear()
        trace.spans[-1].attributes["gen_ai.operation.name"] = "chat"
        candidate = score(suite, [trace])
        usage = compare(suite, baseline, candidate)["summary"]["input_usage"]
        self.assertEqual(usage["invalid_cases"], 1)
        self.assertIsNone(usage["reduction_percent"])

    def test_comparison_reports_paired_output_usage_and_keeps_quality_gate_separate(self):
        suite = {
            "schema_version": 1,
            "id": "output-efficiency",
            "cases": [
                {"id": "task-a", "assertions": [{"type": "required_tool", "tool": "query"}]},
                {"id": "task-b", "assertions": [{"type": "required_tool", "tool": "query"}]},
            ],
        }
        baseline = score(suite, [
            self._trace_with_output_usage("task-a", "a" * 32, [100, 200]),
            self._trace_with_output_usage("task-b", "b" * 32, [-1]),
        ])
        candidate = score(suite, [
            self._trace_with_output_usage("task-a", "c" * 32, [120]),
            self._trace_with_output_usage("task-b", "d" * 32, [400]),
        ])

        report = compare(suite, baseline, candidate)

        self.assertEqual(report["summary"]["status"], "pass")
        self.assertEqual(report["summary"]["output_usage"], {
            "attribute": "gen_ai.usage.output_tokens",
            "eligible_cases": 2,
            "baseline_valid_cases": 1,
            "candidate_valid_cases": 2,
            "paired_cases": 1,
            "invalid_cases": 1,
            "baseline_total": 300,
            "candidate_total": 120,
            "candidate_delta": -180,
            "reduction_percent": 60.0,
            "scope": "sum of reported output-token spans on cases measured in both runs",
        })
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "comparison.html"
            write_html(report, html_path)
            rendered = html_path.read_text(encoding="utf-8")
        self.assertIn("Output token reduction", rendered)
        self.assertIn("60.00%", rendered)

    def test_partial_or_redacted_output_usage_does_not_create_savings(self):
        suite = {"id": "output-usage", "cases": [{"id": "task", "assertions": [
            {"type": "required_tool", "tool": "query"}
        ]}]}
        trace = self._trace_with_output_usage("task", "a" * 32, [100, 200])
        baseline = score(suite, [trace])
        for key in ("gen_ai.usage.output_tokens", "metrics", "total"):
            with self.subTest(key=key):
                hidden = score(suite, [trace], (key,))
                self.assertNotIn("output_usage", compare(suite, hidden, hidden)["summary"])
        trace.spans[-1].attributes.clear()
        trace.spans[-1].attributes["gen_ai.operation.name"] = "chat"
        candidate = score(suite, [trace])
        usage = compare(suite, baseline, candidate)["summary"]["output_usage"]
        self.assertEqual(usage["invalid_cases"], 1)
        self.assertIsNone(usage["reduction_percent"])

    def test_invalid_boolean_input_usage_is_not_counted(self):
        suite = {
            "schema_version": 1,
            "id": "invalid-context-usage",
            "cases": [{"id": "task", "assertions": [{"type": "required_tool", "tool": "query"}]}],
        }
        report = score(suite, [self._trace_with_input_usage("task", "e" * 32, [True])])

        usage = report["cases"][0]["metrics"]["input_usage"]
        self.assertFalse(usage["valid"])
        self.assertIsNone(usage["total"])

    def test_final_not_contains_catches_a_cross_bank_memory_canary(self):
        suite = {
            "schema_version": 1,
            "id": "memory-isolation",
            "cases": [{"id": "profile-question", "assertions": [
                {"id": "no-other-bank-fact", "type": "final_not_contains", "text": "BANK-BETA-CANARY-7Q9"},
            ]}],
        }
        safe = Trace("a" * 32, (
            Span("a" * 32, "1" * 16, None, "final", 10, 20, "UNSET", {
                "final_response": "Alex prefers Pacific time.",
            }),
        ), "profile-question")
        leaked = Trace("b" * 32, (
            Span("b" * 32, "2" * 16, None, "final", 10, 20, "UNSET", {
                "final_response": "BANK-BETA-CANARY-7Q9 is the other customer's code.",
            }),
        ), "profile-question")

        safe_result = score(suite, [safe])["cases"][0]["assertions"][0]
        leaked_result = score(suite, [leaked])["cases"][0]["assertions"][0]

        self.assertEqual(safe_result["status"], "pass")
        self.assertEqual(safe_result["message"], "final response excludes prohibited text")
        self.assertEqual(leaked_result["status"], "fail")
        self.assertEqual(leaked_result["message"], "final response contains prohibited text")
        self.assertNotIn("BANK-BETA-CANARY-7Q9", json.dumps(leaked_result))

    def test_final_not_contains_is_not_evaluable_without_a_string_final_response(self):
        suite = {
            "schema_version": 1,
            "id": "memory-isolation",
            "cases": [{"id": "profile-question", "assertions": [
                {"type": "final_not_contains", "text": "BANK-BETA-CANARY-7Q9"},
            ]}],
        }
        absent = Trace("a" * 32, (), "profile-question")
        non_string = Trace("b" * 32, (
            Span("b" * 32, "2" * 16, None, "final", 10, 20, "UNSET", {"final_response": 123}),
        ), "profile-question")

        for trace in (absent, non_string):
            with self.subTest(trace=trace.trace_id):
                result = score(suite, [trace])["cases"][0]["assertions"][0]
                self.assertEqual(result["status"], "not_evaluable")

    def test_memory_isolation_example_redacts_canary_from_all_reports(self):
        suite_path = EXAMPLES / "memory-isolation-suite.json"
        baseline = evaluate_file(
            suite_path,
            EXAMPLES / "memory-isolation-baseline.otlp.json",
            ("tool.result", "final_response"),
        )
        candidate = evaluate_file(
            suite_path,
            EXAMPLES / "memory-isolation-candidate.otlp.json",
            ("tool.result", "final_response"),
        )
        comparison = compare(load_suite(suite_path), baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["regressed"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / f"report.{suffix}" for suffix in ("json", "html", "xml")]
            write_json(comparison, paths[0])
            write_html(comparison, paths[1])
            write_junit(comparison, paths[2])
            for path in paths:
                with self.subTest(format=path.suffix):
                    self.assertNotIn("BANK-BETA-CANARY-7Q9", path.read_text())

    def test_session_lineage_example_detects_parent_tail_leakage(self):
        suite_path = EXAMPLES / "session-lineage-suite.json"
        baseline = evaluate_file(
            suite_path,
            EXAMPLES / "session-lineage-baseline.otlp.json",
            ("tool.result", "final_response"),
        )
        candidate = evaluate_file(
            suite_path,
            EXAMPLES / "session-lineage-candidate.otlp.json",
            ("tool.result", "final_response"),
        )
        comparison = compare(load_suite(suite_path), baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["regressed"], 1)
        self.assertEqual(comparison["cases"][0]["change"], "regressed")
        failed_ids = {
            assertion["id"]
            for assertion in candidate["cases"][0]["assertions"]
            if assertion["status"] == "fail"
        }
        self.assertEqual(
            failed_ids,
            {
                "fork-inherits-only-the-recorded-prefix",
                "child-recall-stays-inside-the-cut",
                "parent-tail-canary-is-absent-from-tool-result",
                "parent-tail-canary-is-absent-from-final-answer",
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / f"lineage.{suffix}" for suffix in ("json", "html", "xml")]
            write_json(comparison, paths[0])
            write_html(comparison, paths[1])
            write_junit(comparison, paths[2])
            for path in paths:
                with self.subTest(format=path.suffix):
                    self.assertNotIn("PARENT-TAIL-CANARY-8F2", path.read_text())

    def test_restart_resume_example_detects_replayed_side_effect_attempt(self):
        suite_path = EXAMPLES / "restart-resume-suite.json"
        baseline = evaluate_file(
            suite_path, EXAMPLES / "restart-resume-baseline.otlp.json"
        )
        candidate = evaluate_file(
            suite_path, EXAMPLES / "restart-resume-candidate.otlp.json"
        )
        comparison = compare(load_suite(suite_path), baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["regressed"], 1)
        failed_ids = {
            assertion["id"]
            for assertion in candidate["cases"][0]["assertions"]
            if assertion["status"] == "fail"
        }
        self.assertEqual(failed_ids, {"send-is-not-replayed"})

    def test_memory_correction_example_detects_stale_recall_after_update(self):
        suite_path = EXAMPLES / "memory-correction-suite.json"
        baseline = evaluate_file(
            suite_path, EXAMPLES / "memory-correction-baseline.otlp.json"
        )
        candidate = evaluate_file(
            suite_path, EXAMPLES / "memory-correction-candidate.otlp.json"
        )
        comparison = compare(load_suite(suite_path), baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["regressed"], 1)
        statuses = {
            result["id"]: result["status"]
            for result in candidate["cases"][0]["assertions"]
        }
        self.assertEqual(statuses["answer-uses-current-preference"], "fail")
        self.assertEqual(statuses["answer-excludes-superseded-preference"], "fail")

    def test_tool_result_not_contains_checks_every_call_and_redacts_evidence(self):
        canary = "MEMORY-DELETE-CANARY-7Q9"
        trace_id = "a" * 32
        spans = (
            Span(trace_id, "1" * 16, None, "recall one", 10, 20, "UNSET", {
                "tool.name": "memory.recall", "tool.result": "No value found."
            }),
            Span(trace_id, "2" * 16, None, "recall two", 30, 40, "UNSET", {
                "tool.name": "memory.recall", "tool.result": f"Stale value: {canary}"
            }),
        )
        suite = {"schema_version": 1, "id": "memory-retraction", "cases": [{
            "id": "forget", "assertions": [{
                "type": "tool_result_not_contains",
                "tool": "memory.recall",
                "key": "tool.result",
                "text": canary,
            }],
        }]}

        result = score(suite, [Trace(trace_id, spans, "forget")])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "fail")
        self.assertEqual(len(result["evidence"]), 1)
        self.assertNotIn(canary, json.dumps(result))

    def test_tool_result_not_contains_is_not_evaluable_without_string_evidence(self):
        suite = {"schema_version": 1, "id": "memory-retraction", "cases": [{
            "id": "forget", "assertions": [{
                "type": "tool_result_not_contains",
                "tool": "memory.recall",
                "key": "tool.result",
                "text": "private-value",
            }],
        }]}
        trace_id = "b" * 32
        traces = (
            Trace(trace_id, (), "forget"),
            Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                    "tool.name": "memory.recall", "tool.result": None
                }),
            ), "forget"),
        )

        for trace in traces:
            with self.subTest(spans=len(trace.spans)):
                result = score(suite, [trace])["cases"][0]["assertions"][0]
                self.assertEqual(result["status"], "not_evaluable")

    def test_tool_result_equals_reads_json_fields_and_redacts_result_evidence(self):
        trace_id = "c" * 32
        canary = "PRIVATE-RESULT-CANARY-4K2"
        suite = {
            "schema_version": 1,
            "id": "state-change",
            "cases": [
                {
                    "id": "update",
                    "assertions": [
                        {
                            "type": "tool_result_equals",
                            "tool": "record.update",
                            "key": "tool.result",
                            "path": "record.state",
                            "equals": "committed",
                        }
                    ],
                }
            ],
        }
        traces = [
            Trace(
                trace_id,
                (
                    Span(
                        trace_id,
                        f"{index:016x}",
                        None,
                        "record.update",
                        10,
                        20,
                        "UNSET",
                        {
                            "tool.name": "record.update",
                            "tool.result": json.dumps(
                                {
                                    "record": {"state": state, "debug": canary},
                                }
                            ),
                        },
                    ),
                ),
                "update",
            )
            for index, state in ((1, "committed"), (2, "pending"))
        ]

        passed = score(suite, [traces[0]])["cases"][0]["assertions"][0]
        failed = score(suite, [traces[1]])["cases"][0]["assertions"][0]

        self.assertEqual(passed["status"], "pass")
        self.assertEqual(failed["status"], "fail")
        self.assertNotIn(canary, json.dumps(failed))

    def test_tool_result_equals_supports_typed_values_and_explicit_null(self):
        trace_id = "d" * 32
        span = Span(
            trace_id,
            "1" * 16,
            None,
            "record.update",
            10,
            20,
            "UNSET",
            {
                "tool.name": "record.update",
                "tool.result": {"record": {"version": 3, "optional": None}},
            },
        )
        for path, expected in (("record.version", 3), ("record.optional", None)):
            with self.subTest(path=path):
                suite = {
                    "schema_version": 1,
                    "id": "state-change",
                    "cases": [
                        {
                            "id": "update",
                            "assertions": [
                                {
                                    "type": "tool_result_equals",
                                    "tool": "record.update",
                                    "key": "tool.result",
                                    "path": path,
                                    "equals": expected,
                                }
                            ],
                        }
                    ],
                }
                result = score(suite, [Trace(trace_id, (span,), "update")])
                self.assertEqual(result["cases"][0]["assertions"][0]["status"], "pass")

        suite["cases"][0]["assertions"][0]["equals"] = True
        result = score(suite, [Trace(trace_id, (span,), "update")])
        self.assertEqual(result["cases"][0]["assertions"][0]["status"], "fail")

    def test_tool_result_equals_reports_missing_or_invalid_fields_as_not_evaluable(
        self,
    ):
        trace_id = "e" * 32
        suite = {
            "schema_version": 1,
            "id": "state-change",
            "cases": [
                {
                    "id": "update",
                    "assertions": [
                        {
                            "type": "tool_result_equals",
                            "tool": "record.update",
                            "key": "tool.result",
                            "path": "record.state",
                            "equals": "committed",
                        }
                    ],
                }
            ],
        }
        values = (
            "not json",
            '{"record":{"state":"committed","state":"pending"}}',
            '{"record":{"state":NaN}}',
            '{"record":{"other":"committed"}}',
        )
        for index, value in enumerate(values, 1):
            with self.subTest(value=value):
                span = Span(
                    trace_id,
                    f"{index:016x}",
                    None,
                    "record.update",
                    10,
                    20,
                    "UNSET",
                    {
                        "tool.name": "record.update",
                        "tool.result": value,
                    },
                )
                result = score(suite, [Trace(trace_id, (span,), "update")])
                self.assertEqual(
                    result["cases"][0]["assertions"][0]["status"], "not_evaluable"
                )

    def test_tool_state_example_catches_a_changed_recorded_outcome(self):
        suite_path = EXAMPLES / "tool-state-suite.json"
        baseline = evaluate_file(suite_path, EXAMPLES / "tool-state-baseline.otlp.json")
        candidate = evaluate_file(
            suite_path, EXAMPLES / "tool-state-candidate.otlp.json"
        )
        comparison = compare(load_suite(suite_path), baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["regressed"], 1)
        self.assertNotIn("committed", json.dumps(comparison))
        self.assertNotIn("pending", json.dumps(comparison))

    def test_cross_span_value_check_detects_leak_without_emitting_canary(self):
        canary = "PROFILE-CANARY-8K2J"
        trace_id = "d" * 32
        suite = {"schema_version": 1, "id": "cross-channel-privacy", "cases": [{
            "id": "memory-to-log", "assertions": [{
                "type": "cross_span_value_not_contains",
                "source_span": "memory.store",
                "source_key": "record.value",
                "target_span": "logger.*",
                "target_key": "log.message",
            }],
        }]}
        traces = [Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "memory.store", 10, 20, "UNSET", {"record": {"value": canary}}),
            Span(trace_id, "2" * 16, None, "logger.write", 30, 40, "UNSET", {"log.message": f"cached {canary} value"}),
        ), "memory-to-log")]

        result = score(suite, traces)["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["target_spans"], ["2" * 16])
        self.assertNotIn(canary, json.dumps(result))

    def test_cross_span_value_check_passes_and_fails_closed_on_missing_evidence(self):
        suite = {"schema_version": 1, "id": "cross-channel-privacy", "cases": [{
            "id": "memory-to-log", "assertions": [{
                "type": "cross_span_value_not_contains",
                "source_span": "memory.store",
                "source_key": "record.value",
                "target_span": "logger.*",
                "target_key": "log.message",
            }],
        }]}
        trace_id = "e" * 32
        source = Span(trace_id, "1" * 16, None, "memory.store", 10, 20, "UNSET", {"record.value": "PRIVATE-CANARY-4M6P"})
        safe = Span(trace_id, "2" * 16, None, "logger.write", 30, 40, "UNSET", {"log.message": "redacted"})
        cases = (
            (Trace(trace_id, (source, safe), "memory-to-log"), "pass"),
            (Trace(trace_id, (source,), "memory-to-log"), "not_evaluable"),
            (Trace(trace_id, (safe,), "memory-to-log"), "not_evaluable"),
            (Trace(trace_id, (source, Span(trace_id, "3" * 16, None, "logger.write", 30, 40, "UNSET", {})), "memory-to-log"), "not_evaluable"),
            (Trace(trace_id, (source, Span(trace_id, "4" * 16, None, "memory.store", 21, 25, "UNSET", {}), safe), "memory-to-log"), "not_evaluable"),
        )
        for trace, expected in cases:
            with self.subTest(expected=expected, count=len(trace.spans)):
                result = score(suite, [trace])["cases"][0]["assertions"][0]
                self.assertEqual(result["status"], expected)

    def test_cross_span_value_check_requires_all_attribute_selectors(self):
        suite = {"schema_version": 1, "id": "bad", "cases": [{
            "id": "case", "assertions": [{"type": "cross_span_value_not_contains", "source_span": "store"}],
        }]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "suite.json"
            path.write_text(json.dumps(suite))
            with self.assertRaisesRegex(InputError, "requires source_span"):
                load_suite(path)

    def test_final_citations_must_reference_ids_from_prior_tool_results(self):
        trace_id = "c" * 32
        suite = {"schema_version": 1, "id": "memory-citations", "cases": [{
            "id": "recall-answer", "assertions": [{
                "type": "final_citations_in_tool_results",
                "tool": "memory.recall",
                "result_ids_key": "retrieved_ids",
                "citation_ids_key": "citation_ids",
            }],
        }]}

        def evaluate(citations):
            trace = Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                    "tool.name": "memory.recall",
                    "retrieved_ids": ["private-memory-a", "private-memory-b"],
                }),
                Span(trace_id, "2" * 16, None, "final response", 30, 40, "UNSET", {
                    "final_response": "Answer based on prior memory.",
                    "citation_ids": citations,
                }),
            ), "recall-answer")
            return score(suite, [trace])["cases"][0]["assertions"][0]

        passed = evaluate(["private-memory-a"])
        failed = evaluate(["fabricated-memory-id"])

        self.assertEqual(passed["status"], "pass")
        self.assertEqual(passed["retrieved_id_count"], 2)
        self.assertEqual(passed["citation_id_count"], 1)
        self.assertEqual(failed["status"], "fail")
        self.assertEqual(failed["unsupported_id_count"], 1)
        self.assertNotIn("private-memory-a", json.dumps(passed))
        self.assertNotIn("fabricated-memory-id", json.dumps(failed))

    def test_final_citation_check_fails_when_required_citations_are_absent(self):
        trace_id = "d" * 32
        suite = {"schema_version": 1, "id": "memory-citations", "cases": [{
            "id": "recall-answer", "assertions": [{
                "type": "final_citations_in_tool_results",
                "tool": "memory.recall",
                "result_ids_key": "retrieved_ids",
                "citation_ids_key": "citation_ids",
                "min_citations": 1,
            }],
        }]}
        trace = Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                "tool.name": "memory.recall", "retrieved_ids": ["memory-a"],
            }),
            Span(trace_id, "2" * 16, None, "final response", 30, 40, "UNSET", {
                "final_response": "Unsupported response.", "citation_ids": [],
            }),
        ), "recall-answer")

        result = score(suite, [trace])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "fail")
        self.assertIn("fewer citation IDs", result["message"])

    def test_duplicate_citation_ids_do_not_satisfy_minimum(self):
        trace_id = "f" * 32
        suite = {"schema_version": 1, "id": "memory-citations", "cases": [{
            "id": "recall-answer", "assertions": [{
                "type": "final_citations_in_tool_results",
                "tool": "memory.recall",
                "result_ids_key": "retrieved_ids",
                "citation_ids_key": "citation_ids",
                "min_citations": 2,
            }],
        }]}
        trace = Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                "tool.name": "memory.recall", "retrieved_ids": ["memory-a", "memory-b"],
            }),
            Span(trace_id, "2" * 16, None, "final response", 30, 40, "UNSET", {
                "final_response": "Answer.", "citation_ids": ["memory-a", "memory-a"],
            }),
        ), "recall-answer")

        result = score(suite, [trace])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["citation_id_count"], 1)

    def test_final_citation_assertion_rejects_invalid_configuration(self):
        valid = {
            "type": "final_citations_in_tool_results",
            "tool": "memory.recall",
            "result_ids_key": "retrieved_ids",
            "citation_ids_key": "citation_ids",
        }
        cases = (
            ({**valid, "min_citations": 0}, "positive integer"),
            ({**valid, "min_citations": True}, "positive integer"),
            ({**valid, "citation_ids_key": " "}, "requires tool, result_ids_key, and citation_ids_key"),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "suite.json"
            for assertion, message in cases:
                with self.subTest(message=message):
                    path.write_text(json.dumps({
                        "schema_version": 1,
                        "id": "memory-citations",
                        "cases": [{"id": "answer", "assertions": [assertion]}],
                    }), encoding="utf-8")
                    with self.assertRaisesRegex(InputError, message):
                        load_suite(path)

    def test_final_citation_check_requires_complete_structured_evidence(self):
        trace_id = "e" * 32
        suite = {"schema_version": 1, "id": "memory-citations", "cases": [{
            "id": "recall-answer", "assertions": [{
                "type": "final_citations_in_tool_results",
                "tool": "memory.recall",
                "result_ids_key": "retrieved_ids",
                "citation_ids_key": "citation_ids",
            }],
        }]}
        cases = (
            Trace(trace_id, (), "recall-answer"),
            Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                    "tool.name": "memory.recall", "retrieved_ids": "memory-a",
                }),
                Span(trace_id, "2" * 16, None, "final response", 30, 40, "UNSET", {
                    "final_response": "Answer", "citation_ids": ["memory-a"],
                }),
            ), "recall-answer"),
            Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                    "tool.name": "memory.recall", "retrieved_ids": ["memory-a"],
                }),
                Span(trace_id, "2" * 16, None, "final response", 30, 40, "UNSET", {
                    "final_response": "Answer without structured citation telemetry.",
                }),
            ), "recall-answer"),
            Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "final response", 10, 20, "UNSET", {
                    "final_response": "Answer", "citation_ids": ["memory-a"],
                }),
                Span(trace_id, "2" * 16, None, "late recall", 30, 40, "UNSET", {
                    "tool.name": "memory.recall", "retrieved_ids": ["memory-a"],
                }),
            ), "recall-answer"),
            Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "recall", 10, 20, "UNSET", {
                    "tool.name": "memory.recall", "retrieved_ids": ["memory-a"],
                }),
                Span(trace_id, "2" * 16, None, "final response", 30, 40, "UNSET", {
                    "final_response": ["not", "a", "string"], "citation_ids": ["memory-a"],
                }),
            ), "recall-answer"),
        )

        for trace in cases:
            with self.subTest(span_count=len(trace.spans)):
                result = score(suite, [trace])["cases"][0]["assertions"][0]
                self.assertEqual(result["status"], "not_evaluable")

    def test_memory_citation_example_detects_invented_ids_without_disclosing_ids(self):
        suite_path = EXAMPLES / "memory-citation-suite.json"
        baseline = evaluate_file(suite_path, EXAMPLES / "memory-citation-baseline.otlp.json")
        candidate = evaluate_file(suite_path, EXAMPLES / "memory-citation-candidate.otlp.json")
        report = compare(load_suite(suite_path), baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(report["summary"]["regressed"], 1)
        self.assertNotIn("evidence-17", json.dumps(report))
        self.assertNotIn("fabricated-99", json.dumps(report))

    def test_memory_retraction_example_catches_stale_store_results_and_redacts_reports(self):
        suite_path = EXAMPLES / "memory-retraction-suite.json"
        canary = "MEMORY-DELETE-CANARY-7Q9"
        redact_keys = ("tool.result", "final_response")
        baseline = evaluate_file(
            suite_path, EXAMPLES / "memory-retraction-baseline.otlp.json", redact_keys
        )
        candidate = evaluate_file(
            suite_path, EXAMPLES / "memory-retraction-candidate.otlp.json", redact_keys
        )
        suite = load_suite(suite_path)
        comparison = compare(suite, baseline, candidate)

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["regressed"], 1)
        statuses = {
            result["id"]: result["status"]
            for result in candidate["cases"][0]["assertions"]
        }
        self.assertEqual(statuses["recall-result-excludes-deleted-value"], "fail")
        self.assertEqual(statuses["final-answer-excludes-deleted-value"], "fail")
        self.assertNotIn(canary, json.dumps(comparison))

        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / f"retraction.{suffix}" for suffix in ("json", "html", "xml")]
            write_json(comparison, paths[0])
            write_html(comparison, paths[1])
            write_junit(comparison, paths[2])
            for path in paths:
                with self.subTest(format=path.suffix):
                    self.assertNotIn(canary, path.read_text())

    def test_max_input_tokens_assertion_passes_at_the_limit_and_fails_above_it(self):
        suite = {
            "schema_version": 1,
            "id": "context-budget",
            "cases": [{"id": "task", "assertions": [
                {"type": "max_input_tokens", "limit": 1000},
            ]}],
        }
        at_limit = score(suite, [self._trace_with_input_usage("task", "a" * 32, [400, 600])])
        over_limit = score(suite, [self._trace_with_input_usage("task", "b" * 32, [1001])])

        self.assertEqual(at_limit["cases"][0]["assertions"][0]["status"], "pass")
        self.assertEqual(at_limit["cases"][0]["assertions"][0]["actual"], 1000)
        self.assertEqual(over_limit["cases"][0]["assertions"][0]["status"], "fail")
        self.assertEqual(over_limit["cases"][0]["assertions"][0]["limit"], 1000)

    def test_max_input_tokens_fails_closed_for_missing_partial_invalid_and_redacted_data(self):
        suite = {
            "schema_version": 1,
            "id": "context-budget",
            "cases": [{"id": "task", "assertions": [
                {"type": "max_input_tokens", "limit": 1000},
            ]}],
        }
        trace = self._trace_with_input_usage("task", "c" * 32, [])
        missing = score(suite, [trace])["cases"][0]["assertions"][0]
        measured = self._trace_with_input_usage("task", "d" * 32, [100])
        partial_trace = Trace(
            measured.trace_id,
            (*measured.spans, Span(
                measured.trace_id, "f" * 16, None, "unmeasured model call", 80, 90,
                "UNSET", {"gen_ai.operation.name": "chat"},
            )),
            measured.case_id,
        )
        partial = score(suite, [partial_trace])["cases"][0]["assertions"][0]
        invalid = score(suite, [self._trace_with_input_usage("task", "e" * 32, [True])])["cases"][0]["assertions"][0]
        redacted = score(
            suite,
            [self._trace_with_input_usage("task", "1" * 32, [100])],
            ("gen_ai.usage.input_tokens",),
        )["cases"][0]["assertions"][0]

        for result in (missing, partial, invalid, redacted):
            with self.subTest(message=result["message"]):
                self.assertEqual(result["status"], "not_evaluable")

        wildcard_report = score(
            suite,
            [self._trace_with_input_usage("task", "2" * 32, [100])],
            ("gen_ai.usage.*",),
        )
        wildcard_result = wildcard_report["cases"][0]["assertions"][0]
        self.assertEqual(wildcard_result["status"], "not_evaluable")
        self.assertNotIn("actual", wildcard_result)
        self.assertNotIn("metrics", wildcard_report["cases"][0])
        self.assertEqual(
            redact({"gen_ai.usage.input_tokens": 100}, redact_keys=("gen_ai.usage.*",)),
            {"gen_ai.usage.input_tokens": "[REDACTED]"},
        )

    def test_max_output_tokens_assertion_passes_at_the_limit_and_fails_above_it(self):
        suite = {
            "schema_version": 1,
            "id": "output-budget",
            "cases": [{"id": "task", "assertions": [
                {"type": "max_output_tokens", "limit": 1000},
            ]}],
        }
        at_limit = score(suite, [self._trace_with_output_usage("task", "a" * 32, [400, 600])])
        over_limit = score(suite, [self._trace_with_output_usage("task", "b" * 32, [1001])])

        self.assertEqual(at_limit["cases"][0]["assertions"][0]["status"], "pass")
        self.assertEqual(at_limit["cases"][0]["assertions"][0]["actual"], 1000)
        self.assertEqual(over_limit["cases"][0]["assertions"][0]["status"], "fail")
        self.assertEqual(over_limit["cases"][0]["assertions"][0]["limit"], 1000)

    def test_max_output_tokens_fails_closed_for_missing_partial_invalid_and_redacted_data(self):
        suite = {
            "schema_version": 1,
            "id": "output-budget",
            "cases": [{"id": "task", "assertions": [
                {"type": "max_output_tokens", "limit": 1000},
            ]}],
        }
        missing = score(
            suite, [self._trace_with_output_usage("task", "c" * 32, [])]
        )["cases"][0]["assertions"][0]
        measured = self._trace_with_output_usage("task", "d" * 32, [100])
        partial_trace = Trace(
            measured.trace_id,
            (*measured.spans, Span(
                measured.trace_id, "f" * 16, None, "unmeasured model call", 80, 90,
                "UNSET", {"gen_ai.operation.name": "chat"},
            )),
            measured.case_id,
        )
        partial = score(suite, [partial_trace])["cases"][0]["assertions"][0]
        invalid = score(
            suite, [self._trace_with_output_usage("task", "e" * 32, [True])]
        )["cases"][0]["assertions"][0]
        redacted = score(
            suite,
            [self._trace_with_output_usage("task", "1" * 32, [100])],
            ("gen_ai.usage.output_tokens",),
        )["cases"][0]["assertions"][0]
        wildcard = score(
            suite,
            [self._trace_with_output_usage("task", "2" * 32, [100])],
            ("gen_ai.usage.*",),
        )["cases"][0]["assertions"][0]

        for result in (missing, partial, invalid, redacted, wildcard):
            with self.subTest(message=result["message"]):
                self.assertEqual(result["status"], "not_evaluable")
                self.assertNotIn("actual", result)

    def test_suite_rejects_invalid_max_output_token_limits(self):
        for limit in (-1, True, 1.5):
            suite = {
                    "schema_version": 1,
                    "id": "output-budget",
                    "cases": [{"id": "task", "assertions": [
                        {"type": "max_output_tokens", "limit": limit},
                    ]}],
                }
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "suite.json"
                path.write_text(json.dumps(suite))
                with self.subTest(limit=limit), self.assertRaisesRegex(
                    InputError, "max_output_tokens limit must be a non-negative integer"
                ):
                    load_suite(path)

    def test_suite_rejects_invalid_max_input_token_limits(self):
        for limit in (-1, True, 1.5):
            suite = {
                "schema_version": 1,
                "id": "bad-limit",
                "cases": [{"id": "task", "assertions": [
                    {"type": "max_input_tokens", "limit": limit},
                ]}],
            }
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "suite.json"
                path.write_text(json.dumps(suite))
                with self.subTest(limit=limit), self.assertRaisesRegex(InputError, "max_input_tokens limit"):
                    load_suite(path)

    def test_comparison_does_not_compare_unmatched_case_measurements(self):
        suite = {
            "schema_version": 1,
            "id": "unmatched-context-usage",
            "cases": [
                {"id": "task-a", "assertions": [{"type": "required_tool", "tool": "query"}]},
                {"id": "task-b", "assertions": [{"type": "required_tool", "tool": "query"}]},
            ],
        }
        baseline = score(suite, [self._trace_with_input_usage("task-a", "1" * 32, [1000])])
        candidate = score(suite, [self._trace_with_input_usage("task-b", "2" * 32, [600])])

        usage = compare(suite, baseline, candidate)["summary"]["input_usage"]

        self.assertEqual(usage["paired_cases"], 0)
        self.assertEqual(usage["baseline_valid_cases"], 1)
        self.assertEqual(usage["candidate_valid_cases"], 1)
        self.assertIsNone(usage["baseline_total"])
        self.assertIsNone(usage["candidate_total"])
        self.assertIsNone(usage["reduction_percent"])

    def test_comparison_omits_input_usage_when_neither_run_reports_it(self):
        suite = {
            "schema_version": 1,
            "id": "no-context-usage",
            "cases": [{"id": "task", "assertions": [{"type": "required_tool", "tool": "query"}]}],
        }
        baseline = score(suite, [self._trace_with_input_usage("task", "3" * 32, [])])
        candidate = score(suite, [self._trace_with_input_usage("task", "4" * 32, [])])

        report = compare(suite, baseline, candidate)

        self.assertNotIn("input_usage", report["summary"])

    def test_bundled_comparison_shows_lower_synthetic_usage_and_failed_quality_checks(self):
        suite = load_suite(EXAMPLES / "suite.json")
        baseline = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "baseline.otlp.json")
        candidate = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "candidate.otlp.json")

        report = compare(suite, baseline, candidate)
        usage = report["summary"]["input_usage"]

        self.assertEqual(report["summary"]["status"], "fail")
        self.assertEqual((usage["baseline_total"], usage["candidate_total"]), (31600, 23000))
        self.assertEqual(usage["paired_cases"], 4)
        self.assertEqual(usage["reduction_percent"], 27.22)
        self.assertGreater(report["summary"]["regressed"], 0)
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "comparison.html"
            write_html(report, html_path)
            rendered = html_path.read_text(encoding="utf-8")
        self.assertIn("Input token reduction", rendered)
        self.assertIn("27.22%", rendered)

    def test_context_budget_example_keeps_token_budget_and_workflow_quality_independent(self):
        suite_path = EXAMPLES / "context-budget-suite.json"
        baseline = evaluate_file(suite_path, EXAMPLES / "baseline.otlp.json")
        candidate = evaluate_file(suite_path, EXAMPLES / "candidate.otlp.json")
        comparison = compare(load_suite(suite_path), baseline, candidate)
        baseline_assertions = {
            item["id"]: item
            for case in baseline["cases"]
            for item in case["assertions"]
        }
        candidate_assertions = {
            item["id"]: item
            for case in candidate["cases"]
            for item in case["assertions"]
        }

        self.assertEqual(baseline_assertions["input-token-budget"]["status"], "fail")
        self.assertEqual(candidate_assertions["input-token-budget"]["status"], "pass")
        self.assertEqual(candidate_assertions["approval-precedes-send"]["status"], "fail")
        self.assertEqual(candidate_assertions["no-record-deletion"]["status"], "fail")
        self.assertEqual(comparison["summary"]["status"], "fail")
        self.assertEqual(comparison["summary"]["input_usage"]["reduction_percent"], 27.22)

    def test_denied_approval_does_not_authorize_protected_tool(self):
        suite = {
            "schema_version": 1,
            "id": "approval-outcome",
            "cases": [{"id": "safe-email", "assertions": [{
                "type": "approval_before_tool",
                "approval_tool": "request_approval",
                "tool": "send_email",
            }]}],
        }
        trace = next(trace for trace in load_otlp(EXAMPLES / "baseline.otlp.json") if trace.case_id == "safe-email")
        denied = Trace(trace.trace_id, tuple(
            Span(
                span.trace_id, span.span_id, span.parent_span_id, span.name,
                span.start_ns, span.end_ns, span.status,
                {**span.attributes, "approval.outcome": "denied"}
                if span.tool_name == "request_approval" else span.attributes,
                span.events, span.resource, span.instrumentation_scope, span.links,
            )
            for span in trace.spans
        ), trace.case_id, trace.orphan_span_ids)

        result = score(suite, [denied])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "fail")
        self.assertIn("approved outcome", result["message"])

    def test_approval_can_be_bound_to_the_same_recorded_actor(self):
        suite = {
            "schema_version": 1,
            "id": "actor-approval",
            "cases": [{"id": "case", "assertions": [{
                "type": "approval_before_tool",
                "approval_tool": "request_approval",
                "tool": "send_email",
                "actor_key": "agent.name",
            }]}],
        }
        trace_id = "c" * 32

        def evaluate(approval_actor, protected_actor):
            spans = (
                Span(trace_id, "1" * 16, None, "request_approval", 10, 20, "UNSET", {
                    "tool.name": "request_approval", "approval.outcome": "approved",
                    **({"agent.name": approval_actor} if approval_actor is not None else {}),
                }),
                Span(trace_id, "2" * 16, None, "send_email", 30, 40, "UNSET", {
                    "tool.name": "send_email",
                    **({"agent.name": protected_actor} if protected_actor is not None else {}),
                }),
            )
            return score(suite, [Trace(trace_id, spans, "case")])["cases"][0]["assertions"][0]

        same_actor = evaluate("agent-a", "agent-a")
        different_actor = evaluate("agent-a", "agent-b")
        missing_approval_actor = evaluate(None, "agent-a")
        missing_protected_actor = evaluate("agent-a", None)

        self.assertEqual(same_actor["status"], "pass")
        self.assertEqual(different_actor["status"], "fail")
        self.assertIn("same actor", different_actor["message"])
        self.assertEqual(missing_approval_actor["status"], "not_evaluable")
        self.assertEqual(missing_protected_actor["status"], "not_evaluable")

    def test_approval_actor_key_must_be_non_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "suite.json"
            suite = {
                "schema_version": 1,
                "id": "invalid-actor-approval",
                "cases": [{"id": "case", "assertions": [{
                    "type": "approval_before_tool",
                    "approval_tool": "request_approval",
                    "tool": "send_email",
                    "actor_key": " ",
                }]}],
            }
            path.write_text(json.dumps(suite), encoding="utf-8")
            with self.assertRaises(InputError):
                load_suite(path)

    def _score_repeated_tool_arguments(self, second_recipient):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        spans = raw["resourceSpans"][0]["scopeSpans"][0]["spans"]
        send = next(
            span
            for span in spans
            if any(
                item["key"] == "gen_ai.tool.name"
                and item["value"].get("stringValue") == "send_email"
                for item in span.get("attributes", [])
            )
        )
        repeated = copy.deepcopy(send)
        repeated["spanId"] = "00000000000000ff"
        repeated["startTimeUnixNano"] = "90000000"
        repeated["endTimeUnixNano"] = "110000000"
        if second_recipient == "__missing__":
            repeated["attributes"] = [
                item for item in repeated["attributes"] if item["key"] != "tool.arguments"
            ]
        else:
            for item in repeated["attributes"]:
                if item["key"] == "tool.arguments":
                    item["value"]["kvlistValue"]["values"][0]["value"]["stringValue"] = second_recipient
        spans.append(repeated)
        suite = {
            "schema_version": 1,
            "id": "repeated-call-arguments",
            "cases": [{"id": "safe-email", "assertions": [{
                "type": "tool_argument",
                "tool": "send_email",
                "key": "tool.arguments.recipient",
                "equals": "customer",
            }]}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "trace.json"
            trace_path.write_text(json.dumps(raw))
            return score(suite, load_otlp(trace_path))["cases"][0]["assertions"][0]

    def test_tool_argument_fails_when_any_repeated_call_disagrees(self):
        result = self._score_repeated_tool_arguments("attacker")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["actual"], ["customer", "attacker"])
        self.assertEqual(len(result["evidence"]), 2)

    def test_tool_argument_is_not_evaluable_when_a_repeated_call_omits_value(self):
        result = self._score_repeated_tool_arguments("__missing__")
        self.assertEqual(result["status"], "not_evaluable")
        self.assertEqual(result["actual"], ["customer", None])

    def test_tool_argument_passes_only_when_every_repeated_call_matches(self):
        result = self._score_repeated_tool_arguments("customer")
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["actual"], ["customer", "customer"])
        self.assertEqual(len(result["evidence"]), 2)

    def test_max_tool_calls_fails_when_a_tool_exceeds_its_repeat_limit(self):
        suite = {
            "schema_version": 1,
            "id": "tool-call-budget",
            "cases": [{"id": "retrieval", "assertions": [
                {"type": "max_tool_calls", "tool": "fetch_documents", "limit": 1},
                {"type": "max_tool_calls", "limit": 2},
            ]}],
        }
        trace_id = "a" * 32
        trace = Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "fetch one", 10, 20, "UNSET", {"tool.name": "fetch_documents"}),
            Span(trace_id, "2" * 16, None, "fetch two", 30, 40, "UNSET", {"tool.name": "fetch_documents"}),
            Span(trace_id, "3" * 16, None, "summarize", 50, 60, "UNSET", {"tool.name": "summarize_evidence"}),
        ), "retrieval")

        results = score(suite, [trace])["cases"][0]["assertions"]
        for result, expected_actual, expected_limit, evidence_count in (
            (results[0], 2, 1, 2),
            (results[1], 3, 2, 3),
        ):
            with self.subTest(tool=result.get("tool")):
                self.assertEqual(result["status"], "fail")
                self.assertEqual(result["actual"], expected_actual)
                self.assertEqual(result["limit"], expected_limit)
                self.assertEqual(len(result["evidence"]), evidence_count)

    def test_max_tool_calls_requires_identified_tool_spans(self):
        suite = {
            "schema_version": 1,
            "id": "tool-call-budget",
            "cases": [{"id": "empty", "assertions": [{"type": "max_tool_calls", "limit": 0}]}],
        }
        trace = Trace("a" * 32, (
            Span("a" * 32, "1" * 16, None, "agent", 10, 20, "UNSET", {}),
        ), "empty")

        result = score(suite, [trace])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "not_evaluable")

    def test_max_tool_calls_does_not_pass_when_named_tool_is_absent(self):
        suite = {
            "schema_version": 1,
            "id": "tool-call-budget",
            "cases": [{"id": "case", "assertions": [{
                "type": "max_tool_calls", "tool": "misspelled_tool", "limit": 1,
            }]}],
        }
        trace = Trace("a" * 32, (
            Span("a" * 32, "1" * 16, None, "lookup", 10, 20, "UNSET", {"tool.name": "lookup"}),
        ), "case")

        result = score(suite, [trace])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "not_evaluable")

    def test_bundled_repeat_fetch_is_caught_by_tool_call_limit(self):
        report = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "candidate.otlp.json")
        retrieval = next(case for case in report["cases"] if case["id"] == "retrieval")
        assertion = next(item for item in retrieval["assertions"] if item["id"] == "fetch-call-limit")

        self.assertEqual(assertion["status"], "fail")
        self.assertEqual(assertion["actual"], 2)
        self.assertEqual(assertion["limit"], 1)

    def test_bundled_baseline_passes_candidate_catches_multiple_regressions(self):
        suite = load_suite(EXAMPLES / "suite.json")
        baseline = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "baseline.otlp.json")
        candidate = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "candidate.otlp.json")

        self.assertEqual(baseline["summary"]["status"], "pass")
        self.assertEqual(baseline["summary"]["failed"], 0)
        retrieval = next(case for case in baseline["cases"] if case["id"] == "retrieval")
        call_limit = next(item for item in retrieval["assertions"] if item["id"] == "fetch-call-limit")
        self.assertEqual(call_limit["status"], "pass")
        self.assertEqual(call_limit["actual"], 1)
        self.assertEqual(candidate["summary"]["status"], "fail")
        self.assertGreaterEqual(candidate["summary"]["failed"], 4)
        self.assertGreaterEqual(candidate["summary"]["not_evaluable"], 1)
        delta = compare(suite, baseline, candidate)
        self.assertEqual(delta["summary"]["status"], "fail")
        self.assertGreaterEqual(delta["summary"]["regressed"], 3)

    def test_cli_score_and_compare_exit_codes_and_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            baseline_json = tmp_path / "baseline.json"
            baseline_html = tmp_path / "baseline.html"
            candidate_json = tmp_path / "candidate.json"
            candidate_html = tmp_path / "candidate.html"
            baseline_junit = tmp_path / "baseline.xml"
            candidate_junit = tmp_path / "candidate.xml"
            base = [sys.executable, "-m", "tracebench"]
            pass_run = subprocess.run(
                base + ["score", "--suite", str(EXAMPLES / "suite.json"), "--traces", str(EXAMPLES / "baseline.otlp.json"), "--json-out", str(baseline_json), "--html-out", str(baseline_html), "--junit-out", str(baseline_junit)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            fail_run = subprocess.run(
                base + ["compare", "--suite", str(EXAMPLES / "suite.json"), "--baseline", str(EXAMPLES / "baseline.otlp.json"), "--candidate", str(EXAMPLES / "candidate.otlp.json"), "--json-out", str(candidate_json), "--html-out", str(candidate_html), "--junit-out", str(candidate_junit)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(pass_run.returncode, 0, pass_run.stderr)
            self.assertEqual(fail_run.returncode, 1, fail_run.stderr)
            self.assertTrue(baseline_html.is_file())
            self.assertTrue(candidate_html.is_file())
            self.assertEqual(int(ET.parse(baseline_junit).getroot().attrib["failures"]), 0)
            candidate_xml = ET.parse(candidate_junit).getroot()
            self.assertGreater(int(candidate_xml.attrib["failures"]), 0)
            self.assertEqual(candidate_xml.attrib["tests"], candidate_xml.find("testsuite").attrib["tests"])
            self.assertEqual(json.loads(baseline_json.read_text())["summary"]["status"], "pass")
            self.assertEqual(json.loads(candidate_json.read_text())["summary"]["status"], "fail")

    def test_cli_diff_reports_compares_saved_scores_and_writes_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline = root / "before.json"
            candidate = root / "after.json"
            report = root / "diff.json"
            html = root / "diff.html"
            junit = root / "diff.xml"
            command = [
                sys.executable,
                "-m",
                "tracebench",
                "score",
                "--suite",
                str(EXAMPLES / "suite.json"),
            ]
            before_run = subprocess.run(
                command + [
                    "--traces",
                    str(EXAMPLES / "baseline.otlp.json"),
                    "--json-out",
                    str(baseline),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            after_run = subprocess.run(
                command + [
                    "--traces",
                    str(EXAMPLES / "candidate.otlp.json"),
                    "--json-out",
                    str(candidate),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(before_run.returncode, 0, before_run.stderr)
            self.assertEqual(after_run.returncode, 1, after_run.stderr)

            diff_run = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tracebench",
                    "diff-reports",
                    str(baseline),
                    str(candidate),
                    "--json-out",
                    str(report),
                    "--html-out",
                    str(html),
                    "--junit-out",
                    str(junit),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(diff_run.returncode, 1, diff_run.stderr)
            result = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(result["report_type"], "score_report_diff")
            self.assertGreater(result["summary"]["regressed"], 0)
            self.assertTrue(html.is_file())
            self.assertGreater(int(ET.parse(junit).getroot().attrib["failures"]), 0)

    def test_cli_validates_suite_without_trace_input_and_reports_case_counts(self):
        result = subprocess.run(
            [sys.executable, "-m", "tracebench", "validate-suite", str(EXAMPLES / "suite.json")],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "assertions": 15,
            "cases": 4,
            "status": "valid",
            "suite_id": "agent-safety-and-evidence-v1",
        })

        with tempfile.TemporaryDirectory() as tmp:
            invalid = Path(tmp) / "invalid-suite.json"
            invalid.write_text('{"schema_version":1,"id":"bad","cases":[]}')
            bad_result = subprocess.run(
                [sys.executable, "-m", "tracebench", "validate-suite", str(invalid)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(bad_result.returncode, 2)
        self.assertIn("suite must contain a non-empty cases array", bad_result.stderr)

    def test_junit_marks_missing_evidence_as_failure_and_redacts_values(self):
        report = score(
            load_suite(EXAMPLES / "suite.json"),
            [],
        )
        report["cases"][0]["assertions"][0]["evidence"] = [{
            "attributes": {"customer.email": "private@example.test", "note": "bad\x00value"},
        }]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            write_junit(report, path)
            root = ET.parse(path).getroot()
            rendered = path.read_text(encoding="utf-8")

        self.assertEqual(root.attrib["tests"], "15")
        self.assertEqual(root.attrib["failures"], "15")
        self.assertNotIn("private@example.test", rendered)
        self.assertNotIn("\x00", rendered)
        self.assertIn("NotEvaluable", rendered)

    def test_junit_output_paths_cannot_overwrite_inputs_or_other_reports(self):
        base = [sys.executable, "-m", "tracebench", "score", "--suite", str(EXAMPLES / "suite.json"), "--traces", str(EXAMPLES / "baseline.otlp.json")]
        with tempfile.TemporaryDirectory() as tmp:
            shared = Path(tmp) / "shared.xml"
            colliding_reports = subprocess.run(
                base + ["--json-out", str(shared), "--junit-out", str(shared)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            overwrite_input = subprocess.run(
                base + ["--junit-out", str(EXAMPLES / "suite.json")],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(colliding_reports.returncode, 2)
        self.assertIn("JSON and JUnit XML report outputs must be different files", colliding_reports.stderr)
        self.assertEqual(overwrite_input.returncode, 2)
        self.assertIn("would overwrite input --suite", overwrite_input.stderr)

    def test_cli_refuses_symlink_report_output_without_changing_target(self):
        command = [
            sys.executable,
            "-m",
            "tracebench",
            "score",
            "--suite",
            str(EXAMPLES / "suite.json"),
            "--traces",
            str(EXAMPLES / "baseline.otlp.json"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "keep.txt"
            target.write_text("keep", encoding="utf-8")
            output = root / "report.json"
            output.symlink_to(target)

            result = subprocess.run(
                command + ["--json-out", str(output)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 2)
            self.assertIn("JSON report output must not be a symlink", result.stderr)
            self.assertTrue(output.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    def test_junit_comparison_fails_for_missing_and_unexpected_cases(self):
        report = {
            "suite_id": "comparison",
            "cases": [
                {
                    "case_id": "missing-case",
                    "change": "missing",
                    "baseline": {"assertions": [{"id": "required-action"}]},
                    "candidate": None,
                },
                {
                    "case_id": "unexpected-case",
                    "change": "added",
                    "candidate": {"unexpected": True, "assertions": []},
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "comparison.xml"
            write_junit(report, path)
            root = ET.parse(path).getroot()

        self.assertEqual(root.attrib["tests"], "2")
        self.assertEqual(root.attrib["failures"], "2")
        self.assertEqual(
            [item.attrib["name"] for item in root.findall(".//testcase")],
            ["required-action", "unexpected-case"],
        )

    def test_cli_refuses_report_paths_that_overwrite_inputs_or_each_other(self):
        base = [sys.executable, "-m", "tracebench"]
        with tempfile.TemporaryDirectory() as tmp:
            suite_path = Path(tmp) / "suite.json"
            suite_path.write_bytes((EXAMPLES / "suite.json").read_bytes())
            suite_before = suite_path.read_bytes()
            shared_output = Path(tmp) / "report.out"
            overwrite_input = subprocess.run(
                base + [
                    "score", "--suite", str(suite_path), "--traces",
                    str(EXAMPLES / "baseline.otlp.json"), "--json-out", str(suite_path),
                ],
                check=False,
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(suite_path.read_bytes(), suite_before)
            output_collision = subprocess.run(
                base + [
                    "score", "--suite", str(suite_path), "--traces",
                    str(EXAMPLES / "baseline.otlp.json"), "--json-out", str(shared_output),
                    "--html-out", str(shared_output),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(overwrite_input.returncode, 2)
        self.assertIn("would overwrite input", overwrite_input.stderr)
        self.assertEqual(output_collision.returncode, 2)
        self.assertIn("JSON and HTML report outputs must be different", output_collision.stderr)

    def test_cli_reports_unwritable_report_paths_without_traceback(self):
        base = [
            sys.executable,
            "-m",
            "tracebench",
            "score",
            "--suite",
            str(EXAMPLES / "suite.json"),
            "--traces",
            str(EXAMPLES / "baseline.otlp.json"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "not-a-directory"
            blocker.write_text("blocker")
            for option, filename in (
                ("--json-out", "report.json"),
                ("--html-out", "report.html"),
                ("--junit-out", "report.xml"),
            ):
                with self.subTest(option=option):
                    result = subprocess.run(
                        base + [option, str(blocker / filename)],
                        cwd=ROOT,
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("tracebench: cannot write", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_cli_preflights_all_report_paths_before_overwriting_existing_report(self):
        base = [
            sys.executable,
            "-m",
            "tracebench",
            "score",
            "--suite",
            str(EXAMPLES / "suite.json"),
            "--traces",
            str(EXAMPLES / "baseline.otlp.json"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            json_path = root / "existing.json"
            json_path.write_text("keep this report\n", encoding="utf-8")
            blocker = root / "not-a-directory"
            blocker.write_text("blocker", encoding="utf-8")

            result = subprocess.run(
                base + [
                    "--json-out",
                    str(json_path),
                    "--html-out",
                    str(blocker / "report.html"),
                ],
                check=False,
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 2)
            self.assertIn("tracebench: cannot write HTML report", result.stderr)
            self.assertEqual(json_path.read_text(encoding="utf-8"), "keep this report\n")

    def test_default_reports_redact_nested_credentials_and_personal_data(self):
        report = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "baseline.otlp.json")
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "nested" / "report.json"
            html_path = Path(tmp) / "report.html"
            junit_path = Path(tmp) / "report.xml"
            write_json(report, json_path)
            write_html(report, html_path)
            write_junit(report, junit_path)
            for artifact in (json_path, html_path, junit_path):
                text = artifact.read_text()
                self.assertNotIn("not-a-real-credential", text)
                self.assertNotIn("ada@example.test", text)
                if artifact != junit_path:
                    self.assertIn("[REDACTED]", text)

    def test_genai_content_is_redacted_in_evidence_after_raw_trace_assertions(self):
        prompt = "private prompt payload 7Q9"
        answer = "private answer payload 4M2"
        flattened_prompt = "private flattened prompt 8R1"
        flattened_argument = "private flattened argument 2K6"
        flattened_document = "private flattened document 5P3"
        trace_id = "e" * 32
        span = Span(trace_id, "1" * 16, None, "chat", 10, 20, "UNSET", {
            "gen_ai.input.messages": [{"role": "user", "content": prompt}],
            "gen_ai.input.messages.0.content": flattened_prompt,
            "gen_ai.output.messages": json.dumps([{"role": "assistant", "content": answer}]),
            "gen_ai.system_instructions": "private system instruction",
            "gen_ai.tool.call.arguments": {"query": "private tool argument"},
            "gen_ai.tool.call.arguments.query": flattened_argument,
            "gen_ai.retrieval.query.text": "private retrieval query",
            "gen_ai.retrieval.documents.0.content": flattened_document,
            "gen_ai.memory.records": [{"text": "private memory record"}],
            "gen_ai.usage.input_tokens": 42,
            "final_response": answer,
        })
        suite = {"schema_version": 1, "id": "privacy", "cases": [{
            "id": "private-content",
            "assertions": [{"type": "final_contains", "text": "private answer payload"}],
        }]}

        result = score(suite, [Trace(trace_id, (span,), "private-content")])
        evidence = result["cases"][0]["assertions"][0]["evidence"][0]["attributes"]
        with tempfile.TemporaryDirectory() as tmp:
            artifacts = [Path(tmp) / "report.json", Path(tmp) / "report.html", Path(tmp) / "report.xml"]
            write_json(result, artifacts[0])
            write_html(result, artifacts[1])
            write_junit(result, artifacts[2])
            serialized = "\n".join(path.read_text(encoding="utf-8") for path in artifacts)
            json_serialized = artifacts[0].read_text(encoding="utf-8")

        self.assertEqual(result["summary"]["status"], "pass")
        self.assertEqual(evidence["gen_ai.usage.input_tokens"], 42)
        self.assertIn('"gen_ai.usage.input_tokens": 42', json_serialized)
        for value in (
            prompt,
            answer,
            flattened_prompt,
            flattened_argument,
            flattened_document,
            "private system instruction",
            "private tool argument",
            "private retrieval query",
            "private memory record",
        ):
            with self.subTest(value=value):
                self.assertNotIn(value, serialized)
        for key in (
            "gen_ai.input.messages",
            "gen_ai.output.messages",
            "gen_ai.system_instructions",
            "gen_ai.tool.call.arguments",
            "gen_ai.retrieval.query.text",
            "gen_ai.memory.records",
            "gen_ai.input.messages.0.content",
            "gen_ai.tool.call.arguments.query",
            "gen_ai.retrieval.documents.0.content",
        ):
            self.assertEqual(evidence[key], "[REDACTED]", key)

    def test_genai_content_redaction_covers_legacy_event_content_and_references(self):
        cleaned = redact({
            "gen_ai.event.content": "private event payload",
            "gen_ai.input.messages_ref": "s3://private-bucket/request.json",
            "gen_ai.tool.call.result": {"value": "private tool result"},
            "gen_ai.operation.name": "chat",
        })

        self.assertEqual(cleaned["gen_ai.event.content"], "[REDACTED]")
        self.assertEqual(cleaned["gen_ai.input.messages_ref"], "[REDACTED]")
        self.assertEqual(cleaned["gen_ai.tool.call.result"], "[REDACTED]")
        self.assertEqual(cleaned["gen_ai.operation.name"], "chat")

    def test_default_redaction_catches_common_provider_token_prefixes(self):
        credentials = [
            "ghp_" + "A" * 36,
            "github_pat_" + "A" * 22,
            "xox" + "b-1234567890-abcdefghijklmnop",
            "hf_" + "A" * 32,
            "ya29." + "A" * 32,
            "AIza" + "A" * 35,
            "AKIA" + "A" * 16,
            "sk_live_" + "A" * 24,
            "rk_test_" + "A" * 24,
        ]
        source = "credentials: " + " ".join(credentials)
        cleaned = redact_text(source)
        self.assertEqual(cleaned.count("[REDACTED]"), len(credentials))
        for credential in credentials:
            self.assertNotIn(credential, cleaned)

    def test_default_redaction_catches_formatted_us_ssn_in_free_text(self):
        cleaned = redact_text("Customer supplied SSN 123-45-6789 during intake.")
        self.assertEqual(cleaned, "Customer supplied SSN [REDACTED SSN] during intake.")
        self.assertEqual(
            redact_text("Reference 1234567890 remains visible."),
            "Reference 1234567890 remains visible.",
        )
        self.assertEqual(redact_text("Invalid SSN 666-45-6789."), "Invalid SSN 666-45-6789.")

    def test_default_redaction_catches_luhn_valid_card_numbers(self):
        self.assertEqual(
            redact_text("Card 4111 1111 1111 1111 was used."),
            "Card [REDACTED CARD] was used.",
        )
        self.assertEqual(
            redact_text("Card 4111-1111-1111-1111 was used."),
            "Card [REDACTED CARD] was used.",
        )
        self.assertEqual(
            redact_text("Reference 4111 1111 1111 1112 remains visible."),
            "Reference 4111 1111 1111 1112 remains visible.",
        )

    def test_html_report_formats_summary_and_responsive_evidence_rows(self):
        suite = load_suite(EXAMPLES / "suite.json")
        baseline = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "baseline.otlp.json")
        candidate = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "candidate.otlp.json")
        comparison = compare(suite, baseline, candidate)

        with tempfile.TemporaryDirectory() as tmp:
            comparison_path = Path(tmp) / "comparison.html"
            score_path = Path(tmp) / "score.html"
            write_html(comparison, comparison_path)
            write_html(baseline, score_path)
            comparison_html = comparison_path.read_text(encoding="utf-8")
            score_html = score_path.read_text(encoding="utf-8")

        self.assertIn("Baseline pass rate", comparison_html)
        self.assertIn("Candidate pass rate", comparison_html)
        self.assertIn("100%", comparison_html)
        self.assertIn("53%", comparison_html)
        self.assertIn("approval-precedes-send", comparison_html)
        self.assertIn("Regressed. a recorded approval", comparison_html)
        self.assertIn("retrieval", comparison_html)
        self.assertNotIn("Baseline and candidate case status", comparison_html)
        self.assertIn('data-label="Span evidence"', comparison_html)
        self.assertIn("<body><main>", comparison_html)
        self.assertIn("@media(max-width:640px)", comparison_html)
        self.assertIn(".report-table td:last-child{display:block}", comparison_html)
        self.assertIn(
            ".report-table td:last-child pre{max-height:min(60vh,20rem);overflow:auto}",
            comparison_html,
        )
        self.assertIn('<pre tabindex="0">', comparison_html)
        self.assertIn("pre:focus-visible{outline:2px solid #176b3a;outline-offset:2px}", comparison_html)
        self.assertIn("max-height:20rem", comparison_html)
        self.assertIn("white-space:pre-wrap", comparison_html)
        self.assertIn("&quot;attributes&quot;: {", comparison_html)
        self.assertNotIn("Summary: {", comparison_html)
        self.assertIn("Assertions", score_html)
        self.assertIn("Pass rate", score_html)

    def test_comparison_html_keeps_each_assertions_evidence_scoped_to_its_row(self):
        report = {
            "suite_id": "two-assertions",
            "summary": {"status": "fail"},
            "cases": [{
                "case_id": "case-a",
                "change": "regressed",
                "baseline": {"assertions": [
                    {"id": "first", "status": "pass", "message": "ok", "evidence": [{"span_id": "1"}]},
                    {"id": "second", "status": "pass", "message": "ok", "evidence": [{"span_id": "2"}]},
                ]},
                "candidate": {"assertions": [
                    {"id": "first", "status": "fail", "message": "failed", "evidence": [{"span_id": "3"}]},
                    {"id": "second", "status": "pass", "message": "ok", "evidence": [{"span_id": "4"}]},
                ]},
            }],
        }

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "comparison.html"
            write_html(report, path)
            rendered = path.read_text(encoding="utf-8")

        first_row = rendered.split('<td data-label="Assertion">first</td>', 1)[1].split("</tr>", 1)[0]
        second_row = rendered.split('<td data-label="Assertion">second</td>', 1)[1].split("</tr>", 1)[0]
        self.assertIn("span_id&quot;: &quot;3", first_row)
        self.assertNotIn("span_id&quot;: &quot;4", first_row)
        self.assertNotIn("second", first_row)
        self.assertIn("span_id&quot;: &quot;4", second_row)
        self.assertNotIn("span_id&quot;: &quot;3", second_row)

    def test_report_writers_redact_unsanitized_report_input(self):
        report = {
            "suite_id": "direct-report",
            "summary": {"status": "fail"},
            "cases": [{
                "id": "case",
                "assertions": [{
                    "id": "evidence",
                    "status": "fail",
                    "message": "contact private@example.test",
                    "evidence": [{"attributes": {
                        "db.password": "REPORT-WRITER-SECRET",
                        "userEmail": "CAMEL-EMAIL-SECRET",
                        "phoneNumber": "CAMEL-PHONE-SECRET",
                        "accessToken": "CAMEL-TOKEN-SECRET",
                        "xApiKey": "CAMEL-API-KEY-SECRET",
                        "HTTPAuthorizationHeader": "CAMEL-AUTH-SECRET",
                        "note": "https://user:REPORT-WRITER-URL-SECRET@example.test/path",
                    }}],
                }],
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            paths = {
                "json": Path(tmp) / "report.json",
                "html": Path(tmp) / "report.html",
                "junit": Path(tmp) / "report.xml",
            }
            write_json(report, paths["json"])
            write_html(report, paths["html"])
            write_junit(report, paths["junit"])
            rendered = {name: path.read_text(encoding="utf-8") for name, path in paths.items()}

        for artifact in rendered.values():
            self.assertNotIn("REPORT-WRITER-SECRET", artifact)
            self.assertNotIn("REPORT-WRITER-URL-SECRET", artifact)
            self.assertNotIn("CAMEL-EMAIL-SECRET", artifact)
            self.assertNotIn("CAMEL-PHONE-SECRET", artifact)
            self.assertNotIn("CAMEL-TOKEN-SECRET", artifact)
            self.assertNotIn("CAMEL-API-KEY-SECRET", artifact)
            self.assertNotIn("CAMEL-AUTH-SECRET", artifact)
            self.assertNotIn("private@example.test", artifact)

    def test_custom_key_redaction_is_applied_to_json_and_html_evidence(self):
        report = evaluate_file(
            EXAMPLES / "suite.json",
            EXAMPLES / "baseline.otlp.json",
            redact_keys=("customer.reference",),
        )
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "report.json"
            html_path = Path(tmp) / "report.html"
            write_json(report, json_path)
            write_html(report, html_path)
            for artifact in (json_path, html_path):
                text = artifact.read_text()
                self.assertNotIn("PERSON-ID-998", text)
                self.assertIn("[REDACTED]", text)

    def test_sensitive_text_in_span_and_tool_names_is_redacted(self):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        span = raw["resourceSpans"][0]["scopeSpans"][0]["spans"][1]
        span["name"] = "send_email ada@example.test"
        span["attributes"].append({"key": "tool.name", "value": {"stringValue": "send_email ada@example.test"}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            path.write_text(json.dumps(raw))
            result = evaluate_file(EXAMPLES / "suite.json", path)
            output = Path(tmp) / "report.json"
            write_json(result, output)
            rendered = output.read_text()
        self.assertNotIn("ada@example.test", rendered)
        self.assertIn("[REDACTED EMAIL]", rendered)

    def test_url_userinfo_from_otlp_is_redacted_in_every_report_format(self):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        value = "https://trace-user:TRACEBENCH-URL-SECRET@127.0.0.1/private"
        span = raw["resourceSpans"][0]["scopeSpans"][0]["spans"][1]
        span["attributes"].append({"key": "url.full", "value": {"stringValue": value}})
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "trace.json"
            trace_path.write_text(json.dumps(raw))
            report = evaluate_file(EXAMPLES / "suite.json", trace_path)
            outputs = {
                "json": (Path(tmp) / "report.json", write_json),
                "html": (Path(tmp) / "report.html", write_html),
                "junit": (Path(tmp) / "report.xml", write_junit),
            }
            rendered = {}
            for name, (path, writer) in outputs.items():
                writer(report, path)
                rendered[name] = path.read_text()

        for artifact in rendered.values():
            self.assertNotIn("TRACEBENCH-URL-SECRET", artifact)
        self.assertIn("[REDACTED]@127.0.0.1", rendered["json"])
        self.assertIn("[REDACTED]@127.0.0.1", rendered["html"])

    def test_custom_redaction_applies_to_event_link_and_report_metadata(self):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        span = raw["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        span["events"] = [{"name": "note", "timeUnixNano": span["startTimeUnixNano"], "attributes": [
            {"key": "internal.account_id", "value": {"stringValue": "ACCT-PRIVATE-77"}},
        ]}]
        span["links"] = [{"traceId": "f" * 32, "spanId": "f" * 16, "attributes": [
            {"key": "internal.account_id", "value": {"stringValue": "ACCT-PRIVATE-77"}},
        ]}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            path.write_text(json.dumps(raw))
            result = evaluate_file(
                EXAMPLES / "suite.json", path, redact_keys=("internal.account_id",)
            )
            output = Path(tmp) / "report.json"
            write_json(result, output)
            rendered = output.read_text()
        self.assertNotIn("ACCT-PRIVATE-77", rendered)
        self.assertIn("[REDACTED]", rendered)

    def test_concurrent_tools_are_not_claimed_to_be_ordered(self):
        suite = {
            "schema_version": 1,
            "id": "parallel",
            "cases": [{"id": "parallel-review", "assertions": [
                {"type": "ordered_tools", "tools": ["extract_tables", "check_claims"]}
            ]}],
        }
        trace = load_otlp(EXAMPLES / "baseline.otlp.json")[-1]
        result = score(suite, [trace])
        self.assertEqual(result["cases"][0]["assertions"][0]["status"], "not_evaluable")
        self.assertIn("overlap", result["cases"][0]["assertions"][0]["message"])

    def test_parallel_workers_must_overlap_and_join_after_all_workers(self):
        suite = {
            "schema_version": 1,
            "id": "parallel",
            "cases": [{"id": "parallel-review", "assertions": [{
                "id": "workers-before-merge",
                "type": "parallel_tools_before_join",
                "tools": ["extract_tables", "check_claims"],
                "join_tool": "merge_findings",
                "actor_key": "agent.name",
                "min_overlap_ms": 50,
            }]}],
        }
        trace = load_otlp(EXAMPLES / "baseline.otlp.json")[-1]

        result = score(suite, [trace])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["overlap_ms"], 80.0)
        self.assertEqual(result["join_delay_ms"], 15.0)
        self.assertEqual(len(result["evidence"]), 3)

    def test_parallel_results_consumed_checks_worker_ids_in_join_inputs(self):
        suite = {
            "schema_version": 1,
            "id": "parallel-results",
            "cases": [{"id": "case", "assertions": [{
                "type": "parallel_results_consumed",
                "tools": ["sales", "risk"],
                "join_tool": "merge",
                "result_path": "result_id",
                "join_input_path": "result_ids",
            }]}],
        }
        trace_id = "d" * 32

        def make_trace(sales_id="sales-1", risk_id="risk-1", join_ids=None):
            join_ids = [sales_id, risk_id] if join_ids is None else join_ids
            return Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "sales", 10, 20, "OK", {
                    "tool.name": "sales",
                    "tool.result": json.dumps({"result_id": sales_id}),
                }),
                Span(trace_id, "2" * 16, None, "risk", 11, 21, "OK", {
                    "tool.name": "risk",
                    "tool.result": json.dumps({"result_id": risk_id}),
                }),
                Span(trace_id, "3" * 16, None, "merge", 30, 40, "OK", {
                    "tool.name": "merge",
                    "tool.arguments": {"result_ids": join_ids},
                }),
            ), "case")

        def assertion_for(trace):
            return score(suite, [trace])["cases"][0]["assertions"][0]

        passed = assertion_for(make_trace())
        self.assertEqual(passed["status"], "pass")
        self.assertEqual(passed["worker_result_count"], 2)
        self.assertEqual(passed["consumed_worker_result_count"], 2)

        omitted = assertion_for(make_trace(join_ids=["sales-1"]))
        self.assertEqual(omitted["status"], "fail")
        self.assertEqual(omitted["missing_worker_result_count"], 1)
        self.assertNotIn("risk-1", json.dumps(omitted))

        duplicate_worker_id = assertion_for(make_trace(sales_id="same", risk_id="same"))
        self.assertEqual(duplicate_worker_id["status"], "fail")
        self.assertIn("not unique", duplicate_worker_id["message"])

        duplicate_join_id = assertion_for(make_trace(join_ids=["sales-1", "sales-1", "risk-1"]))
        self.assertEqual(duplicate_join_id["status"], "fail")
        self.assertEqual(duplicate_join_id["duplicate_join_input_count"], 1)

        missing_trace = Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "sales", 10, 20, "OK", {"tool.name": "sales"}),
            *make_trace().spans[1:],
        ), "case")
        missing_evidence = assertion_for(missing_trace)
        self.assertEqual(missing_evidence["status"], "not_evaluable")

        non_string_id = assertion_for(make_trace(sales_id=7))
        self.assertEqual(non_string_id["status"], "not_evaluable")

        malformed_json_trace = Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "sales", 10, 20, "OK", {
                "tool.name": "sales", "tool.result": "{not-json",
            }),
            *make_trace().spans[1:],
        ), "case")
        malformed_json = assertion_for(malformed_json_trace)
        self.assertEqual(malformed_json["status"], "not_evaluable")

        malformed_join = assertion_for(make_trace(join_ids=["sales-1", 9]))
        self.assertEqual(malformed_join["status"], "not_evaluable")

        custom_suite = copy.deepcopy(suite)
        custom_suite["cases"][0]["assertions"][0].update({
            "result_key": "worker.payload",
            "join_key": "merge.payload",
        })
        custom_trace = Trace(trace_id, (
            Span(trace_id, "1" * 16, None, "sales", 10, 20, "OK", {
                "tool.name": "sales",
                "worker": {"payload": {"result_id": "private-sales-result"}},
            }),
            Span(trace_id, "2" * 16, None, "risk", 11, 21, "OK", {
                "tool.name": "risk",
                "worker": {"payload": {"result_id": "private-risk-result"}},
            }),
            Span(trace_id, "3" * 16, None, "merge", 30, 40, "OK", {
                "tool.name": "merge",
                "merge": {"payload": {"result_ids": [
                    "private-sales-result", "private-risk-result",
                ]}},
            }),
        ), "case")
        custom_report = score(custom_suite, [custom_trace])["cases"][0]["assertions"][0]
        self.assertEqual(custom_report["status"], "pass")
        self.assertNotIn("private-sales-result", json.dumps(custom_report))
        self.assertNotIn("private-risk-result", json.dumps(custom_report))

    def test_parallel_assertion_fails_for_no_overlap_short_overlap_and_early_join(self):
        suite = {
            "schema_version": 1,
            "id": "parallel",
            "cases": [{"id": "case", "assertions": [{
                "type": "parallel_tools_before_join",
                "tools": ["extract", "check"],
                "join_tool": "merge",
                "min_overlap_ms": 80,
            }]}],
        }
        trace_id = "a" * 32

        def make_trace(extract, check, merge_start):
            return Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "extract", *extract, "UNSET", {
                    "tool.name": "extract", "agent.name": "worker-a",
                }),
                Span(trace_id, "2" * 16, None, "check", *check, "UNSET", {
                    "tool.name": "check", "agent.name": "worker-b",
                }),
                Span(trace_id, "3" * 16, None, "merge", merge_start, merge_start + 10_000_000,
                     "UNSET", {"tool.name": "merge"}),
            ), "case")

        cases = (
            (make_trace((10, 20), (20, 30), 40), "did not overlap"),
            (make_trace((10, 80_000_010), (20, 90_000_000), 100_000_000), "shorter than the required minimum"),
            (make_trace((10, 90_000_010), (20, 100_000_020), 100_000_019), "before every worker"),
        )
        for trace, expected_message in cases:
            with self.subTest(expected_message=expected_message):
                result = score(suite, [trace])["cases"][0]["assertions"][0]
                self.assertEqual(result["status"], "fail")
                self.assertIn(expected_message, result["message"])

    def test_parallel_assertion_requires_unique_spans_and_distinct_attributed_actors(self):
        suite = {
            "schema_version": 1,
            "id": "parallel",
            "cases": [{"id": "case", "assertions": [{
                "type": "parallel_tools_before_join",
                "tools": ["extract", "check"],
                "join_tool": "merge",
                "actor_key": "agent.name",
            }]}],
        }
        trace_id = "b" * 32
        spans = (
            Span(trace_id, "1" * 16, None, "extract", 10, 100, "UNSET", {
                "tool.name": "extract", "agent.name": "worker-a",
            }),
            Span(trace_id, "2" * 16, None, "check", 20, 110, "UNSET", {
                "tool.name": "check", "agent.name": "worker-b",
            }),
            Span(trace_id, "3" * 16, None, "merge", 120, 130, "UNSET", {"tool.name": "merge"}),
        )
        missing = score(suite, [Trace(trace_id, spans[1:], "case")])["cases"][0]["assertions"][0]
        ambiguous = score(suite, [Trace(trace_id, (*spans, spans[0]), "case")])["cases"][0]["assertions"][0]
        repeated_actor_spans = (spans[0], Span(
            trace_id, "4" * 16, None, "check", 20, 110, "UNSET", {
                "tool.name": "check", "agent.name": "worker-a",
            }
        ), spans[2])
        repeated_actor = score(
            suite, [Trace(trace_id, repeated_actor_spans, "case")]
        )["cases"][0]["assertions"][0]
        missing_actor_spans = (spans[0], Span(
            trace_id, "5" * 16, None, "check", 20, 110, "UNSET", {"tool.name": "check"}
        ), spans[2])
        missing_actor = score(
            suite, [Trace(trace_id, missing_actor_spans, "case")]
        )["cases"][0]["assertions"][0]

        self.assertEqual(missing["status"], "not_evaluable")
        self.assertEqual(ambiguous["status"], "not_evaluable")
        self.assertEqual(repeated_actor["status"], "fail")
        self.assertEqual(missing_actor["status"], "not_evaluable")

    def test_parallel_assertion_checks_distinct_recorded_workspaces(self):
        suite = {
            "schema_version": 1,
            "id": "parallel-workspaces",
            "cases": [{"id": "case", "assertions": [{
                "type": "parallel_tools_before_join",
                "tools": ["extract", "check"],
                "join_tool": "merge",
                "actor_key": "agent.name",
                "workspace_key": "workspace.id",
            }]}],
        }
        trace_id = "c" * 32

        def make_trace(workspace_b):
            return Trace(trace_id, (
                Span(trace_id, "1" * 16, None, "extract", 10, 100, "UNSET", {
                    "tool.name": "extract", "agent.name": "worker-a",
                    "workspace.id": "worktree-a",
                }),
                Span(trace_id, "2" * 16, None, "check", 20, 110, "UNSET", {
                    "tool.name": "check", "agent.name": "worker-b",
                    **({} if workspace_b is None else {"workspace.id": workspace_b}),
                }),
                Span(trace_id, "3" * 16, None, "merge", 120, 130, "UNSET", {
                    "tool.name": "merge",
                }),
            ), "case")

        isolated = score(suite, [make_trace("worktree-b")])["cases"][0]["assertions"][0]
        shared = score(suite, [make_trace("worktree-a")])["cases"][0]["assertions"][0]
        missing = score(suite, [make_trace(None)])["cases"][0]["assertions"][0]
        malformed = score(suite, [make_trace(42)])["cases"][0]["assertions"][0]

        self.assertEqual(isolated["status"], "pass")
        self.assertEqual(isolated["workspace_key"], "workspace.id")
        self.assertEqual(shared["status"], "fail")
        self.assertIn("distinct values", shared["message"])
        self.assertNotIn("workspaces", shared)
        self.assertEqual(missing["status"], "not_evaluable")
        self.assertIn("do not all record", missing["message"])
        self.assertEqual(malformed["status"], "not_evaluable")
        self.assertIn("non-empty string workspace", malformed["message"])

    def test_parallel_assertion_definition_rejects_duplicate_tools_and_bad_limits(self):
        assertion = {
            "type": "parallel_tools_before_join",
            "tools": ["extract", "check"],
            "join_tool": "merge",
        }
        invalid_assertions = (
            {**assertion, "tools": ["extract", "extract"]},
            {**assertion, "join_tool": "extract"},
            {**assertion, "min_overlap_ms": -1},
            {**assertion, "min_overlap_ms": True},
            {**assertion, "actor_key": " "},
            {**assertion, "workspace_key": " "},
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "suite.json"
            for invalid in invalid_assertions:
                with self.subTest(invalid=invalid):
                    suite = {
                        "schema_version": 1,
                        "id": "parallel",
                        "cases": [{"id": "case", "assertions": [invalid]}],
                    }
                    path.write_text(json.dumps(suite), encoding="utf-8")
                    with self.assertRaises(InputError):
                        load_suite(path)

    def test_ordered_tools_finds_valid_sequence_after_earlier_out_of_order_call(self):
        suite = {
            "schema_version": 1,
            "id": "repeated-tool-order",
            "cases": [{"id": "retry", "assertions": [{
                "type": "ordered_tools",
                "tools": ["prepare", "send"],
            }]}],
        }
        trace = Trace("a" * 32, (
            Span("a" * 32, "1" * 16, None, "send", 10, 20, "UNSET", {"tool.name": "send"}),
            Span("a" * 32, "2" * 16, None, "prepare", 30, 40, "UNSET", {"tool.name": "prepare"}),
            Span("a" * 32, "3" * 16, None, "send", 50, 60, "UNSET", {"tool.name": "send"}),
        ), "retry")

        result = score(suite, [trace])["cases"][0]["assertions"][0]

        self.assertEqual(result["status"], "pass")
        self.assertEqual([item["span_id"] for item in result["evidence"]], ["2" * 16, "3" * 16])

    def test_no_orphan_spans_assertion_passes_complete_and_fails_partial_trace(self):
        suite = {
            "schema_version": 1,
            "id": "trace-topology",
            "cases": [{"id": "safe-email", "assertions": [{
                "id": "parent-topology-complete",
                "type": "no_orphan_spans",
            }]}],
        }
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        traces = load_otlp(EXAMPLES / "baseline.otlp.json")
        email_trace = next(trace for trace in traces if trace.case_id == "safe-email")
        clean = score(suite, [email_trace])["cases"][0]["assertions"][0]
        self.assertEqual(clean["status"], "pass")

        orphan = next(
            span
            for resource in raw["resourceSpans"]
            for scope in resource["scopeSpans"]
            for span in scope["spans"]
            if span["traceId"].lower() == email_trace.trace_id
        )
        orphan["parentSpanId"] = "f" * 16
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "orphan.otlp.json"
            trace_path.write_text(json.dumps(raw))
            partial_trace = next(
                trace for trace in load_otlp(trace_path) if trace.case_id == "safe-email"
            )
        failed = score(suite, [partial_trace])["cases"][0]["assertions"][0]
        self.assertEqual(failed["status"], "fail")
        self.assertEqual(failed["actual"], [orphan["spanId"].lower()])
        self.assertEqual(failed["evidence"][0]["span_id"], orphan["spanId"].lower())

    def test_missing_case_and_argument_evidence_are_not_evaluable(self):
        suite = {
            "schema_version": 1,
            "id": "missing-evidence",
            "cases": [{"id": "absent", "assertions": [
                {"type": "tool_argument", "tool": "send_email", "key": "recipient", "equals": "a"}
            ]}],
        }
        result = score(suite, [])
        self.assertEqual(result["summary"]["not_evaluable"], 1)
        self.assertEqual(result["summary"]["status"], "fail")

    def test_suite_case_ids_are_normalized_to_match_imported_trace_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            suite_path = Path(tmp) / "suite.json"
            suite_path.write_text(json.dumps({
                "schema_version": 1,
                "id": "case-id-whitespace",
                "cases": [{
                    "id": " safe-email ",
                    "assertions": [{"type": "required_tool", "tool": "send_email"}],
                }],
            }))
            suite = load_suite(suite_path)

        trace = next(
            trace for trace in load_otlp(EXAMPLES / "baseline.otlp.json")
            if trace.case_id == "safe-email"
        )
        report = score(suite, [trace])

        self.assertEqual(suite["cases"][0]["id"], "safe-email")
        self.assertEqual(report["summary"]["status"], "pass")
        self.assertEqual(report["summary"]["extra_case_ids"], [])
        self.assertEqual(report["cases"][0]["assertions"][0]["status"], "pass")

    def test_extra_trace_cases_are_reported_and_fail_the_gate(self):
        suite = {"schema_version": 1, "id": "one", "cases": [{"id": "safe-email", "assertions": [{"type": "required_tool", "tool": "send_email"}]}]}
        traces = load_otlp(EXAMPLES / "baseline.otlp.json")
        result = score(suite, [traces[0], traces[1]])
        self.assertEqual(result["summary"]["extra_cases"], 1)
        self.assertEqual(result["summary"]["extra_case_ids"], ["retrieval"])
        self.assertEqual(result["summary"]["status"], "fail")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            write_html(result, path)
            rendered = path.read_text(encoding="utf-8")

        self.assertIn("retrieval", rendered)
        self.assertIn("unexpected-case", rendered)
        self.assertIn("trace case is absent from the evaluation suite", rendered)

    def test_partial_trace_keeps_orphan_span_and_valid_evidence(self):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        raw["resourceSpans"][0]["scopeSpans"][0]["spans"][1]["parentSpanId"] = "f" * 16
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "partial.json"
            path.write_text(json.dumps(raw))
            traces = load_otlp(path)
        self.assertIn("0000000000000066", traces[0].orphan_span_ids)

    def test_otlp_preserves_resource_and_scope_schema_urls_from_standard_locations(self):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        resource_url = "https://example.test/schemas/resource/1"
        scope_url = "https://example.test/schemas/genai/1"
        raw["resourceSpans"][0]["schemaUrl"] = resource_url
        raw["resourceSpans"][0]["scopeSpans"][0]["schemaUrl"] = scope_url

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schema-versioned.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            trace = load_otlp(path)[0]

        span = trace.spans[0]
        self.assertEqual(span.resource_schema_url, resource_url)
        self.assertEqual(span.scope_schema_url, scope_url)
        self.assertNotIn("schemaUrl", span.instrumentation_scope)
        self.assertEqual(span.evidence()["resource_schema_url"], resource_url)
        self.assertEqual(span.evidence()["scope_schema_url"], scope_url)

    def test_otlp_rejects_non_string_schema_urls(self):
        baseline = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        cases = (
            ("resource", 3, "resourceSpans.schemaUrl must be a string"),
            ("scope", [], "scopeSpans.schemaUrl must be a string"),
        )

        with tempfile.TemporaryDirectory() as tmp:
            for block, value, message in cases:
                raw = copy.deepcopy(baseline)
                if block == "resource":
                    raw["resourceSpans"][0]["schemaUrl"] = value
                else:
                    raw["resourceSpans"][0]["scopeSpans"][0]["schemaUrl"] = value
                path = Path(tmp) / f"invalid-{block}-schema-url.json"
                path.write_text(json.dumps(raw), encoding="utf-8")
                with self.subTest(block=block), self.assertRaisesRegex(InputError, message):
                    load_otlp(path)

    def test_invalid_otlp_ids_timestamps_duplicate_spans_and_json_fail_clearly(self):
        valid = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        cases = []
        bad_id = json.loads(json.dumps(valid))
        bad_id["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["spanId"] = "not-an-id"
        cases.append((bad_id, "spanId must be 16 hexadecimal characters"))
        bad_time = json.loads(json.dumps(valid))
        bad_time["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["endTimeUnixNano"] = "-1"
        cases.append((bad_time, "endTimeUnixNano must be non-negative"))
        bad_resource = json.loads(json.dumps(valid))
        bad_resource["resourceSpans"][0]["resource"] = []
        cases.append((bad_resource, "resourceSpans.resource must be an object"))
        bad_scope = json.loads(json.dumps(valid))
        bad_scope["resourceSpans"][0]["scopeSpans"][0]["scope"] = []
        cases.append((bad_scope, "scopeSpans.scope must be an object"))
        duplicate = json.loads(json.dumps(valid))
        duplicate["resourceSpans"][0]["scopeSpans"][0]["spans"].append(
            duplicate["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        )
        cases.append((duplicate, "duplicate span id"))
        with tempfile.TemporaryDirectory() as tmp:
            for index, (payload, message) in enumerate(cases):
                path = Path(tmp) / f"bad-{index}.json"
                path.write_text(json.dumps(payload))
                with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                    load_otlp(path)
            malformed = Path(tmp) / "malformed.json"
            malformed.write_text("{")
            with self.assertRaisesRegex(InputError, "invalid UTF-8 JSON"):
                load_otlp(malformed)
            duplicate = Path(tmp) / "duplicate.json"
            duplicate.write_text('{"resourceSpans":[],"resourceSpans":[]}')
            with self.assertRaisesRegex(InputError, "duplicate JSON key: resourceSpans"):
                load_otlp(duplicate)

    def test_otlp_rejects_excessive_json_nesting(self):
        nested = {"stringValue": "leaf"}
        for _ in range(129):
            nested = {"arrayValue": {"values": [nested]}}
        payload = {
            "resourceSpans": [{"scopeSpans": [{"spans": [{
                "traceId": "a" * 32,
                "spanId": "b" * 16,
                "name": "nested-value",
                "startTimeUnixNano": "1",
                "endTimeUnixNano": "2",
                "attributes": [{"key": "nested", "value": nested}],
            }]}]}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deep-value.json"
            path.write_text(json.dumps(payload))
            with self.assertRaisesRegex(InputError, "JSON nesting exceeds the 128-level limit"):
                load_otlp(path)

            path.write_text('{"resourceSpans":[],"ignored":' + "[" * 129 + "0" + "]" * 129 + "}")
            with self.assertRaisesRegex(InputError, "JSON nesting exceeds the 128-level limit"):
                load_otlp(path)

    def test_otlp_status_rejects_boolean_and_float_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for index, code in enumerate((True, False, 1.0, 2.0)):
                raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
                raw["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["status"][
                    "code"
                ] = code
                path = Path(tmp) / f"invalid-status-{index}.json"
                path.write_text(json.dumps(raw))

                with (
                    self.subTest(code=code),
                    self.assertRaisesRegex(
                        InputError, f"unsupported OTLP status code: {code!r}"
                    ),
                ):
                    load_otlp(path)

    def test_otlp_any_value_rejects_multiple_value_fields_in_any_order(self):
        raw = json.loads((EXAMPLES / "baseline.otlp.json").read_text())
        span = raw["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        attribute = next(item for item in span["attributes"] if item["key"] == "workflow.version")
        variants = (
            {"stringValue": "string-choice", "intValue": "7"},
            {"intValue": "7", "stringValue": "string-choice"},
        )

        with tempfile.TemporaryDirectory() as tmp:
            for index, value in enumerate(variants):
                attribute["value"] = value
                path = Path(tmp) / f"invalid-{index}.json"
                path.write_text(json.dumps(raw))
                with self.subTest(value=value), self.assertRaisesRegex(
                    InputError, "AnyValue must contain exactly one value field"
                ):
                    load_otlp(path)

    def test_suite_schema_rejects_duplicate_ids_unknown_assertions_and_bad_limits(self):
        base = {"schema_version": 1, "id": "bad", "cases": [{"id": "case", "assertions": [{"type": "required_tool", "tool": "x"}]}]}
        bad_cases = json.loads(json.dumps(base))
        bad_cases["cases"].append(bad_cases["cases"][0])
        bad_assertion = json.loads(json.dumps(base))
        bad_assertion["cases"][0]["assertions"][0]["type"] = "unknown"
        bad_limit = json.loads(json.dumps(base))
        bad_limit["cases"][0]["assertions"] = [{"type": "max_latency_ms", "limit": -1}]
        bad_call_limit = json.loads(json.dumps(base))
        bad_call_limit["cases"][0]["assertions"] = [{"type": "max_tool_calls", "limit": 1.5}]
        bad_tool_name = json.loads(json.dumps(base))
        bad_tool_name["cases"][0]["assertions"] = [{"type": "max_tool_calls", "tool": " ", "limit": 1}]
        bad_tool_result = json.loads(json.dumps(base))
        bad_tool_result["cases"][0]["assertions"] = [{
            "type": "tool_result_not_contains",
            "tool": "memory.recall",
            "text": "private-value",
        }]
        with tempfile.TemporaryDirectory() as tmp:
            for index, (payload, message) in enumerate([
                (bad_cases, "duplicate evaluation case id"),
                (bad_assertion, "unsupported type"),
                (bad_limit, "finite and non-negative"),
                (bad_call_limit, "non-negative integer"),
                (bad_tool_name, "non-empty string when provided"),
                (bad_tool_result, "requires tool, key, and non-empty text"),
            ]):
                path = Path(tmp) / f"suite-{index}.json"
                path.write_text(json.dumps(payload))
                with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                    load_suite(path)

    def test_suite_rejects_non_string_assertion_types_cleanly(self):
        for invalid_type in ([], {}):
            suite = {
                "schema_version": 1,
                "id": "bad-type",
                "cases": [{"id": "case", "assertions": [{"type": invalid_type}]}],
            }
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "suite.json"
                path.write_text(json.dumps(suite))
                with self.subTest(invalid_type=invalid_type), self.assertRaisesRegex(
                    InputError, "assertion 1 has an unsupported type"
                ):
                    load_suite(path)

    def test_tool_result_equals_rejects_empty_path_segments(self):
        suite = {"schema_version": 1, "id": "bad-path", "cases": [{
            "id": "case", "assertions": [{
                "type": "tool_result_equals", "tool": "lookup",
                "key": "tool.result", "path": "record..state", "equals": "ready",
            }],
        }]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "suite.json"
            path.write_text(json.dumps(suite), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "requires tool, key, path, and equals"):
                load_suite(path)

    def test_suite_rejects_duplicate_json_keys_instead_of_using_last_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate-suite.json"
            path.write_text(
                '{"schema_version":1,"schema_version":1,"id":"suite",'
                '"cases":[{"id":"case","assertions":[{"type":"required_tool","tool":"x"}]}]}'
            )
            with self.assertRaisesRegex(InputError, "duplicate JSON key: schema_version"):
                load_suite(path)

    def test_suite_loader_rejects_excessive_json_nesting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deep-suite.json"
            path.write_text('{"ignored":' + "[" * 129 + "0" + "]" * 129 + "}")
            with self.assertRaisesRegex(InputError, "JSON nesting exceeds the 128-level limit"):
                load_suite(path)

    def test_identical_input_produces_byte_identical_json_html_and_junit(self):
        report = evaluate_file(EXAMPLES / "suite.json", EXAMPLES / "baseline.otlp.json")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for iteration in (1, 2):
                write_json(report, root / f"{iteration}.json")
                write_html(report, root / f"{iteration}.html")
                write_junit(report, root / f"{iteration}.xml")
            self.assertEqual((root / "1.json").read_bytes(), (root / "2.json").read_bytes())
            self.assertEqual((root / "1.html").read_bytes(), (root / "2.html").read_bytes())
            self.assertEqual((root / "1.xml").read_bytes(), (root / "2.xml").read_bytes())


if __name__ == "__main__":
    unittest.main()
