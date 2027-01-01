"""Integration docs stay aligned with portable-discover smoke CASES."""

from __future__ import annotations

import unittest
from pathlib import Path

from tests.test_portfolio_discover_smoke import EXPECTED_DISCOVER_IMPORTERS

ROOT = Path(__file__).resolve().parents[1]

# Locked for portfolio_weekly_tick.sh (unittest tests.test_integrations_doc_importer_count).
EXPECTED_INTEGRATION_DOC_TEST_METHODS = 481
EXPECTED_HUB_TREND_COMPOSE_GUIDES = 165
EXPECTED_HUB_MANIFEST_SKETCHES = 175


class IntegrationsDocImporterCountTests(unittest.TestCase):
    def test_integration_doc_test_method_count(self) -> None:
        names = [
            name
            for name in dir(IntegrationsDocImporterCountTests)
            if name.startswith("test_")
            and callable(getattr(IntegrationsDocImporterCountTests, name))
        ]
        self.assertEqual(len(names), EXPECTED_INTEGRATION_DOC_TEST_METHODS)

    def test_docs_do_not_recommend_github_workflows(self) -> None:
        docs = [ROOT / "README.md", *sorted((ROOT / "integrations").glob("*.md"))]
        references = [
            f"{path.relative_to(ROOT)}:{line_number}"
            for path in docs
            for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
            if ".github/workflows/" in line.casefold()
        ]
        self.assertEqual(references, [])
    def test_terminal_bench_compose_portable_count(self) -> None:
        text = (ROOT / "integrations" / "TERMINAL_BENCH_COMPOSE.md").read_text(encoding="utf-8")
        self.assertIn(f"({EXPECTED_DISCOVER_IMPORTERS})", text)
        self.assertNotIn("(17)", text)

    def test_portable_discover_readme_footer_count(self) -> None:
        text = (ROOT / "examples" / "portable-discover" / "README.md").read_text(encoding="utf-8")
        self.assertIn(str(EXPECTED_DISCOVER_IMPORTERS), text)

    def test_portfolio_evals_smoke_comment_count(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_EVALS.md").read_text(encoding="utf-8")
        self.assertIn(str(EXPECTED_DISCOVER_IMPORTERS), text)
        self.assertNotIn("22 discover sketches", text)

    def test_portfolio_evals_hub_compose_catalog(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_EVALS.md").read_text(encoding="utf-8")
        self.assertIn("DISCOVER_COMPOSE_CATALOG", text)
        self.assertIn(f"**{EXPECTED_HUB_TREND_COMPOSE_GUIDES}** trend", text)
        self.assertIn(f"**{EXPECTED_HUB_MANIFEST_SKETCHES}** sketch", text)
        self.assertIn("**4** portfolio", text)
        self.assertIn("DISCOVER_SHIP_MANIFEST_INDEX", text)
        self.assertIn("portfolio_goal_verify.sh", text)
        self.assertIn("TRACERECHECK_DISCOVER.md", text)

    def test_portfolio_relai_stack_lists_resolvelab(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("resolvelab-discover-import", text)

    def test_portfolio_relai_stack_lists_tracely(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("tracely-discover-import", text)

    def test_portfolio_relai_stack_lists_evalview(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("evalview-discover-import", text)

    def test_tracely_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "TRACELY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("tracely-discover-import", text)

    def test_tracerecheck_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "TRACERECHECK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("tracerecheck-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_tracerecheck(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("tracerecheck-discover-import", text)

    def test_tracerecheck_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TRACERECHECK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("TRACERECHECK_DISCOVER_COMPOSE.md", text)

    def test_aec_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AEC_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("aec-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_aec(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("aec-discover-import", text)

    def test_aec_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AEC_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AEC_DISCOVER_COMPOSE.md", text)

    def test_teb_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "TEB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("teb-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_teb(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("teb-discover-import", text)

    def test_teb_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TEB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("TEB_DISCOVER_COMPOSE.md", text)

    def test_waza_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "WAZA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("waza-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_waza(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("waza-discover-import", text)

    def test_waza_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "WAZA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("WAZA_DISCOVER_COMPOSE.md", text)

    def test_kitaru_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "KITARU_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("kitaru-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_kitaru(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("kitaru-discover-import", text)

    def test_kitaru_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "KITARU_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("KITARU_DISCOVER_COMPOSE.md", text)

    def test_vercel_agent_eval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "VERCEL_AGENT_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("vercel-agent-eval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_vercel_agent_eval(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("vercel-agent-eval-discover-import", text)

    def test_vercel_agent_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "VERCEL_AGENT_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("VERCEL_AGENT_EVAL_DISCOVER_COMPOSE.md", text)

    def test_parsebench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PARSEBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("parsebench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_parsebench(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("parsebench-discover-import", text)

    def test_parsebench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PARSEBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PARSEBENCH_DISCOVER_COMPOSE.md", text)

    def test_strands_eval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "STRANDS_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("strands-eval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_strands_eval(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("strands-eval-discover-import", text)

    def test_strands_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "STRANDS_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("STRANDS_EVAL_DISCOVER_COMPOSE.md", text)

    def test_roller_bench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ROLLER_BENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("roller-bench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_roller_bench(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("roller-bench-discover-import", text)

    def test_roller_bench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ROLLER_BENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ROLLER_BENCH_DISCOVER_COMPOSE.md", text)

    def test_assert_eval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ASSERT_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("assert-eval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_assert_eval(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("assert-eval-discover-import", text)

    def test_assert_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ASSERT_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ASSERT_EVAL_DISCOVER_COMPOSE.md", text)

    def test_waku_gate_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "WAKU_GATE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("waku-gate-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_waku_gate(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("waku-gate-discover-import", text)

    def test_waku_gate_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "WAKU_GATE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("WAKU_GATE_DISCOVER_COMPOSE.md", text)

    def test_hindsight_session_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "HINDSIGHT_SESSION_DISCOVER.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("hindsight-session-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_hindsight_session(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("hindsight-session-discover-import", text)

    def test_hindsight_session_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "HINDSIGHT_SESSION_DISCOVER.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("HINDSIGHT_SESSION_DISCOVER_COMPOSE.md", text)

    def test_safelabs_eval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SAFELABS_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("safelabs-eval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_safelabs_eval(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("safelabs-eval-discover-import", text)

    def test_safelabs_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SAFELABS_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SAFELABS_EVAL_DISCOVER_COMPOSE.md", text)

    def test_clawprobench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CLAWPROBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("clawprobench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_clawprobench(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("clawprobench-discover-import", text)

    def test_clawprobench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CLAWPROBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CLAWPROBENCH_DISCOVER_COMPOSE.md", text)

    def test_agentdojo_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTDOJO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agentdojo-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agentdojo(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agentdojo-discover-import", text)

    def test_agentdojo_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTDOJO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTDOJO_DISCOVER_COMPOSE.md", text)

    def test_pinchbench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PINCHBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("pinchbench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_pinchbench(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("pinchbench-discover-import", text)

    def test_pinchbench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PINCHBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PINCHBENCH_DISCOVER_COMPOSE.md", text)

    def test_seclaw_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SECLAW_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("seclaw-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_seclaw(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("seclaw-discover-import", text)

    def test_seclaw_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SECLAW_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SECLAW_DISCOVER_COMPOSE.md", text)

    def test_adr_detector_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ADR_DETECTOR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("adr-detector-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_adr_detector(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("adr-detector-discover-import", text)

    def test_adr_detector_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ADR_DETECTOR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ADR_DETECTOR_DISCOVER_COMPOSE.md", text)

    def test_kevlar_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "KEVLAR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("kevlar-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_kevlar(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("kevlar-discover-import", text)

    def test_kevlar_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "KEVLAR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("KEVLAR_DISCOVER_COMPOSE.md", text)

    def test_agent_eval_loop_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENT_EVAL_LOOP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agent-eval-loop-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agent_eval_loop(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agent-eval-loop-discover-import", text)

    def test_agent_eval_loop_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENT_EVAL_LOOP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENT_EVAL_LOOP_DISCOVER_COMPOSE.md", text)

    def test_adr_bench_run_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ADR_BENCH_RUN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("adr-bench-run-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_adr_bench_run(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("adr-bench-run-discover-import", text)

    def test_adr_bench_run_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ADR_BENCH_RUN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ADR_BENCH_RUN_DISCOVER_COMPOSE.md", text)

    def test_aicgseceval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AICGSECEVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("aicgseceval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_aicgseceval(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("aicgseceval-discover-import", text)

    def test_aicgseceval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AICGSECEVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AICGSECEVAL_DISCOVER_COMPOSE.md", text)

    def test_cyberplayground_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CYBERPLAYGROUND_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("cyberplayground-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_cyberplayground(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("cyberplayground-discover-import", text)

    def test_cyberplayground_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CYBERPLAYGROUND_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CYBERPLAYGROUND_DISCOVER_COMPOSE.md", text)

    def test_cyberplayground_web_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CYBERPLAYGROUND_WEB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("cyberplayground-web-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_cyberplayground_web(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("cyberplayground-web-discover-import", text)

    def test_cyberplayground_web_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CYBERPLAYGROUND_WEB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CYBERPLAYGROUND_WEB_DISCOVER_COMPOSE.md", text)

    def test_skillsbench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SKILLSBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("skillsbench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_skillsbench(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("skillsbench-discover-import", text)

    def test_skillsbench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SKILLSBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SKILLSBENCH_DISCOVER_COMPOSE.md", text)

    def test_futureagi_discover_integration_and_portfolio_links(self) -> None:
        text = (ROOT / "integrations" / "FUTUREAGI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("futureagi-discover-import", text)
        self.assertIn("discover-ship-gate", text)
        self.assertIn("FUTUREAGI_DISCOVER_COMPOSE.md", text)
        portfolio = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("futureagi-discover-import", portfolio)

    def test_nemogym_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "NEMOGYM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("nemogym-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_nemogym(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("nemogym-discover-import", text)

    def test_nemogym_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "NEMOGYM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("NEMOGYM_DISCOVER_COMPOSE.md", text)

    def test_agentenv_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTENV_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agentenv-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agentenv(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agentenv-discover-import", text)

    def test_agentenv_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTENV_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTENV_DISCOVER_COMPOSE.md", text)

    def test_clawbench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CLAWBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("clawbench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_clawbench(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("clawbench-discover-import", text)

    def test_clawbench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CLAWBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CLAWBENCH_DISCOVER_COMPOSE.md", text)

    def test_pandaprobe_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PANDAPROBE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("pandaprobe-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_pandaprobe(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("pandaprobe-discover-import", text)

    def test_pandaprobe_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PANDAPROBE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PANDAPROBE_DISCOVER_COMPOSE.md", text)

    def test_traceroot_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "TRACEROOT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("traceroot-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_traceroot(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("traceroot-discover-import", text)

    def test_traceroot_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TRACEROOT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("TRACEROOT_DISCOVER_COMPOSE.md", text)

    def test_agentstrace_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTSTRACE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agentstrace-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agentstrace(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agentstrace-discover-import", text)

    def test_agentstrace_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTSTRACE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTSTRACE_DISCOVER_COMPOSE.md", text)

    def test_agentrail_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTRAIL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agentrail-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agentrail(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agentrail-discover-import", text)

    def test_agentrail_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTRAIL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTRAIL_DISCOVER_COMPOSE.md", text)

    def test_noca_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "NOCA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("noca-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_noca_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("noca-discover-import", text)

    def test_noca_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "NOCA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("NOCA_DISCOVER_COMPOSE.md", text)

    def test_harness2_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "HARNESS2_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("harness2-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_harness2_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("harness2-discover-import", text)

    def test_harness2_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "HARNESS2_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("HARNESS2_DISCOVER_COMPOSE.md", text)

    def test_shannon_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SHANNON_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("shannon-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_shannon_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("shannon-discover-import", text)

    def test_shannon_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SHANNON_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SHANNON_DISCOVER_COMPOSE.md", text)

    def test_websitebench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "WEBSITEBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("websitebench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_websitebench_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("websitebench-discover-import", text)

    def test_websitebench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "WEBSITEBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("WEBSITEBENCH_DISCOVER_COMPOSE.md", text)

    def test_ifixai_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "IFIXAI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ifixai-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_ifixai_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("ifixai-discover-import", text)

    def test_ifixai_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "IFIXAI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("IFIXAI_DISCOVER_COMPOSE.md", text)

    def test_mlebench_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MLEBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("mlebench-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_mlebench_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("mlebench-discover-import", text)

    def test_mlebench_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MLEBENCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MLEBENCH_DISCOVER_COMPOSE.md", text)

    def test_verifiers_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "VERIFIERS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("verifiers-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_verifiers_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("verifiers-discover-import", text)

    def test_verifiers_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "VERIFIERS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("VERIFIERS_DISCOVER_COMPOSE.md", text)

    def test_giskard_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "GISKARD_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("giskard-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_giskard_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("giskard-discover-import", text)

    def test_giskard_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "GISKARD_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("GISKARD_DISCOVER_COMPOSE.md", text)

    def test_agent_learning_simulation_report_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENT_LEARNING_SIMULATION_REPORT.md").read_text(encoding="utf-8")
        self.assertIn("agent-learning-report-import", text)
        self.assertIn("futureagi.simulation-report.v1", text)
        self.assertIn("does not score agent quality", text)

    def test_agent_learning_run_v1_import_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENT_LEARNING_RUN_IMPORT.md").read_text(encoding="utf-8")
        self.assertIn("agent-learning-run-import", text)
        self.assertIn("agent-learning.run.v1", text)
        self.assertIn("does not independently evaluate agent quality", text)

    def test_portfolio_relai_stack_excludes_agent_learning_audit(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertNotIn("agent-learning-report-import", text)

    def test_agent_learning_audit_is_not_in_portable_discover_catalog(self) -> None:
        text = (ROOT / "examples" / "portable-discover" / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("agent-learning-report-import", text)

    def test_langfuse_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LANGFUSE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("langfuse-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_langfuse_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("langfuse-discover-import", text)

    def test_langfuse_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANGFUSE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANGFUSE_DISCOVER_COMPOSE.md", text)

    def test_opik_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OPIK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("opik-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_opik_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("opik-discover-import", text)

    def test_opik_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OPIK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OPIK_DISCOVER_COMPOSE.md", text)

    def test_langwatch_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LANGWATCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("langwatch-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_langwatch_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("langwatch-discover-import", text)

    def test_langwatch_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANGWATCH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANGWATCH_DISCOVER_COMPOSE.md", text)

    def test_phoenix_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PHOENIX_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("phoenix-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_phoenix_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("phoenix-discover-import", text)

    def test_phoenix_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PHOENIX_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PHOENIX_DISCOVER_COMPOSE.md", text)

    def test_deepeval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "DEEPEVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("deepeval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_deepeval_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("deepeval-discover-import", text)

    def test_deepeval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DEEPEVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DEEPEVAL_DISCOVER_COMPOSE.md", text)

    def test_trulens_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "TRULENS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("trulens-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_trulens_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("trulens-discover-import", text)

    def test_trulens_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TRULENS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("TRULENS_DISCOVER_COMPOSE.md", text)

    def test_openlit_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OPENLIT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("openlit-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_openlit_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("openlit-discover-import", text)

    def test_openlit_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OPENLIT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OPENLIT_DISCOVER_COMPOSE.md", text)

    def test_mlflow_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MLFLOW_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("mlflow-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_mlflow_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("mlflow-discover-import", text)

    def test_mlflow_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MLFLOW_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MLFLOW_DISCOVER_COMPOSE.md", text)

    def test_laminar_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LAMINAR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("laminar-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_laminar_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("laminar-discover-import", text)

    def test_laminar_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LAMINAR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LAMINAR_DISCOVER_COMPOSE.md", text)

    def test_helicone_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "HELICONE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("helicone-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_helicone_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("helicone-discover-import", text)

    def test_helicone_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "HELICONE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("HELICONE_DISCOVER_COMPOSE.md", text)

    def test_autoevals_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AUTOEVALS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("autoevals-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_autoevals_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("autoevals-discover-import", text)

    def test_autoevals_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AUTOEVALS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AUTOEVALS_DISCOVER_COMPOSE.md", text)

    def test_langsmith_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LANGSMITH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("langsmith-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_langsmith_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("langsmith-discover-import", text)

    def test_langsmith_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANGSMITH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANGSMITH_DISCOVER_COMPOSE.md", text)

    def test_ragas_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "RAGAS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ragas-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_ragas_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("ragas-discover-import", text)

    def test_ragas_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "RAGAS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("RAGAS_DISCOVER_COMPOSE.md", text)

    def test_promptfoo_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PROMPTFOO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("promptfoo-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_promptfoo_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("promptfoo-discover-import", text)

    def test_promptfoo_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PROMPTFOO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PROMPTFOO_DISCOVER_COMPOSE.md", text)

    def test_judgeval_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "JUDGEVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("judgeval-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_judgeval_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("judgeval-discover-import", text)

    def test_judgeval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "JUDGEVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("JUDGEVAL_DISCOVER_COMPOSE.md", text)

    def test_openllmetry_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OPENLLMETRY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("openllmetry-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_openllmetry_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("openllmetry-discover-import", text)

    def test_openllmetry_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OPENLLMETRY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OPENLLMETRY_DISCOVER_COMPOSE.md", text)

    def test_weave_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "WEAVE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("weave-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_weave_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("weave-discover-import", text)

    def test_weave_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "WEAVE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("WEAVE_DISCOVER_COMPOSE.md", text)

    def test_litellm_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LITELLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("litellm-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_litellm_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("litellm-discover-import", text)

    def test_litellm_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LITELLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LITELLM_DISCOVER_COMPOSE.md", text)

    def test_garak_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "GARAK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("garak-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_garak_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("garak-discover-import", text)

    def test_garak_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "GARAK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("GARAK_DISCOVER_COMPOSE.md", text)

    def test_portkey_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PORTKEY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("portkey-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_portkey_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("portkey-discover-import", text)

    def test_portkey_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PORTKEY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PORTKEY_DISCOVER_COMPOSE.md", text)

    def test_agenta_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agenta-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agenta_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agenta-discover-import", text)

    def test_agenta_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTA_DISCOVER_COMPOSE.md", text)

    def test_evidently_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "EVIDENTLY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("evidently-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_evidently_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("evidently-discover-import", text)

    def test_evidently_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "EVIDENTLY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("EVIDENTLY_DISCOVER_COMPOSE.md", text)

    def test_openai_evals_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OPENAI_EVALS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("openai-evals-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_openai_evals_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("openai-evals-discover-import", text)

    def test_openai_evals_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OPENAI_EVALS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OPENAI_EVALS_DISCOVER_COMPOSE.md", text)

    def test_lm_eval_harness_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LM_EVAL_HARNESS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("lm-eval-harness-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_lm_eval_harness_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("lm-eval-harness-discover-import", text)

    def test_lm_eval_harness_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LM_EVAL_HARNESS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LM_EVAL_HARNESS_DISCOVER_COMPOSE.md", text)

    def test_evalscope_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "EVALSCOPE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("evalscope-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_evalscope_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("evalscope-discover-import", text)

    def test_evalscope_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "EVALSCOPE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("EVALSCOPE_DISCOVER_COMPOSE.md", text)

    def test_routellm_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ROUTELLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("routellm-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_routellm_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("routellm-discover-import", text)

    def test_routellm_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ROUTELLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ROUTELLM_DISCOVER_COMPOSE.md", text)

    def test_ragaai_catalyst_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "RAGAAI_CATALYST_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ragaai-catalyst-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_ragaai_catalyst_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("ragaai-catalyst-discover-import", text)

    def test_ragaai_catalyst_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "RAGAAI_CATALYST_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("RAGAAI_CATALYST_DISCOVER_COMPOSE.md", text)

    def test_agno_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGNO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agno-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agno_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agno-discover-import", text)

    def test_agno_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGNO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGNO_DISCOVER_COMPOSE.md", text)

    def test_pydantic_ai_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PYDANTIC_AI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("pydantic-ai-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_pydantic_ai_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("pydantic-ai-discover-import", text)

    def test_pydantic_ai_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PYDANTIC_AI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PYDANTIC_AI_DISCOVER_COMPOSE.md", text)

    def test_smolagents_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SMOLAGENTS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("smolagents-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_smolagents_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("smolagents-discover-import", text)

    def test_smolagents_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SMOLAGENTS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SMOLAGENTS_DISCOVER_COMPOSE.md", text)

    def test_browserbase_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "BROWSERBASE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("browserbase-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_browserbase_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("browserbase-discover-import", text)

    def test_browserbase_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BROWSERBASE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BROWSERBASE_DISCOVER_COMPOSE.md", text)

    def test_browser_use_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "BROWSER_USE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("browser-use-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_browser_use_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("browser-use-discover-import", text)

    def test_browser_use_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BROWSER_USE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BROWSER_USE_DISCOVER_COMPOSE.md", text)

    def test_crewai_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CREWAI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("crewai-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_crewai_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("crewai-discover-import", text)

    def test_crewai_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CREWAI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CREWAI_DISCOVER_COMPOSE.md", text)

    def test_langgraph_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LANGGRAPH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("langgraph-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_langgraph_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("langgraph-discover-import", text)

    def test_langgraph_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANGGRAPH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANGGRAPH_DISCOVER_COMPOSE.md", text)

    def test_autogen_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AUTOGEN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("autogen-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_autogen_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("autogen-discover-import", text)

    def test_autogen_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AUTOGEN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AUTOGEN_DISCOVER_COMPOSE.md", text)

    def test_llama_index_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LLAMA_INDEX_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("llama-index-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_llama_index_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("llama-index-discover-import", text)

    def test_llama_index_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LLAMA_INDEX_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LLAMA_INDEX_DISCOVER_COMPOSE.md", text)

    def test_llamaparse_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LLAMAPARSE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("llamaparse-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_llamaparse_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("llamaparse-discover-import", text)

    def test_llamaparse_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LLAMAPARSE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LLAMAPARSE_DISCOVER_COMPOSE.md", text)

    def test_pathway_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PATHWAY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("pathway-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_pathway_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("pathway-discover-import", text)

    def test_pathway_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PATHWAY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PATHWAY_DISCOVER_COMPOSE.md", text)

    def test_docling_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "DOCLING_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("docling-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_docling_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("docling-discover-import", text)

    def test_docling_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DOCLING_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DOCLING_DISCOVER_COMPOSE.md", text)

    def test_mineru_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MINERU_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("mineru-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_marker_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MARKER_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("marker-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_marker_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("marker-discover-import", text)

    def test_marker_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MARKER_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MARKER_DISCOVER_COMPOSE.md", text)

    def test_skyvern_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SKYVERN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("skyvern-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_skyvern_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("skyvern-discover-import", text)

    def test_skyvern_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SKYVERN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SKYVERN_DISCOVER_COMPOSE.md", text)

    def test_surya_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SURYA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("surya-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_surya_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("surya-discover-import", text)

    def test_surya_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SURYA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SURYA_DISCOVER_COMPOSE.md", text)

    def test_olmocr_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OLMOCR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("olmocr-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_olmocr_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("olmocr-discover-import", text)

    def test_olmocr_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OLMOCR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OLMOCR_DISCOVER_COMPOSE.md", text)

    def test_paddleocr_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "PADDLEOCR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("paddleocr-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_paddleocr_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("paddleocr-discover-import", text)

    def test_paddleocr_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "PADDLEOCR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("PADDLEOCR_DISCOVER_COMPOSE.md", text)

    def test_nougat_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "NOUGAT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("nougat-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_nougat_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("nougat-discover-import", text)

    def test_nougat_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "NOUGAT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("NOUGAT_DISCOVER_COMPOSE.md", text)

    def test_deepseek_ocr_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "DEEPSEEK_OCR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("deepseek-ocr-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_deepseek_ocr_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("deepseek-ocr-discover-import", text)

    def test_deepseek_ocr_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DEEPSEEK_OCR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DEEPSEEK_OCR_DISCOVER_COMPOSE.md", text)

    def test_fastmcp_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "FASTMCP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("fastmcp-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_fastmcp_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("fastmcp-discover-import", text)

    def test_fastmcp_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "FASTMCP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("FASTMCP_DISCOVER_COMPOSE.md", text)

    def test_openhands_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OPENHANDS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("openhands-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_openhands_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("openhands-discover-import", text)

    def test_openhands_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OPENHANDS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OPENHANDS_DISCOVER_COMPOSE.md", text)

    def test_camel_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CAMEL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("camel-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_camel_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("camel-discover-import", text)

    def test_camel_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CAMEL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CAMEL_DISCOVER_COMPOSE.md", text)

    def test_a2a_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "A2A_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("a2a-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_a2a_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("a2a-discover-import", text)

    def test_a2a_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "A2A_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("A2A_DISCOVER_COMPOSE.md", text)

    def test_adk_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ADK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("adk-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_adk_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("adk-discover-import", text)

    def test_adk_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ADK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ADK_DISCOVER_COMPOSE.md", text)

    def test_mastra_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MASTRA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("mastra-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_mastra_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("mastra-discover-import", text)

    def test_mastra_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MASTRA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MASTRA_DISCOVER_COMPOSE.md", text)

    def test_beeai_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "BEEAI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("beeai-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_beeai_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("beeai-discover-import", text)

    def test_beeai_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BEEAI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BEEAI_DISCOVER_COMPOSE.md", text)

    def test_agentscope_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTSCOPE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agentscope-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agentscope_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agentscope-discover-import", text)

    def test_agentscope_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTSCOPE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTSCOPE_DISCOVER_COMPOSE.md", text)

    def test_atomic_agents_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ATOMIC_AGENTS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("atomic-agents-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_atomic_agents_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("atomic-agents-discover-import", text)

    def test_atomic_agents_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ATOMIC_AGENTS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ATOMIC_AGENTS_DISCOVER_COMPOSE.md", text)

    def test_swarms_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SWARMS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("swarms-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_swarms_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("swarms-discover-import", text)

    def test_swarms_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SWARMS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SWARMS_DISCOVER_COMPOSE.md", text)

    def test_controlflow_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CONTROLFLOW_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("controlflow-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_controlflow_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("controlflow-discover-import", text)

    def test_controlflow_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CONTROLFLOW_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CONTROLFLOW_DISCOVER_COMPOSE.md", text)

    def test_agent_framework_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENT_FRAMEWORK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agent-framework-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agent_framework_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agent-framework-discover-import", text)

    def test_agent_framework_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENT_FRAMEWORK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENT_FRAMEWORK_DISCOVER_COMPOSE.md", text)

    def test_composio_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "COMPOSIO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("composio-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_composio_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("composio-discover-import", text)

    def test_composio_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "COMPOSIO_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("COMPOSIO_DISCOVER_COMPOSE.md", text)

    def test_e2b_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "E2B_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("e2b-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_e2b_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("e2b-discover-import", text)

    def test_e2b_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "E2B_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("E2B_DISCOVER_COMPOSE.md", text)

    def test_daytona_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "DAYTONA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("daytona-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_daytona_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("daytona-discover-import", text)

    def test_daytona_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DAYTONA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DAYTONA_DISCOVER_COMPOSE.md", text)

    def test_modal_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MODAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("modal-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_modal_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("modal-discover-import", text)

    def test_modal_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MODAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MODAL_DISCOVER_COMPOSE.md", text)

    def test_agentops_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "AGENTOPS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("agentops-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_agentops_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("agentops-discover-import", text)

    def test_agentops_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTOPS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("AGENTOPS_DISCOVER_COMPOSE.md", text)

    def test_runpod_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "RUNPOD_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("runpod-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_runpod_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("runpod-discover-import", text)

    def test_runpod_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "RUNPOD_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("RUNPOD_DISCOVER_COMPOSE.md", text)

    def test_northflank_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "NORTHFLANK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("northflank-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_northflank_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("northflank-discover-import", text)

    def test_northflank_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "NORTHFLANK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("NORTHFLANK_DISCOVER_COMPOSE.md", text)

    def test_blaxel_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "BLAXEL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("blaxel-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_blaxel_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("blaxel-discover-import", text)

    def test_blaxel_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BLAXEL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BLAXEL_DISCOVER_COMPOSE.md", text)

    def test_baserun_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "BASERUN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("baserun-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_baserun_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("baserun-discover-import", text)

    def test_baserun_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BASERUN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BASERUN_DISCOVER_COMPOSE.md", text)

    def test_llm_graph_builder_discover_integration_doc(self) -> None:
        text = (
            ROOT / "integrations" / "LLM_GRAPH_BUILDER_DISCOVER.md"
        ).read_text(encoding="utf-8")
        self.assertIn("llm-graph-builder-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_llm_graph_builder_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("llm-graph-builder-discover-import", text)

    def test_llm_graph_builder_integration_compose_link(self) -> None:
        text = (
            ROOT / "integrations" / "LLM_GRAPH_BUILDER_DISCOVER.md"
        ).read_text(encoding="utf-8")
        self.assertIn("LLM_GRAPH_BUILDER_DISCOVER_COMPOSE.md", text)

    def test_portfolio_relai_stack_lists_mineru_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("mineru-discover-import", text)

    def test_mineru_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MINERU_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MINERU_DISCOVER_COMPOSE.md", text)

    def test_rag_anything_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "RAG_ANYTHING_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("rag-anything-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_rag_anything_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("rag-anything-discover-import", text)

    def test_rag_anything_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "RAG_ANYTHING_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("RAG_ANYTHING_DISCOVER_COMPOSE.md", text)

    def test_dspy_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "DSPY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("dspy-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_dspy_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("dspy-discover-import", text)

    def test_dspy_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DSPY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DSPY_DISCOVER_COMPOSE.md", text)

    def test_instructor_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "INSTRUCTOR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("instructor-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_instructor_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("instructor-discover-import", text)

    def test_instructor_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "INSTRUCTOR_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("INSTRUCTOR_DISCOVER_COMPOSE.md", text)

    def test_semantic_kernel_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SEMANTIC_KERNEL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("semantic-kernel-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_semantic_kernel_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("semantic-kernel-discover-import", text)

    def test_semantic_kernel_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SEMANTIC_KERNEL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SEMANTIC_KERNEL_DISCOVER_COMPOSE.md", text)

    def test_mirascope_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MIRASCOPE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("mirascope-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_mirascope_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("mirascope-discover-import", text)

    def test_mirascope_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MIRASCOPE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MIRASCOPE_DISCOVER_COMPOSE.md", text)

    def test_outlines_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OUTLINES_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("outlines-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_outlines_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("outlines-discover-import", text)

    def test_outlines_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OUTLINES_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OUTLINES_DISCOVER_COMPOSE.md", text)

    def test_guardrails_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "GUARDRAILS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("guardrails-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_guardrails_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("guardrails-discover-import", text)

    def test_guardrails_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "GUARDRAILS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("GUARDRAILS_DISCOVER_COMPOSE.md", text)

    def test_baml_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "BAML_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("baml-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_baml_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("baml-discover-import", text)

    def test_baml_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BAML_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BAML_DISCOVER_COMPOSE.md", text)

    def test_marvin_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MARVIN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("marvin-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_marvin_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("marvin-discover-import", text)

    def test_marvin_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MARVIN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MARVIN_DISCOVER_COMPOSE.md", text)

    def test_sglang_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SGLANG_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("sglang-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_sglang_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("sglang-discover-import", text)

    def test_sglang_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SGLANG_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SGLANG_DISCOVER_COMPOSE.md", text)

    def test_vllm_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "VLLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("vllm-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_vllm_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("vllm-discover-import", text)

    def test_vllm_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "VLLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("VLLM_DISCOVER_COMPOSE.md", text)

    def test_llama_cpp_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LLAMA_CPP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("llama-cpp-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_llama_cpp_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("llama-cpp-discover-import", text)

    def test_llama_cpp_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LLAMA_CPP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LLAMA_CPP_DISCOVER_COMPOSE.md", text)

    def test_ollama_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "OLLAMA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ollama-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_ollama_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("ollama-discover-import", text)

    def test_ollama_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "OLLAMA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("OLLAMA_DISCOVER_COMPOSE.md", text)

    def test_jina_reader_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "JINA_READER_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("jina-reader-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_jina_reader_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("jina-reader-discover-import", text)

    def test_jina_reader_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "JINA_READER_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("JINA_READER_DISCOVER_COMPOSE.md", text)

    def test_scrapegraph_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "SCRAPEGRAPH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("scrapegraph-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_scrapegraph_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("scrapegraph-discover-import", text)

    def test_scrapegraph_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SCRAPEGRAPH_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("SCRAPEGRAPH_DISCOVER_COMPOSE.md", text)

    def test_crawl4ai_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CRAWL4AI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("crawl4ai-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_crawl4ai_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("crawl4ai-discover-import", text)

    def test_crawl4ai_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CRAWL4AI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CRAWL4AI_DISCOVER_COMPOSE.md", text)

    def test_stagehand_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "STAGEHAND_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("stagehand-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_stagehand_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("stagehand-discover-import", text)

    def test_stagehand_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "STAGEHAND_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("STAGEHAND_DISCOVER_COMPOSE.md", text)

    def test_graphiti_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "GRAPHITI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("graphiti-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_graphiti_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("graphiti-discover-import", text)

    def test_graphiti_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "GRAPHITI_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("GRAPHITI_DISCOVER_COMPOSE.md", text)

    def test_lightrag_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LIGHTRAG_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("lightrag-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_lightrag_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("lightrag-discover-import", text)

    def test_lightrag_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LIGHTRAG_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LIGHTRAG_DISCOVER_COMPOSE.md", text)

    def test_graphrag_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "GRAPHRAG_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("graphrag-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_graphrag_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("graphrag-discover-import", text)

    def test_graphrag_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "GRAPHRAG_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("GRAPHRAG_DISCOVER_COMPOSE.md", text)

    def test_lmdeploy_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LMDEPLOY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("lmdeploy-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_lmdeploy_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("lmdeploy-discover-import", text)

    def test_lmdeploy_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LMDEPLOY_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LMDEPLOY_DISCOVER_COMPOSE.md", text)

    def test_haystack_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "HAYSTACK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("haystack-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_haystack_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("haystack-discover-import", text)

    def test_haystack_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "HAYSTACK_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("HAYSTACK_DISCOVER_COMPOSE.md", text)

    def test_tensorrt_llm_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "TENSORRT_LLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("tensorrt-llm-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_tensorrt_llm_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("tensorrt-llm-discover-import", text)

    def test_tensorrt_llm_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TENSORRT_LLM_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("TENSORRT_LLM_DISCOVER_COMPOSE.md", text)

    def test_deepspeed_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "DEEPSPEED_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("deepspeed-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_deepspeed_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("deepspeed-discover-import", text)

    def test_deepspeed_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DEEPSPEED_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DEEPSPEED_DISCOVER_COMPOSE.md", text)

    def test_unstructured_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "UNSTRUCTURED_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("unstructured-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_unstructured_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("unstructured-discover-import", text)

    def test_unstructured_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "UNSTRUCTURED_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("UNSTRUCTURED_DISCOVER_COMPOSE.md", text)

    def test_chroma_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "CHROMA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("chroma-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_chroma_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("chroma-discover-import", text)

    def test_chroma_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CHROMA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("CHROMA_DISCOVER_COMPOSE.md", text)

    def test_qdrant_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "QDRANT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("qdrant-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_qdrant_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("qdrant-discover-import", text)

    def test_qdrant_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "QDRANT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("QDRANT_DISCOVER_COMPOSE.md", text)

    def test_lancedb_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LANCEDB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("lancedb-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_lancedb_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("lancedb-discover-import", text)

    def test_lancedb_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANCEDB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANCEDB_DISCOVER_COMPOSE.md", text)

    def test_weaviate_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "WEAVIATE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("weaviate-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_weaviate_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("weaviate-discover-import", text)

    def test_weaviate_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "WEAVIATE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("WEAVIATE_DISCOVER_COMPOSE.md", text)

    def test_milvus_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MILVUS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("milvus-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_milvus_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("milvus-discover-import", text)

    def test_milvus_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MILVUS_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MILVUS_DISCOVER_COMPOSE.md", text)

    def test_langchain_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LANGCHAIN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("langchain-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_langchain_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("langchain-discover-import", text)

    def test_langchain_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANGCHAIN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANGCHAIN_DISCOVER_COMPOSE.md", text)

    def test_mem0_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "MEM0_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("mem0-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_mem0_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("mem0-discover-import", text)

    def test_mem0_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MEM0_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("MEM0_DISCOVER_COMPOSE.md", text)

    def test_zep_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "ZEP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("zep-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_zep_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("zep-discover-import", text)

    def test_zep_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "ZEP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ZEP_DISCOVER_COMPOSE.md", text)

    def test_letta_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "LETTA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("letta-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_letta_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("letta-discover-import", text)

    def test_letta_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LETTA_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LETTA_DISCOVER_COMPOSE.md", text)

    def test_cognee_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "COGNEE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("cognee-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_cognee_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("cognee-discover-import", text)

    def test_cognee_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "COGNEE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("COGNEE_DISCOVER_COMPOSE.md", text)

    def test_firecrawl_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "FIRECRAWL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("firecrawl-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_firecrawl_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("firecrawl-discover-import", text)

    def test_firecrawl_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "FIRECRAWL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("FIRECRAWL_DISCOVER_COMPOSE.md", text)

    def test_guidance_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "GUIDANCE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("guidance-discover-import", text)
        self.assertIn("discover-ship-gate", text)

    def test_portfolio_relai_stack_lists_guidance_discover(self) -> None:
        text = (ROOT / "integrations" / "PORTFOLIO_RELAI_STACK.md").read_text(encoding="utf-8")
        self.assertIn("guidance-discover-import", text)

    def test_guidance_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "GUIDANCE_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("GUIDANCE_DISCOVER_COMPOSE.md", text)

    def test_resolvelab_discover_integration_doc(self) -> None:
        text = (ROOT / "integrations" / "RESOLVELAB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("resolvelab-discover-import", text)
        self.assertIn("RESOLVELAB_DISCOVER_COMPOSE.md", text)

    def test_evalview_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "EVALVIEW.md").read_text(encoding="utf-8")
        self.assertIn("EVALVIEW_DISCOVER_COMPOSE.md", text)
        self.assertIn("diff-sketch.json", text)

    def test_abstain_discover_portfolio_compose_paths(self) -> None:
        text = (ROOT / "integrations" / "ABSTAIN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("ABSTAIN_COMPOSE.md", text)
        self.assertIn("summary-sketch.json", text)

    def test_agentbus_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENTBUS.md").read_text(encoding="utf-8")
        self.assertIn("AGENTBUS_COMPOSE.md", text)

    def test_credit_card_verdict_compose_manifest_link(self) -> None:
        text = (ROOT / "integrations" / "CREDIT_CARD_VERDICT_COMPOSE.md").read_text(encoding="utf-8")
        self.assertIn("verdict-credit-card-sketch", text)
        self.assertIn("VERDICT_DISCOVER_COMPOSE.md", text)
        self.assertIn("DISCOVER_SHIP_MANIFEST_INDEX.md", text)
        self.assertIn("credit-card-sketch.json", text)

    def test_chartscope_abstain_compose_manifest_link(self) -> None:
        text = (ROOT / "integrations" / "CHARTSCOPE_ABSTAIN_COMPOSE.md").read_text(encoding="utf-8")
        self.assertIn("chartscope-abstain", text)
        self.assertIn("DISCOVER_SHIP_MANIFEST_INDEX.md", text)
        self.assertIn("chartscope-gemma-sketch.json", text)

    def test_inspect_discover_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "INSPECT_EVAL_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("INSPECT_EVAL_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_langextract_discover_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "LANGEXTRACT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("LANGEXTRACT_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_bloom_discover_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BLOOM_ROLLOUT_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BLOOM_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_harness_eval_verdict_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "HARNESS_EVAL_VERDICT.md").read_text(encoding="utf-8")
        self.assertIn("HARNESS_EVAL_DISCOVER_COMPOSE.md", text)
        self.assertIn("verdict-sketch.json", text)

    def test_claw_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "CLAW_EVAL.md").read_text(encoding="utf-8")
        self.assertIn("CLAW_EVAL_DISCOVER_COMPOSE.md", text)
        self.assertIn("pass3-summary-sketch.json", text)

    def test_tau2_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TAU2_BENCH.md").read_text(encoding="utf-8")
        self.assertIn("TAU2_DISCOVER_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_dab_discover_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "DAB_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("DAB_DISCOVER_COMPOSE.md", text)
        self.assertIn("summary-sketch.json", text)

    def test_frontier_harness_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "FRONTIER_HARNESS.md").read_text(encoding="utf-8")
        self.assertIn("FRONTIER_HARNESS_DISCOVER_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_sanityharness_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SANITYHARNESS.md").read_text(encoding="utf-8")
        self.assertIn("SANITYHARNESS_DISCOVER_COMPOSE.md", text)
        self.assertIn("summary-sketch.json", text)

    def test_rsi_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "RSI_EVAL.md").read_text(encoding="utf-8")
        self.assertIn("RSI_EVAL_DISCOVER_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_browsecomp_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "BROWSECOMP_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("BROWSECOMP_DISCOVER_COMPOSE.md", text)
        self.assertIn("summary-sketch.json", text)

    def test_mcpmark_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "MCPMARK.md").read_text(encoding="utf-8")
        self.assertIn("MCPMARK_DISCOVER_COMPOSE.md", text)
        self.assertIn("report-sketch.json", text)

    def test_skillgrade_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "SKILLGRADE.md").read_text(encoding="utf-8")
        self.assertIn("SKILLGRADE_DISCOVER_COMPOSE.md", text)
        self.assertIn("summary-sketch.json", text)

    def test_agent_skills_eval_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENT_SKILLS_EVAL.md").read_text(encoding="utf-8")
        self.assertIn("AGENT_SKILLS_EVAL_DISCOVER_COMPOSE.md", text)
        self.assertIn("report-sketch.json", text)

    def test_tinman_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "TINMAN_OPENCLAW.md").read_text(encoding="utf-8")
        self.assertIn("TINMAN_OPENCLAW_DISCOVER_COMPOSE.md", text)
        self.assertIn("report-sketch.json", text)

    def test_agent_crop_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AGENT_CROP.md").read_text(encoding="utf-8")
        self.assertIn("AGENT_CROP_DISCOVER_COMPOSE.md", text)
        self.assertIn("events-sketch.jsonl", text)

    def test_feed_health_ship_compose_manifest_link(self) -> None:
        text = (ROOT / "integrations" / "FEED_HEALTH_SHIP_COMPOSE.md").read_text(encoding="utf-8")
        self.assertIn("feed-health-relai", text)
        self.assertIn("DISCOVER_SHIP_MANIFEST_INDEX.md", text)

    def test_harbor_run_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "HARBOR_RUN_DISCOVER.md").read_text(encoding="utf-8")
        self.assertIn("HARBOR_RUN_DISCOVER_COMPOSE.md", text)
        self.assertIn("run-summary-sketch.json", text)

    def test_verdict_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "VERDICT.md").read_text(encoding="utf-8")
        self.assertIn("VERDICT_DISCOVER_COMPOSE.md", text)
        self.assertIn("summary-sketch.json", text)

    def test_autofa_integration_compose_link(self) -> None:
        text = (ROOT / "integrations" / "AUTOFA.md").read_text(encoding="utf-8")
        self.assertIn("AUTOFA_DISCOVER_COMPOSE.md", text)
        self.assertIn("discover-sketch.json", text)

    def test_discover_ship_compose_importer_count(self) -> None:
        text = (ROOT / "integrations" / "DISCOVER_SHIP_COMPOSE.md").read_text(encoding="utf-8")
        self.assertIn(f"**{EXPECTED_DISCOVER_IMPORTERS}**", text)
        self.assertNotIn("**22**", text)

    def test_discover_ship_compose_hub_catalog(self) -> None:
        text = (ROOT / "integrations" / "DISCOVER_SHIP_COMPOSE.md").read_text(encoding="utf-8")
        self.assertIn("DISCOVER_COMPOSE_CATALOG", text)
        self.assertIn("DISCOVER_SHIP_MANIFEST_INDEX.md", text)
        self.assertIn("**4** portfolio", text)
        self.assertIn(f"**{EXPECTED_HUB_TREND_COMPOSE_GUIDES}** trend", text)
        self.assertIn(f"**{EXPECTED_HUB_MANIFEST_SKETCHES}**", text)
        self.assertIn("portfolio_goal_verify.sh", text)
        self.assertIn("**13** pytest", text)
        self.assertIn("test_portfolio_goal_verify_contract", text)


if __name__ == "__main__":
    unittest.main()
