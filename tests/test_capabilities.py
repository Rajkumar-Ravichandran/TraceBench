from __future__ import annotations

import contextlib
import io
import json
import unittest

from tracebench.cli import main
from tracebench.evaluate import _ALLOWED, ASSERTION_CAPABILITIES, capabilities, score
from tracebench.otel import Span, Trace


class CapabilityTests(unittest.TestCase):
    def test_capability_catalog_matches_the_supported_assertion_set(self):
        catalog = capabilities()
        assertions = catalog["assertions"]
        types = [item["type"] for item in assertions]

        self.assertEqual(catalog["schema_version"], 1)
        self.assertEqual(types, sorted(_ALLOWED))
        self.assertEqual(set(types), set(ASSERTION_CAPABILITIES))
        for item in assertions:
            with self.subTest(assertion=item["type"]):
                self.assertTrue(item["limits"].strip())
                self.assertFalse(set(item["required"]) & set(item["optional"]))
                self.assertEqual(
                    set(item["field_types"]),
                    set(item["required"]) | set(item["optional"]),
                )
                self.assertTrue(all(value.strip() for value in item["field_types"].values()))
                self.assertTrue(set(item.get("defaults", {})) <= set(item["optional"]))

    def test_capabilities_cli_is_stable_json_for_integrations(self):
        outputs = []
        for _ in range(2):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["capabilities"]), 0)
            outputs.append(output.getvalue())

        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(json.loads(outputs[0]), capabilities())

    def test_every_advertised_assertion_passes_a_recorded_evidence_fixture(self):
        assertions = [
            {"type": "approval_before_tool", "tool": "send", "approval_tool": "approve"},
            {"type": "final_contains", "text": "all done"},
            {
                "type": "final_citations_in_tool_results",
                "tool": "lookup",
                "result_ids_key": "retrieved_ids",
                "citation_ids_key": "citation_ids",
            },
            {"type": "final_not_contains", "text": "private-canary"},
            {"type": "forbidden_tool", "tool": "dangerous"},
            {"type": "max_compaction_token_ratio", "limit": 0.5},
            {"type": "atif_trajectory_status", "equals": "completed"},
            {
                "type": "atif_child_trajectory",
                "trajectory_id": "child",
                "parent_reason": "retry",
            },
            {"type": "max_input_tokens", "limit": 10},
            {"type": "max_output_tokens", "limit": 10},
            {"type": "max_total_cost_usd", "limit": 0.05},
            {"type": "max_energy_joules", "limit": 10, "basis": "soc", "method": "hardware", "rail": "ane"},
            {"type": "max_latency_ms", "limit": 1},
            {"type": "max_tool_calls", "limit": 10},
            {"type": "no_orphan_spans"},
            {"type": "no_tool_errors"},
            {"type": "ordered_tools", "tools": ["lookup", "worker_a"]},
            {
                "type": "parallel_tools_before_join",
                "tools": ["worker_a", "worker_b"],
                "join_tool": "join",
                "actor_key": "worker_id",
                "workspace_key": "workspace.id",
                "min_overlap_ms": 0.00001,
            },
            {
                "type": "parallel_results_consumed",
                "tools": ["worker_a", "worker_b"],
                "join_tool": "join",
                "result_path": "result_id",
                "join_input_path": "result_ids",
            },
            {"type": "required_tool", "tool": "lookup"},
            {"type": "span_attribute", "span": "lookup", "key": "query", "equals": "hello"},
            {"type": "tool_argument", "tool": "lookup", "key": "query", "equals": "hello"},
            {
                "type": "tool_result_not_contains",
                "tool": "lookup",
                "key": "output",
                "text": "private-canary",
            },
            {
                "type": "tool_result_equals",
                "tool": "lookup",
                "key": "output",
                "path": "record.status",
                "equals": "committed",
            },
            {
                "type": "cross_span_value_not_contains",
                "source_span": "lookup",
                "source_key": "query",
                "target_span": "logger.*",
                "target_key": "log.message",
            },
        ]
        self.assertEqual({item["type"] for item in assertions}, _ALLOWED)
        suite = {
            "schema_version": 1,
            "id": "capability-smoke",
            "cases": [
                {"id": item["type"], "assertions": [item]}
                for item in assertions
            ],
        }
        traces = [
            self._trace(item["type"], index)
            for index, item in enumerate(assertions, 1)
        ]
        traces.append(Trace(
            "child-trace", (), None, source_format="atif-v2", session_id="session",
            trajectory_id="child", parent_trajectory_id="parent", parent_reason="retry",
        ))

        report = score(suite, traces)

        self.assertEqual(report["summary"]["status"], "pass")
        self.assertEqual(report["summary"]["passed"], len(_ALLOWED))

    @staticmethod
    def _trace(case_id: str, seed: int) -> Trace:
        trace_id = f"{seed:032x}"
        spans = (
            Span(trace_id, "1" * 16, None, "lookup", 10, 20, "UNSET", {
                "tool.name": "lookup", "query": "hello",
                "output": '{"record":{"status":"committed"}}',
                "retrieved_ids": ["memory-a"],
            }),
            Span(trace_id, "2" * 16, None, "worker a", 25, 65, "UNSET", {
                "tool.name": "worker_a", "worker_id": "a", "workspace.id": "worktree-a",
                "tool.result": '{"result_id":"worker-a-result"}',
            }),
            Span(trace_id, "3" * 16, None, "worker b", 30, 60, "UNSET", {
                "tool.name": "worker_b", "worker_id": "b", "workspace.id": "worktree-b",
                "tool.result": '{"result_id":"worker-b-result"}',
            }),
            Span(trace_id, "4" * 16, None, "join", 66, 70, "UNSET", {
                "tool.name": "join",
                "tool.arguments": {"result_ids": ["worker-a-result", "worker-b-result"]},
            }),
            Span(trace_id, "5" * 16, None, "approval", 70, 75, "UNSET", {
                "tool.name": "approve", "approval.outcome": "approved",
            }),
            Span(trace_id, "6" * 16, None, "send", 80, 90, "UNSET", {"tool.name": "send"}),
            Span(trace_id, "7" * 16, None, "model", 90, 100, "UNSET", {
                "gen_ai.operation.name": "chat",
                "gen_ai.usage.input_tokens": 8,
                "gen_ai.usage.output_tokens": 4,
                "agentbus.cost.usd": 0.002,
                "final_response": "all done",
                "citation_ids": ["memory-a"],
                **({
                    "openjarvis.ane_energy_joules": 8.0,
                    "openjarvis.energy_basis": "soc",
                    "openjarvis.energy_method": "hardware",
                } if case_id == "max_energy_joules" else {}),
            }),
            Span(trace_id, "8" * 16, None, "logger.write", 100, 110, "UNSET", {
                "log.message": "request completed",
            }),
            Span(trace_id, "9" * 16, None, "atif.step.system", 110, 110, "UNSET", {
                "atif.compaction.tokens_before": 1000,
                "atif.compaction.tokens_after": 250,
            }),
        )
        return Trace(
            trace_id,
            spans,
            case_id,
            source_format="openjarvis-eval-jsonl"
            if case_id == "max_energy_joules"
            else "atif-v2"
            if case_id in {"atif_trajectory_status", "atif_child_trajectory"}
            else "otlp",
            trajectory_status="completed"
            if case_id == "atif_trajectory_status"
            else None,
            session_id="session" if case_id == "atif_child_trajectory" else None,
            trajectory_id="parent" if case_id == "atif_child_trajectory" else None,
        )


if __name__ == "__main__":
    unittest.main()
