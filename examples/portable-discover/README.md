# Portable discover import sketches

CI smoke inputs for offline `*-discover-import` CLIs (no API keys or sandboxes in TraceBench CI). Full stack: [`integrations/PORTFOLIO_EVALS.md`](../../integrations/PORTFOLIO_EVALS.md). Local mirror: `github-portfolio/PORTFOLIO_SMOKE.md`.

| Sketch | CLI | Integration doc |
|--------|-----|-----------------|
| [`../autofa/discover-sketch.json`](../autofa/discover-sketch.json) | `autofa-discover-import` | [AUTOFA.md](../../integrations/AUTOFA.md) |
| [`../autofa/kga-skillevaluator-tier1-sketch.json`](../autofa/kga-skillevaluator-tier1-sketch.json) | `autofa-discover-import` | [AUTOFA_COMPOSE.md](../../integrations/AUTOFA_COMPOSE.md) |
| [`../agent-crop/events-sketch.jsonl`](../agent-crop/events-sketch.jsonl) | `agent-crop-discover-import` | [AGENT_CROP.md](../../integrations/AGENT_CROP.md) |
| [`../tinman-openclaw/report-sketch.json`](../tinman-openclaw/report-sketch.json) | `tinman-openclaw-discover-import` | [TINMAN_OPENCLAW.md](../../integrations/TINMAN_OPENCLAW.md) |
| [`../mcpmark/report-sketch.json`](../mcpmark/report-sketch.json) | `mcpmark-discover-import` | [MCPMARK.md](../../integrations/MCPMARK.md) |
| [`../evalview/diff-sketch.json`](../evalview/diff-sketch.json) | `evalview-discover-import` | [EVALVIEW.md](../../integrations/EVALVIEW.md) |
| [`../agent-skills-eval/report-sketch.json`](../agent-skills-eval/report-sketch.json) | `agent-skills-eval-discover-import` | [AGENT_SKILLS_EVAL.md](../../integrations/AGENT_SKILLS_EVAL.md) |
| [`../skillgrade/summary-sketch.json`](../skillgrade/summary-sketch.json) | `skillgrade-discover-import` | [SKILLGRADE.md](../../integrations/SKILLGRADE.md) |
| [`../skillevaluator/summary-sketch.json`](../skillevaluator/summary-sketch.json) | `skillevaluator-discover-import` | [SKILLEVALUATOR_DISCOVER.md](../../integrations/SKILLEVALUATOR_DISCOVER.md) |
| [`../cloudflare-security-audit/findings-sketch.json`](../cloudflare-security-audit/findings-sketch.json) | `cloudflare-security-audit-import` | [CLOUDFLARE_SECURITY_AUDIT.md](../../integrations/CLOUDFLARE_SECURITY_AUDIT.md) |
| [`../harbor/run-summary-sketch.json`](../harbor/run-summary-sketch.json) | `harbor-run-discover-import` | [HARBOR_RUN_DISCOVER.md](../../integrations/HARBOR_RUN_DISCOVER.md) |
| [`../harness-eval/verdict-sketch.json`](../harness-eval/verdict-sketch.json) | `harness-eval-verdict-discover-import` | [HARNESS_EVAL_VERDICT.md](../../integrations/HARNESS_EVAL_VERDICT.md) |
| [`../inspect/run-summary-sketch.json`](../inspect/run-summary-sketch.json) | `inspect-eval-discover-import` | [INSPECT_EVAL_DISCOVER.md](../../integrations/INSPECT_EVAL_DISCOVER.md) |
| [`../langextract/run-summary-sketch.json`](../langextract/run-summary-sketch.json) | `langextract-discover-import` | [LANGEXTRACT_DISCOVER.md](../../integrations/LANGEXTRACT_DISCOVER.md) |
| [`../bloom/run-summary-sketch.json`](../bloom/run-summary-sketch.json) | `bloom-rollout-discover-import` | [BLOOM_ROLLOUT_DISCOVER.md](../../integrations/BLOOM_ROLLOUT_DISCOVER.md) |
| [`../tau2/run-summary-sketch.json`](../tau2/run-summary-sketch.json) | `tau2-discover-import` | [TAU2_BENCH.md](../../integrations/TAU2_BENCH.md) |
| [`../claw-eval/pass3-summary-sketch.json`](../claw-eval/pass3-summary-sketch.json) | `claw-eval-discover-import` | [CLAW_EVAL.md](../../integrations/CLAW_EVAL.md) |
| [`../frontier-harness/run-summary-sketch.json`](../frontier-harness/run-summary-sketch.json) | `frontier-harness-discover-import` | [FRONTIER_HARNESS.md](../../integrations/FRONTIER_HARNESS.md) |
| [`../sanityharness/summary-sketch.json`](../sanityharness/summary-sketch.json) | `sanityharness-discover-import` | [SANITYHARNESS.md](../../integrations/SANITYHARNESS.md) |
| [`../rsi-eval/run-summary-sketch.json`](../rsi-eval/run-summary-sketch.json) | `rsi-eval-discover-import` | [RSI_EVAL.md](../../integrations/RSI_EVAL.md) |
| [`../dab/summary-sketch.json`](../dab/summary-sketch.json) | `dab-discover-import` | [DAB_DISCOVER.md](../../integrations/DAB_DISCOVER.md) |
| [`../browsecomp/summary-sketch.json`](../browsecomp/summary-sketch.json) | `browsecomp-discover-import` | [BROWSECOMP_DISCOVER.md](../../integrations/BROWSECOMP_DISCOVER.md) |
| [`../verdict/summary-sketch.json`](../verdict/summary-sketch.json) | `verdict-discover-import` | [VERDICT.md](../../integrations/VERDICT.md) |
| [`../verdict/credit-card-sketch.json`](../verdict/credit-card-sketch.json) | `verdict-discover-import` | [CREDIT_CARD_VERDICT_COMPOSE.md](../../integrations/CREDIT_CARD_VERDICT_COMPOSE.md) |
| [`../abstain/summary-sketch.json`](../abstain/summary-sketch.json) | `abstain-discover-import` | [ABSTAIN_DISCOVER.md](../../integrations/ABSTAIN_DISCOVER.md) |
| [`../abstain/chartscope-gemma-sketch.json`](../abstain/chartscope-gemma-sketch.json) | `abstain-discover-import` | [CHARTSCOPE_ABSTAIN_COMPOSE.md](../../integrations/CHARTSCOPE_ABSTAIN_COMPOSE.md) (optional pinned row; same importer) |
| [`../a2a/hold-sketch.json`](../a2a/hold-sketch.json) | `a2a-discover-import` | [A2A_DISCOVER.md](../../integrations/A2A_DISCOVER.md) |
| [`../adk/hold-sketch.json`](../adk/hold-sketch.json) | `adk-discover-import` | [ADK_DISCOVER.md](../../integrations/ADK_DISCOVER.md) |
| [`../acg/summary-sketch.json`](../acg/summary-sketch.json) | `acg-discover-import` | [ACG.md](../../integrations/ACG.md) |
| [`../resolvelab/episode-summary-sketch.json`](../resolvelab/episode-summary-sketch.json) | `resolvelab-discover-import` | [RESOLVELAB_DISCOVER.md](../../integrations/RESOLVELAB_DISCOVER.md) |
| [`../tracely/gate-run-sketch.json`](../tracely/gate-run-sketch.json) | `tracely-discover-import` | [TRACELY_DISCOVER.md](../../integrations/TRACELY_DISCOVER.md) |
| [`../tracerecheck/recheck-sketch.json`](../tracerecheck/recheck-sketch.json) | `tracerecheck-discover-import` | [TRACERECHECK_DISCOVER.md](../../integrations/TRACERECHECK_DISCOVER.md) |
| [`../agent-eval-contract/hold-sketch.json`](../agent-eval-contract/hold-sketch.json) | `aec-discover-import` | [AEC_DISCOVER.md](../../integrations/AEC_DISCOVER.md) |
| [`../tool-eval-bench/hold-sketch.json`](../tool-eval-bench/hold-sketch.json) | `teb-discover-import` | [TEB_DISCOVER.md](../../integrations/TEB_DISCOVER.md) |
| [`../waza/hold-sketch.json`](../waza/hold-sketch.json) | `waza-discover-import` | [WAZA_DISCOVER.md](../../integrations/WAZA_DISCOVER.md) |
| [`../kitaru/hold-sketch.json`](../kitaru/hold-sketch.json) | `kitaru-discover-import` | [KITARU_DISCOVER.md](../../integrations/KITARU_DISCOVER.md) |
| [`../vercel-agent-eval/hold-sketch.json`](../vercel-agent-eval/hold-sketch.json) | `vercel-agent-eval-discover-import` | [VERCEL_AGENT_EVAL_DISCOVER.md](../../integrations/VERCEL_AGENT_EVAL_DISCOVER.md) |
| [`../parsebench/hold-sketch.json`](../parsebench/hold-sketch.json) | `parsebench-discover-import` | [PARSEBENCH_DISCOVER.md](../../integrations/PARSEBENCH_DISCOVER.md) |
| [`../strands-eval/hold-sketch.json`](../strands-eval/hold-sketch.json) | `strands-eval-discover-import` | [STRANDS_EVAL_DISCOVER.md](../../integrations/STRANDS_EVAL_DISCOVER.md) |
| [`../roller/bench-hold-sketch.json`](../roller/bench-hold-sketch.json) | `roller-bench-discover-import` | [ROLLER_BENCH_DISCOVER.md](../../integrations/ROLLER_BENCH_DISCOVER.md) |
| [`../assert-eval/hold-sketch.json`](../assert-eval/hold-sketch.json) | `assert-eval-discover-import` | [ASSERT_EVAL_DISCOVER.md](../../integrations/ASSERT_EVAL_DISCOVER.md) |
| [`../waku-gate/hold-sketch.json`](../waku-gate/hold-sketch.json) | `waku-gate-discover-import` | [WAKU_GATE_DISCOVER.md](../../integrations/WAKU_GATE_DISCOVER.md) |
| [`../hindsight-session/hold-sketch.json`](../hindsight-session/hold-sketch.json) | `hindsight-session-discover-import` | [HINDSIGHT_SESSION_DISCOVER.md](../../integrations/HINDSIGHT_SESSION_DISCOVER.md) |
| [`../safelabs-eval/hold-sketch.json`](../safelabs-eval/hold-sketch.json) | `safelabs-eval-discover-import` | [SAFELABS_EVAL_DISCOVER.md](../../integrations/SAFELABS_EVAL_DISCOVER.md) |
| [`../clawprobench/hold-sketch.json`](../clawprobench/hold-sketch.json) | `clawprobench-discover-import` | [CLAWPROBENCH_DISCOVER.md](../../integrations/CLAWPROBENCH_DISCOVER.md) |
| [`../agentdojo/hold-sketch.json`](../agentdojo/hold-sketch.json) | `agentdojo-discover-import` | [AGENTDOJO_DISCOVER.md](../../integrations/AGENTDOJO_DISCOVER.md) |
| [`../agentops/hold-sketch.json`](../agentops/hold-sketch.json) | `agentops-discover-import` | [AGENTOPS_DISCOVER.md](../../integrations/AGENTOPS_DISCOVER.md) |
| [`../runpod/hold-sketch.json`](../runpod/hold-sketch.json) | `runpod-discover-import` | [RUNPOD_DISCOVER.md](../../integrations/RUNPOD_DISCOVER.md) |
| [`../northflank/hold-sketch.json`](../northflank/hold-sketch.json) | `northflank-discover-import` | [NORTHFLANK_DISCOVER.md](../../integrations/NORTHFLANK_DISCOVER.md) |
| [`../blaxel/hold-sketch.json`](../blaxel/hold-sketch.json) | `blaxel-discover-import` | [BLAXEL_DISCOVER.md](../../integrations/BLAXEL_DISCOVER.md) |
| [`../baserun/hold-sketch.json`](../baserun/hold-sketch.json) | `baserun-discover-import` | [BASERUN_DISCOVER.md](../../integrations/BASERUN_DISCOVER.md) |
| [`../pinchbench/hold-sketch.json`](../pinchbench/hold-sketch.json) | `pinchbench-discover-import` | [PINCHBENCH_DISCOVER.md](../../integrations/PINCHBENCH_DISCOVER.md) |
| [`../seclaw/hold-sketch.json`](../seclaw/hold-sketch.json) | `seclaw-discover-import` | [SECLAW_DISCOVER.md](../../integrations/SECLAW_DISCOVER.md) |
| [`../adr-detector/hold-sketch.json`](../adr-detector/hold-sketch.json) | `adr-detector-discover-import` | [ADR_DETECTOR_DISCOVER.md](../../integrations/ADR_DETECTOR_DISCOVER.md) |
| [`../kevlar/hold-sketch.json`](../kevlar/hold-sketch.json) | `kevlar-discover-import` | [KEVLAR_DISCOVER.md](../../integrations/KEVLAR_DISCOVER.md) |
| [`../agent-eval-loop/hold-sketch.json`](../agent-eval-loop/hold-sketch.json) | `agent-eval-loop-discover-import` | [AGENT_EVAL_LOOP_DISCOVER.md](../../integrations/AGENT_EVAL_LOOP_DISCOVER.md) |
| [`../adr-bench-run/hold-sketch.json`](../adr-bench-run/hold-sketch.json) | `adr-bench-run-discover-import` | [ADR_BENCH_RUN_DISCOVER.md](../../integrations/ADR_BENCH_RUN_DISCOVER.md) |
| [`../aicgseceval/hold-sketch.json`](../aicgseceval/hold-sketch.json) | `aicgseceval-discover-import` | [AICGSECEVAL_DISCOVER.md](../../integrations/AICGSECEVAL_DISCOVER.md) |
| [`../cyberplayground/hold-sketch.json`](../cyberplayground/hold-sketch.json) | `cyberplayground-discover-import` | [CYBERPLAYGROUND_DISCOVER.md](../../integrations/CYBERPLAYGROUND_DISCOVER.md) |
| [`../cyberplayground-web/hold-sketch.json`](../cyberplayground-web/hold-sketch.json) | `cyberplayground-web-discover-import` | [CYBERPLAYGROUND_WEB_DISCOVER.md](../../integrations/CYBERPLAYGROUND_WEB_DISCOVER.md) |
| [`../skillsbench/hold-sketch.json`](../skillsbench/hold-sketch.json) | `skillsbench-discover-import` | [SKILLSBENCH_DISCOVER.md](../../integrations/SKILLSBENCH_DISCOVER.md) |
| [`../futureagi/hold-sketch.json`](../futureagi/hold-sketch.json) | `futureagi-discover-import` | [FUTUREAGI_DISCOVER.md](../../integrations/FUTUREAGI_DISCOVER.md) |
| [`../nemogym/hold-sketch.json`](../nemogym/hold-sketch.json) | `nemogym-discover-import` | [NEMOGYM_DISCOVER.md](../../integrations/NEMOGYM_DISCOVER.md) |
| [`../agentenv/hold-sketch.json`](../agentenv/hold-sketch.json) | `agentenv-discover-import` | [AGENTENV_DISCOVER.md](../../integrations/AGENTENV_DISCOVER.md) |
| [`../clawbench/hold-sketch.json`](../clawbench/hold-sketch.json) | `clawbench-discover-import` | [CLAWBENCH_DISCOVER.md](../../integrations/CLAWBENCH_DISCOVER.md) |
| [`../pandaprobe/hold-sketch.json`](../pandaprobe/hold-sketch.json) | `pandaprobe-discover-import` | [PANDAPROBE_DISCOVER.md](../../integrations/PANDAPROBE_DISCOVER.md) |
| [`../traceroot/hold-sketch.json`](../traceroot/hold-sketch.json) | `traceroot-discover-import` | [TRACEROOT_DISCOVER.md](../../integrations/TRACEROOT_DISCOVER.md) |
| [`../agentstrace/hold-sketch.json`](../agentstrace/hold-sketch.json) | `agentstrace-discover-import` | [AGENTSTRACE_DISCOVER.md](../../integrations/AGENTSTRACE_DISCOVER.md) |
| [`../agentrail/hold-sketch.json`](../agentrail/hold-sketch.json) | `agentrail-discover-import` | [AGENTRAIL_DISCOVER.md](../../integrations/AGENTRAIL_DISCOVER.md) |
| [`../noca/hold-sketch.json`](../noca/hold-sketch.json) | `noca-discover-import` | [NOCA_DISCOVER.md](../../integrations/NOCA_DISCOVER.md) |
| [`../sandbox-conformance/hold-sketch.json`](../sandbox-conformance/hold-sketch.json) | `sandbox-conformance-discover-import` | [SANDBOX_CONFORMANCE_DISCOVER.md](../../integrations/SANDBOX_CONFORMANCE_DISCOVER.md) |
| [`../harness2/hold-sketch.json`](../harness2/hold-sketch.json) | `harness2-discover-import` | [HARNESS2_DISCOVER.md](../../integrations/HARNESS2_DISCOVER.md) |
| [`../shannon/hold-sketch.json`](../shannon/hold-sketch.json) | `shannon-discover-import` | [SHANNON_DISCOVER.md](../../integrations/SHANNON_DISCOVER.md) |
| [`../websitebench/hold-sketch.json`](../websitebench/hold-sketch.json) | `websitebench-discover-import` | [WEBSITEBENCH_DISCOVER.md](../../integrations/WEBSITEBENCH_DISCOVER.md) |
| [`../ifixai/hold-sketch.json`](../ifixai/hold-sketch.json) | `ifixai-discover-import` | [IFIXAI_DISCOVER.md](../../integrations/IFIXAI_DISCOVER.md) |
| [`../mlebench/hold-sketch.json`](../mlebench/hold-sketch.json) | `mlebench-discover-import` | [MLEBENCH_DISCOVER.md](../../integrations/MLEBENCH_DISCOVER.md) |
| [`../verifiers/hold-sketch.json`](../verifiers/hold-sketch.json) | `verifiers-discover-import` | [VERIFIERS_DISCOVER.md](../../integrations/VERIFIERS_DISCOVER.md) |
| [`../giskard/hold-sketch.json`](../giskard/hold-sketch.json) | `giskard-discover-import` | [GISKARD_DISCOVER.md](../../integrations/GISKARD_DISCOVER.md) |
| [`../langfuse/hold-sketch.json`](../langfuse/hold-sketch.json) | `langfuse-discover-import` | [LANGFUSE_DISCOVER.md](../../integrations/LANGFUSE_DISCOVER.md) |
| [`../opik/hold-sketch.json`](../opik/hold-sketch.json) | `opik-discover-import` | [OPIK_DISCOVER.md](../../integrations/OPIK_DISCOVER.md) |
| [`../langwatch/hold-sketch.json`](../langwatch/hold-sketch.json) | `langwatch-discover-import` | [LANGWATCH_DISCOVER.md](../../integrations/LANGWATCH_DISCOVER.md) |
| [`../phoenix/hold-sketch.json`](../phoenix/hold-sketch.json) | `phoenix-discover-import` | [PHOENIX_DISCOVER.md](../../integrations/PHOENIX_DISCOVER.md) |
| [`../deepeval/hold-sketch.json`](../deepeval/hold-sketch.json) | `deepeval-discover-import` | [DEEPEVAL_DISCOVER.md](../../integrations/DEEPEVAL_DISCOVER.md) |
| [`../trulens/hold-sketch.json`](../trulens/hold-sketch.json) | `trulens-discover-import` | [TRULENS_DISCOVER.md](../../integrations/TRULENS_DISCOVER.md) |
| [`../openlit/hold-sketch.json`](../openlit/hold-sketch.json) | `openlit-discover-import` | [OPENLIT_DISCOVER.md](../../integrations/OPENLIT_DISCOVER.md) |
| [`../mlflow/hold-sketch.json`](../mlflow/hold-sketch.json) | `mlflow-discover-import` | [MLFLOW_DISCOVER.md](../../integrations/MLFLOW_DISCOVER.md) |
| [`../laminar/hold-sketch.json`](../laminar/hold-sketch.json) | `laminar-discover-import` | [LAMINAR_DISCOVER.md](../../integrations/LAMINAR_DISCOVER.md) |
| [`../helicone/hold-sketch.json`](../helicone/hold-sketch.json) | `helicone-discover-import` | [HELICONE_DISCOVER.md](../../integrations/HELICONE_DISCOVER.md) |
| [`../autoevals/hold-sketch.json`](../autoevals/hold-sketch.json) | `autoevals-discover-import` | [AUTOEVALS_DISCOVER.md](../../integrations/AUTOEVALS_DISCOVER.md) |
| [`../langsmith/hold-sketch.json`](../langsmith/hold-sketch.json) | `langsmith-discover-import` | [LANGSMITH_DISCOVER.md](../../integrations/LANGSMITH_DISCOVER.md) |
| [`../ragas/hold-sketch.json`](../ragas/hold-sketch.json) | `ragas-discover-import` | [RAGAS_DISCOVER.md](../../integrations/RAGAS_DISCOVER.md) |
| [`../promptfoo/hold-sketch.json`](../promptfoo/hold-sketch.json) | `promptfoo-discover-import` | [PROMPTFOO_DISCOVER.md](../../integrations/PROMPTFOO_DISCOVER.md) |
| [`../jina-reader/hold-sketch.json`](../jina-reader/hold-sketch.json) | `jina-reader-discover-import` | [JINA_READER_DISCOVER.md](../../integrations/JINA_READER_DISCOVER.md) |
| [`../scrapegraph/hold-sketch.json`](../scrapegraph/hold-sketch.json) | `scrapegraph-discover-import` | [SCRAPEGRAPH_DISCOVER.md](../../integrations/SCRAPEGRAPH_DISCOVER.md) |
| [`../crawl4ai/hold-sketch.json`](../crawl4ai/hold-sketch.json) | `crawl4ai-discover-import` | [CRAWL4AI_DISCOVER.md](../../integrations/CRAWL4AI_DISCOVER.md) |
| [`../stagehand/hold-sketch.json`](../stagehand/hold-sketch.json) | `stagehand-discover-import` | [STAGEHAND_DISCOVER.md](../../integrations/STAGEHAND_DISCOVER.md) |
| [`../judgeval/hold-sketch.json`](../judgeval/hold-sketch.json) | `judgeval-discover-import` | [JUDGEVAL_DISCOVER.md](../../integrations/JUDGEVAL_DISCOVER.md) |
| [`../openllmetry/hold-sketch.json`](../openllmetry/hold-sketch.json) | `openllmetry-discover-import` | [OPENLLMETRY_DISCOVER.md](../../integrations/OPENLLMETRY_DISCOVER.md) |
| [`../weave/hold-sketch.json`](../weave/hold-sketch.json) | `weave-discover-import` | [WEAVE_DISCOVER.md](../../integrations/WEAVE_DISCOVER.md) |
| [`../litellm/hold-sketch.json`](../litellm/hold-sketch.json) | `litellm-discover-import` | [LITELLM_DISCOVER.md](../../integrations/LITELLM_DISCOVER.md) |
| [`../garak/hold-sketch.json`](../garak/hold-sketch.json) | `garak-discover-import` | [GARAK_DISCOVER.md](../../integrations/GARAK_DISCOVER.md) |
| [`../portkey/hold-sketch.json`](../portkey/hold-sketch.json) | `portkey-discover-import` | [PORTKEY_DISCOVER.md](../../integrations/PORTKEY_DISCOVER.md) |
| [`../agenta/hold-sketch.json`](../agenta/hold-sketch.json) | `agenta-discover-import` | [AGENTA_DISCOVER.md](../../integrations/AGENTA_DISCOVER.md) |
| [`../evidently/hold-sketch.json`](../evidently/hold-sketch.json) | `evidently-discover-import` | [EVIDENTLY_DISCOVER.md](../../integrations/EVIDENTLY_DISCOVER.md) |
| [`../openai-evals/hold-sketch.json`](../openai-evals/hold-sketch.json) | `openai-evals-discover-import` | [OPENAI_EVALS_DISCOVER.md](../../integrations/OPENAI_EVALS_DISCOVER.md) |
| [`../lm-eval-harness/hold-sketch.json`](../lm-eval-harness/hold-sketch.json) | `lm-eval-harness-discover-import` | [LM_EVAL_HARNESS_DISCOVER.md](../../integrations/LM_EVAL_HARNESS_DISCOVER.md) |
| [`../evalscope/hold-sketch.json`](../evalscope/hold-sketch.json) | `evalscope-discover-import` | [EVALSCOPE_DISCOVER.md](../../integrations/EVALSCOPE_DISCOVER.md) |
| [`../routellm/hold-sketch.json`](../routellm/hold-sketch.json) | `routellm-discover-import` | [ROUTELLM_DISCOVER.md](../../integrations/ROUTELLM_DISCOVER.md) |
| [`../ragaai-catalyst/hold-sketch.json`](../ragaai-catalyst/hold-sketch.json) | `ragaai-catalyst-discover-import` | [RAGAAI_CATALYST_DISCOVER.md](../../integrations/RAGAAI_CATALYST_DISCOVER.md) |
| [`../agno/hold-sketch.json`](../agno/hold-sketch.json) | `agno-discover-import` | [AGNO_DISCOVER.md](../../integrations/AGNO_DISCOVER.md) |
| [`../pydantic-ai/hold-sketch.json`](../pydantic-ai/hold-sketch.json) | `pydantic-ai-discover-import` | [PYDANTIC_AI_DISCOVER.md](../../integrations/PYDANTIC_AI_DISCOVER.md) |
| [`../smolagents/hold-sketch.json`](../smolagents/hold-sketch.json) | `smolagents-discover-import` | [SMOLAGENTS_DISCOVER.md](../../integrations/SMOLAGENTS_DISCOVER.md) |
| [`../browserbase/hold-sketch.json`](../browserbase/hold-sketch.json) | `browserbase-discover-import` | [BROWSERBASE_DISCOVER.md](../../integrations/BROWSERBASE_DISCOVER.md) |
| [`../browser-use/hold-sketch.json`](../browser-use/hold-sketch.json) | `browser-use-discover-import` | [BROWSER_USE_DISCOVER.md](../../integrations/BROWSER_USE_DISCOVER.md) |
| [`../camel/hold-sketch.json`](../camel/hold-sketch.json) | `camel-discover-import` | [CAMEL_DISCOVER.md](../../integrations/CAMEL_DISCOVER.md) |
| [`../crewai/hold-sketch.json`](../crewai/hold-sketch.json) | `crewai-discover-import` | [CREWAI_DISCOVER.md](../../integrations/CREWAI_DISCOVER.md) |
| [`../langchain/hold-sketch.json`](../langchain/hold-sketch.json) | `langchain-discover-import` | [LANGCHAIN_DISCOVER.md](../../integrations/LANGCHAIN_DISCOVER.md) |
| [`../langgraph/hold-sketch.json`](../langgraph/hold-sketch.json) | `langgraph-discover-import` | [LANGGRAPH_DISCOVER.md](../../integrations/LANGGRAPH_DISCOVER.md) |
| [`../autogen/hold-sketch.json`](../autogen/hold-sketch.json) | `autogen-discover-import` | [AUTOGEN_DISCOVER.md](../../integrations/AUTOGEN_DISCOVER.md) |
| [`../llama-index/hold-sketch.json`](../llama-index/hold-sketch.json) | `llama-index-discover-import` | [LLAMA_INDEX_DISCOVER.md](../../integrations/LLAMA_INDEX_DISCOVER.md) |
| [`../llamaparse/hold-sketch.json`](../llamaparse/hold-sketch.json) | `llamaparse-discover-import` | [LLAMAPARSE_DISCOVER.md](../../integrations/LLAMAPARSE_DISCOVER.md) |
| [`../llm-graph-builder/hold-sketch.json`](../llm-graph-builder/hold-sketch.json) | `llm-graph-builder-discover-import` | [LLM_GRAPH_BUILDER_DISCOVER.md](../../integrations/LLM_GRAPH_BUILDER_DISCOVER.md) |
| [`../pathway/hold-sketch.json`](../pathway/hold-sketch.json) | `pathway-discover-import` | [PATHWAY_DISCOVER.md](../../integrations/PATHWAY_DISCOVER.md) |
| [`../docling/hold-sketch.json`](../docling/hold-sketch.json) | `docling-discover-import` | [DOCLING_DISCOVER.md](../../integrations/DOCLING_DISCOVER.md) |
| [`../mineru/hold-sketch.json`](../mineru/hold-sketch.json) | `mineru-discover-import` | [MINERU_DISCOVER.md](../../integrations/MINERU_DISCOVER.md) |
| [`../marker/hold-sketch.json`](../marker/hold-sketch.json) | `marker-discover-import` | [MARKER_DISCOVER.md](../../integrations/MARKER_DISCOVER.md) |
| [`../mastra/hold-sketch.json`](../mastra/hold-sketch.json) | `mastra-discover-import` | [MASTRA_DISCOVER.md](../../integrations/MASTRA_DISCOVER.md) |
| [`../skyvern/hold-sketch.json`](../skyvern/hold-sketch.json) | `skyvern-discover-import` | [SKYVERN_DISCOVER.md](../../integrations/SKYVERN_DISCOVER.md) |
| [`../surya/hold-sketch.json`](../surya/hold-sketch.json) | `surya-discover-import` | [SURYA_DISCOVER.md](../../integrations/SURYA_DISCOVER.md) |
| [`../olmocr/hold-sketch.json`](../olmocr/hold-sketch.json) | `olmocr-discover-import` | [OLMOCR_DISCOVER.md](../../integrations/OLMOCR_DISCOVER.md) |
| [`../paddleocr/hold-sketch.json`](../paddleocr/hold-sketch.json) | `paddleocr-discover-import` | [PADDLEOCR_DISCOVER.md](../../integrations/PADDLEOCR_DISCOVER.md) |
| [`../nougat/hold-sketch.json`](../nougat/hold-sketch.json) | `nougat-discover-import` | [NOUGAT_DISCOVER.md](../../integrations/NOUGAT_DISCOVER.md) |
| [`../deepseek-ocr/hold-sketch.json`](../deepseek-ocr/hold-sketch.json) | `deepseek-ocr-discover-import` | [DEEPSEEK_OCR_DISCOVER.md](../../integrations/DEEPSEEK_OCR_DISCOVER.md) |
| [`../rag-anything/hold-sketch.json`](../rag-anything/hold-sketch.json) | `rag-anything-discover-import` | [RAG_ANYTHING_DISCOVER.md](../../integrations/RAG_ANYTHING_DISCOVER.md) |
| [`../dspy/hold-sketch.json`](../dspy/hold-sketch.json) | `dspy-discover-import` | [DSPY_DISCOVER.md](../../integrations/DSPY_DISCOVER.md) |
| [`../instructor/hold-sketch.json`](../instructor/hold-sketch.json) | `instructor-discover-import` | [INSTRUCTOR_DISCOVER.md](../../integrations/INSTRUCTOR_DISCOVER.md) |
| [`../semantic-kernel/hold-sketch.json`](../semantic-kernel/hold-sketch.json) | `semantic-kernel-discover-import` | [SEMANTIC_KERNEL_DISCOVER.md](../../integrations/SEMANTIC_KERNEL_DISCOVER.md) |
| [`../mirascope/hold-sketch.json`](../mirascope/hold-sketch.json) | `mirascope-discover-import` | [MIRASCOPE_DISCOVER.md](../../integrations/MIRASCOPE_DISCOVER.md) |
| [`../outlines/hold-sketch.json`](../outlines/hold-sketch.json) | `outlines-discover-import` | [OUTLINES_DISCOVER.md](../../integrations/OUTLINES_DISCOVER.md) |
| [`../guardrails/hold-sketch.json`](../guardrails/hold-sketch.json) | `guardrails-discover-import` | [GUARDRAILS_DISCOVER.md](../../integrations/GUARDRAILS_DISCOVER.md) |
| [`../baml/hold-sketch.json`](../baml/hold-sketch.json) | `baml-discover-import` | [BAML_DISCOVER.md](../../integrations/BAML_DISCOVER.md) |
| [`../beeai/hold-sketch.json`](../beeai/hold-sketch.json) | `beeai-discover-import` | [BEEAI_DISCOVER.md](../../integrations/BEEAI_DISCOVER.md) |
| [`../agentscope/hold-sketch.json`](../agentscope/hold-sketch.json) | `agentscope-discover-import` | [AGENTSCOPE_DISCOVER.md](../../integrations/AGENTSCOPE_DISCOVER.md) |
| [`../atomic-agents/hold-sketch.json`](../atomic-agents/hold-sketch.json) | `atomic-agents-discover-import` | [ATOMIC_AGENTS_DISCOVER.md](../../integrations/ATOMIC_AGENTS_DISCOVER.md) |
| [`../swarms/hold-sketch.json`](../swarms/hold-sketch.json) | `swarms-discover-import` | [SWARMS_DISCOVER.md](../../integrations/SWARMS_DISCOVER.md) |
| [`../controlflow/hold-sketch.json`](../controlflow/hold-sketch.json) | `controlflow-discover-import` | [CONTROLFLOW_DISCOVER.md](../../integrations/CONTROLFLOW_DISCOVER.md) |
| [`../agent-framework/hold-sketch.json`](../agent-framework/hold-sketch.json) | `agent-framework-discover-import` | [AGENT_FRAMEWORK_DISCOVER.md](../../integrations/AGENT_FRAMEWORK_DISCOVER.md) |
| [`../composio/hold-sketch.json`](../composio/hold-sketch.json) | `composio-discover-import` | [COMPOSIO_DISCOVER.md](../../integrations/COMPOSIO_DISCOVER.md) |
| [`../e2b/hold-sketch.json`](../e2b/hold-sketch.json) | `e2b-discover-import` | [E2B_DISCOVER.md](../../integrations/E2B_DISCOVER.md) |
| [`../daytona/hold-sketch.json`](../daytona/hold-sketch.json) | `daytona-discover-import` | [DAYTONA_DISCOVER.md](../../integrations/DAYTONA_DISCOVER.md) |
| [`../modal/hold-sketch.json`](../modal/hold-sketch.json) | `modal-discover-import` | [MODAL_DISCOVER.md](../../integrations/MODAL_DISCOVER.md) |
| [`../marvin/hold-sketch.json`](../marvin/hold-sketch.json) | `marvin-discover-import` | [MARVIN_DISCOVER.md](../../integrations/MARVIN_DISCOVER.md) |
| [`../sglang/hold-sketch.json`](../sglang/hold-sketch.json) | `sglang-discover-import` | [SGLANG_DISCOVER.md](../../integrations/SGLANG_DISCOVER.md) |
| [`../vllm/hold-sketch.json`](../vllm/hold-sketch.json) | `vllm-discover-import` | [VLLM_DISCOVER.md](../../integrations/VLLM_DISCOVER.md) |
| [`../llama-cpp/hold-sketch.json`](../llama-cpp/hold-sketch.json) | `llama-cpp-discover-import` | [LLAMA_CPP_DISCOVER.md](../../integrations/LLAMA_CPP_DISCOVER.md) |
| [`../ollama/hold-sketch.json`](../ollama/hold-sketch.json) | `ollama-discover-import` | [OLLAMA_DISCOVER.md](../../integrations/OLLAMA_DISCOVER.md) |
| [`../lmdeploy/hold-sketch.json`](../lmdeploy/hold-sketch.json) | `lmdeploy-discover-import` | [LMDEPLOY_DISCOVER.md](../../integrations/LMDEPLOY_DISCOVER.md) |
| [`../haystack/hold-sketch.json`](../haystack/hold-sketch.json) | `haystack-discover-import` | [HAYSTACK_DISCOVER.md](../../integrations/HAYSTACK_DISCOVER.md) |
| [`../tensorrt-llm/hold-sketch.json`](../tensorrt-llm/hold-sketch.json) | `tensorrt-llm-discover-import` | [TENSORRT_LLM_DISCOVER.md](../../integrations/TENSORRT_LLM_DISCOVER.md) |
| [`../deepspeed/hold-sketch.json`](../deepspeed/hold-sketch.json) | `deepspeed-discover-import` | [DEEPSPEED_DISCOVER.md](../../integrations/DEEPSPEED_DISCOVER.md) |
| [`../unstructured/hold-sketch.json`](../unstructured/hold-sketch.json) | `unstructured-discover-import` | [UNSTRUCTURED_DISCOVER.md](../../integrations/UNSTRUCTURED_DISCOVER.md) |
| [`../chroma/hold-sketch.json`](../chroma/hold-sketch.json) | `chroma-discover-import` | [CHROMA_DISCOVER.md](../../integrations/CHROMA_DISCOVER.md) |
| [`../qdrant/hold-sketch.json`](../qdrant/hold-sketch.json) | `qdrant-discover-import` | [QDRANT_DISCOVER.md](../../integrations/QDRANT_DISCOVER.md) |
| [`../lancedb/hold-sketch.json`](../lancedb/hold-sketch.json) | `lancedb-discover-import` | [LANCEDB_DISCOVER.md](../../integrations/LANCEDB_DISCOVER.md) |
| [`../weaviate/hold-sketch.json`](../weaviate/hold-sketch.json) | `weaviate-discover-import` | [WEAVIATE_DISCOVER.md](../../integrations/WEAVIATE_DISCOVER.md) |
| [`../milvus/hold-sketch.json`](../milvus/hold-sketch.json) | `milvus-discover-import` | [MILVUS_DISCOVER.md](../../integrations/MILVUS_DISCOVER.md) |
| [`../mem0/hold-sketch.json`](../mem0/hold-sketch.json) | `mem0-discover-import` | [MEM0_DISCOVER.md](../../integrations/MEM0_DISCOVER.md) |
| [`../zep/hold-sketch.json`](../zep/hold-sketch.json) | `zep-discover-import` | [ZEP_DISCOVER.md](../../integrations/ZEP_DISCOVER.md) |
| [`../graphiti/hold-sketch.json`](../graphiti/hold-sketch.json) | `graphiti-discover-import` | [GRAPHITI_DISCOVER.md](../../integrations/GRAPHITI_DISCOVER.md) |
| [`../graphrag/hold-sketch.json`](../graphrag/hold-sketch.json) | `graphrag-discover-import` | [GRAPHRAG_DISCOVER.md](../../integrations/GRAPHRAG_DISCOVER.md) |
| [`../lightrag/hold-sketch.json`](../lightrag/hold-sketch.json) | `lightrag-discover-import` | [LIGHTRAG_DISCOVER.md](../../integrations/LIGHTRAG_DISCOVER.md) |
| [`../letta/hold-sketch.json`](../letta/hold-sketch.json) | `letta-discover-import` | [LETTA_DISCOVER.md](../../integrations/LETTA_DISCOVER.md) |
| [`../cognee/hold-sketch.json`](../cognee/hold-sketch.json) | `cognee-discover-import` | [COGNEE_DISCOVER.md](../../integrations/COGNEE_DISCOVER.md) |
| [`../fastmcp/hold-sketch.json`](../fastmcp/hold-sketch.json) | `fastmcp-discover-import` | [FASTMCP_DISCOVER.md](../../integrations/FASTMCP_DISCOVER.md) |
| [`../openhands/hold-sketch.json`](../openhands/hold-sketch.json) | `openhands-discover-import` | [OPENHANDS_DISCOVER.md](../../integrations/OPENHANDS_DISCOVER.md) |
| [`../firecrawl/hold-sketch.json`](../firecrawl/hold-sketch.json) | `firecrawl-discover-import` | [FIRECRAWL_DISCOVER.md](../../integrations/FIRECRAWL_DISCOVER.md) |
| [`../guidance/hold-sketch.json`](../guidance/hold-sketch.json) | `guidance-discover-import` | [GUIDANCE_DISCOVER.md](../../integrations/GUIDANCE_DISCOVER.md) |

ACG also ships a multi-fixture portfolio sketch ([`../acg/summary-portfolio.json`](../acg/summary-portfolio.json), same CLI) — covered by `tests.test_acg_discover_import`.

**Optional row builders** (compile partial rows → portable summaries): DAB, BrowseComp-Plus, MCPMark, and SkillEvaluator on [KGA](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent); abstain on [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) and [gemma-chart-reliability-benchmark](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark); Verdict on [Credit-Card-Tracker-App](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App).

Harbor / Terminal-Bench path picker: [`integrations/TERMINAL_BENCH_COMPOSE.md`](../../integrations/TERMINAL_BENCH_COMPOSE.md). Terminal-Bench-only sketches: [`../terminal-bench/README.md`](../terminal-bench/README.md).

**Importer count:** 174 offline `*-discover-import` sketch rows (enforced by `tests.test_portfolio_discover_smoke.EXPECTED_DISCOVER_IMPORTERS`; includes KGA AutoFA export).

**Ship gate:** after import, `tracebench discover-ship-gate` — see [`integrations/DISCOVER_SHIP_COMPOSE.md`](../../integrations/DISCOVER_SHIP_COMPOSE.md).

```bash
PYTHONPATH=src python3 -m unittest tests.test_portfolio_discover_smoke -v
```
