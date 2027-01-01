# Portfolio eval stack (TraceBench)

TraceBench is the **deterministic regression hub** for agent traces, tool-output context, and harness A/B stats. Sibling repos cover warehouse SQL, decisions, charts, and live feeds.

| Repo | Role |
|------|------|
| [knowledge-graph-data-agent](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent) | Export `context-benchmark` JSON from warehouse tool output; SkillEvaluator tier-1 on skills. |
| [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) | Simulator truth for ship/hold; DeepEval/Giskard-shaped exports offline. |
| [gemma-chart-reliability-benchmark](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark) | Synthetic chart gold when the failure mode is vision, not OTLP order. |
| [Near-Real-Time-Alerts](https://github.com/Rajkumar-Ravichandran/Near-Real-Time-Alerts) | Feed-health gates + RELAI discover export for dashboard agents. |
| [Credit-Card-Tracker-App](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App) | Frontend CI + agent-strace session pairing ([AGENT_TRACE.md](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App/blob/main/docs/integrations/AGENT_TRACE.md)). |

## Layers in this repo

| Layer | Doc | CLI / artifact |
|-------|-----|----------------|
| OTLP trace regression | README | `tracebench evaluate` |
| Agent gateway cost caps | [AGENTBUS.md](AGENTBUS.md), [AGENTBUS_COMPOSE.md](AGENTBUS_COMPOSE.md) | Receipt grade (agent-evals-lab) → OTLP; `max_total_cost_usd` + `required_tool` |
| Computer-use sandboxes | [NOCA.md](NOCA.md) | `noca-import` → ATIF → `score` / `compare`; [NOCA_DISCOVER.md](NOCA_DISCOVER.md) `noca-discover-import` |
| Context + evidence gates | [HEADROOM.md](HEADROOM.md), [KGA_TOOL_OUTPUT.md](KGA_TOOL_OUTPUT.md), [AGENT_EVAL_PLATFORM.md](AGENT_EVAL_PLATFORM.md) | `context-benchmark`, `general-case-context-import` |
| Agent Learning Kit runtime report | [AGENT_LEARNING_SIMULATION_REPORT.md](AGENT_LEARNING_SIMULATION_REPORT.md) | `agent-learning-report-import` (native report integrity and execution status; no RELAI gate) |
| Memory bank recall and system benchmarks | [HINDSIGHT.md](HINDSIGHT.md) | `evaluate` (OTLP suites), `hindsight-session-report`, `hindsight-benchmark-report` |
| Local agent session usage | [FREEHAND.md](FREEHAND.md) | `freehand-session-report` (offline budgets and redacted usage summary) |
| Need graphs (no judge) | [PROACTIVE_INQUIRER.md](PROACTIVE_INQUIRER.md) | optional `evidence_need_graph` on cases |
| Discover audits | [AGENT_EVAL_LOOP.md](AGENT_EVAL_LOOP.md), [PORTFOLIO_RELAI_STACK.md](PORTFOLIO_RELAI_STACK.md) | `context-relai-export`, Alerts-compatible JSON |
| AutoFA / agent-crop cards | [AUTOFA.md](AUTOFA.md), [AUTOFA_COMPOSE.md](AUTOFA_COMPOSE.md), [AGENT_CROP.md](AGENT_CROP.md) | KGA tier-1 rows → card export; `autofa-discover-import`, `agent-crop-discover-import` |
| OpenClaw security reports | [TINMAN_OPENCLAW.md](TINMAN_OPENCLAW.md), [CLAW_EVAL.md](CLAW_EVAL.md) | `tinman-openclaw-discover-import` + Pass^3 harness |
| MCP task regressions | [MCPMARK.md](MCPMARK.md) | `mcpmark-discover-import` (portable summary JSON) |
| Golden tool snapshots | [EVALVIEW.md](EVALVIEW.md) | `evalview-discover-import` (portable golden diff JSON) |
| Agent Skills rubrics | [AGENT_SKILLS_EVAL.md](AGENT_SKILLS_EVAL.md) | `agent-skills-eval-discover-import` (portable grading summary JSON) |
| Skill eval.yaml harness | [SKILLGRADE.md](SKILLGRADE.md) | `skillgrade-discover-import` (portable task pass_rate summary) |
| Terminal-Bench / Harbor ecosystem | [TERMINAL_BENCH_COMPOSE.md](TERMINAL_BENCH_COMPOSE.md) | import path picker (Harbor run vs RSI Eval vs paired WebsiteBench) |
| Harbor run failures | [HARBOR_RUN_DISCOVER.md](HARBOR_RUN_DISCOVER.md) | `harbor-run-discover-import` (portable per-task success summary) |
| τ-bench tool–user tasks | [TAU2_BENCH.md](TAU2_BENCH.md) | `tau2-discover-import` (portable simulation summary by domain/language) |
| FrontierHarness CLI configs | [FRONTIER_HARNESS.md](FRONTIER_HARNESS.md) | `frontier-harness-discover-import` (portable per-task pass/fail summary) |
| SanityHarness weighted eval | [SANITYHARNESS.md](SANITYHARNESS.md) | `sanityharness-discover-import` (portable `summary.json` task statuses) |
| RSI Eval Harbor-family trials | [RSI_EVAL.md](RSI_EVAL.md) | `rsi-eval-discover-import` (portable per-trial verifier summary) |
| DataAgentBench enterprise SQL | [DAB_DISCOVER.md](DAB_DISCOVER.md) | `dab-discover-import` (portable per-query `validate.py` summary) |
| BrowseComp-Plus deep research | [BROWSECOMP_DISCOVER.md](BROWSECOMP_DISCOVER.md) | `browsecomp-discover-import` (offline judge aggregate + retriever label) |
| Ledger abstain (GUI) | [EVIDENCE_LEDGERS.md](EVIDENCE_LEDGERS.md) | `evidence-ledger-baseline`, `evidence-ledger-score` |
| Harness A/B | [WEBSITE_BENCH.md](WEBSITE_BENCH.md), [WEBSITEBENCH_DISCOVER.md](WEBSITEBENCH_DISCOVER.md), [ROLLER.md](ROLLER.md), [CLAW_EVAL.md](CLAW_EVAL.md) | `harness-import-harbor-paired`, `websitebench-discover-import`, `harness-benchmark`, `claw-eval-discover-import` (Pass^3 portable summary) |
| Session pairing | [AGENT_TRACE.md](AGENT_TRACE.md) | paste `context-pr-evidence` with agent-strace |
| Skill static gates | [SKILL_EVALUATOR.md](SKILL_EVALUATOR.md), [SKILLEVALUATOR_DISCOVER.md](SKILLEVALUATOR_DISCOVER.md), [CLOUDFLARE_SECURITY_AUDIT.md](CLOUDFLARE_SECURITY_AUDIT.md) | `skillevaluator-discover-import` (portable tier-1 failure rollup), `cloudflare-security-audit-import` (finding verdicts and source locations) |
| QA agent findings | [VERDICT.md](VERDICT.md) | `verdict-discover-import` (portable Verdict open-finding rollup) |
| Abstain / false success | [ABSTAIN_DISCOVER.md](ABSTAIN_DISCOVER.md) | `abstain-discover-import` (ds-decision causal abstain rollup) |
| ResolveLab fault desks | [RESOLVELAB_DISCOVER.md](RESOLVELAB_DISCOVER.md) | `resolvelab-discover-import` (portable casedesk episode grades) |
| Tracely regression gate | [TRACELY_DISCOVER.md](TRACELY_DISCOVER.md) | `tracely-discover-import` (portable CI gate manifest) |
| TraceRecheck release manifest | [TRACERECHECK_DISCOVER.md](TRACERECHECK_DISCOVER.md) | `tracerecheck-discover-import` (portable recheck verdict) |
| Agent Eval Contract bundle | [AEC_DISCOVER.md](AEC_DISCOVER.md) | `aec-discover-import` (eval_run + eval_failures) |
| Tool Eval Bench rollup | [TEB_DISCOVER.md](TEB_DISCOVER.md) | `teb-discover-import` (scenario failure rollup) |
| Microsoft Waza skill eval | [WAZA_DISCOVER.md](WAZA_DISCOVER.md) | `waza-discover-import` (grader-weighted task rollup) |
| ZenML Kitaru session eval | [KITARU_DISCOVER.md](KITARU_DISCOVER.md) | `kitaru-discover-import` (EvaluatorResponse rollup) |
| Vercel agent-eval experiments | [VERCEL_AGENT_EVAL_DISCOVER.md](VERCEL_AGENT_EVAL_DISCOVER.md) | `vercel-agent-eval-discover-import` (EVAL.ts pass-rate rollup) |
| ParseBench 2 PDF parse | [PARSEBENCH_DISCOVER.md](PARSEBENCH_DISCOVER.md) | `parsebench-discover-import` (_next_score dimension rollup) |
| Strands Evals experiments | [STRANDS_EVAL_DISCOVER.md](STRANDS_EVAL_DISCOVER.md) | `strands-eval-discover-import` (case-failure rollup) |
| Roller bench_report/v1 | [ROLLER_BENCH_DISCOVER.md](ROLLER_BENCH_DISCOVER.md) | `roller-bench-discover-import` (unscored sample rollup; paired stats: [ROLLER.md](ROLLER.md)) |
| Microsoft ASSERT spec eval | [ASSERT_EVAL_DISCOVER.md](ASSERT_EVAL_DISCOVER.md) | `assert-eval-discover-import` (scores.jsonl dimension-flag rollup) |
| Waku Agent release gate | [WAKU_GATE_DISCOVER.md](WAKU_GATE_DISCOVER.md) | `waku-gate-discover-import` (make gate eval_report rollup) |
| Hindsight session feedback | [HINDSIGHT_SESSION_DISCOVER.md](HINDSIGHT_SESSION_DISCOVER.md) | `hindsight-session-discover-import` (session detail thought gate rollup) |
| SafeLabs ASI red-team | [SAFELABS_EVAL_DISCOVER.md](SAFELABS_EVAL_DISCOVER.md) | `safelabs-eval-discover-import` (ASI JSON run rollup) |
| ClawProBench OpenClaw scenarios | [CLAWPROBENCH_DISCOVER.md](CLAWPROBENCH_DISCOVER.md) | `clawprobench-discover-import` (graded scenario rollup) |
| AgentDojo injection suites | [AGENTDOJO_DISCOVER.md](AGENTDOJO_DISCOVER.md) | `agentdojo-discover-import` (security/utility pair rollup) |
| PinchBench OpenClaw tasks | [PINCHBENCH_DISCOVER.md](PINCHBENCH_DISCOVER.md) | `pinchbench-discover-import` (graded task rollup) |
| SeClaw-Bench security tasks | [SECLAW_DISCOVER.md](SECLAW_DISCOVER.md) | `seclaw-discover-import` (scores.json rollup) |
| Uber ADR detector bench | [ADR_DETECTOR_DISCOVER.md](ADR_DETECTOR_DISCOVER.md) | `adr-detector-discover-import` (confusion-matrix rollup) |
| Uber ADR-Bench execution | [ADR_BENCH_RUN_DISCOVER.md](ADR_BENCH_RUN_DISCOVER.md) | `adr-bench-run-discover-import` (summary.json distill) |
| Kevlar OWASP ASI red team | [KEVLAR_DISCOVER.md](KEVLAR_DISCOVER.md) | `kevlar-discover-import` (AIVSS rollup) |
| RELAI agent-eval-loop compare | [AGENT_EVAL_LOOP_DISCOVER.md](AGENT_EVAL_LOOP_DISCOVER.md) | `agent-eval-loop-discover-import` (summarize compare rollup) |
| Tencent AICGSecEval hybrid scan | [AICGSECEVAL_DISCOVER.md](AICGSECEVAL_DISCOVER.md) | `aicgseceval-discover-import` (scan output rollup) |
| CyberPlayground memory grade | [CYBERPLAYGROUND_DISCOVER.md](CYBERPLAYGROUND_DISCOVER.md) | `cyberplayground-discover-import` (tools/grade result.json rollup) |
| CyberPlayground web judge | [CYBERPLAYGROUND_WEB_DISCOVER.md](CYBERPLAYGROUND_WEB_DISCOVER.md) | `cyberplayground-web-discover-import` (case.py judge rollup) |
| SkillsBench skill composition | [SKILLSBENCH_DISCOVER.md](SKILLSBENCH_DISCOVER.md) | `skillsbench-discover-import` (BenchFlow eval rollup) |
| Future AGI simulations | [FUTUREAGI_DISCOVER.md](FUTUREAGI_DISCOVER.md) | `futureagi-discover-import` (scenario rollup) |
| NeMo Gym environment eval | [NEMOGYM_DISCOVER.md](NEMOGYM_DISCOVER.md) | `nemogym-discover-import` (repeat-aware eval rollup) |
| AgentEnv bundle tasks | [AGENTENV_DISCOVER.md](AGENTENV_DISCOVER.md) | `agentenv-discover-import` (verifier episode rollup) |
| ClawBench live-site browser tasks | [CLAWBENCH_DISCOVER.md](CLAWBENCH_DISCOVER.md) | `clawbench-discover-import` (request-check + judge rollup) |
| PandaProbe trace eval runs | [PANDAPROBE_DISCOVER.md](PANDAPROBE_DISCOVER.md) | `pandaprobe-discover-import` (eval-run metric rollup) |
| TraceRoot offline evaluate() runs | [TRACEROOT_DISCOVER.md](TRACEROOT_DISCOVER.md) | `traceroot-discover-import` (scorer-threshold vs case-error rollup) |
| agent-strace PR session review | [AGENTSTRACE_DISCOVER.md](AGENTSTRACE_DISCOVER.md) | `agentstrace-discover-import` (five-dimension review rollup) |
| Agentrail product readiness scans | [AGENTRAIL_DISCOVER.md](AGENTRAIL_DISCOVER.md) | `agentrail-discover-import` (layered check failure rollup) |
| Harness² recursive refinement | [HARNESS2_DISCOVER.md](HARNESS2_DISCOVER.md) | `harness2-discover-import` (probe regression vs compose reject) |
| Shannon pentest receipts | [SHANNON_DISCOVER.md](SHANNON_DISCOVER.md) | `shannon-discover-import` (gated exploited severities; hypotheses discarded) |
| iFixAi independent scorecards | [IFIXAI_DISCOVER.md](IFIXAI_DISCOVER.md) | `ifixai-discover-import` (self-eval vs judge divergence; mandatory B01/B08/P01) |
| MLE-bench Kaggle engineering | [MLEBENCH_DISCOVER.md](MLEBENCH_DISCOVER.md) | `mlebench-discover-import` (lite-split Any Medal % floor; medal vs submission gaps) |
| Prime Verifiers RL env rollouts | [VERIFIERS_DISCOVER.md](VERIFIERS_DISCOVER.md) | `verifiers-discover-import` (`plan_rollouts` fulfillment; episode.ok per task) |
| Giskard v3 Checks suites | [GISKARD_DISCOVER.md](GISKARD_DISCOVER.md) | `giskard-discover-import` (full scenario check coverage vs static SkillEvaluator tier-1) |
| Langfuse trace eval scores | [LANGFUSE_DISCOVER.md](LANGFUSE_DISCOVER.md) | `langfuse-discover-import` (named-score sample coverage + pass-rate floor) |
| Opik dataset experiments | [OPIK_DISCOVER.md](OPIK_DISCOVER.md) | `opik-discover-import` (per-metric dataset item coverage + pass-rate floor) |
| LangWatch agent scenarios | [LANGWATCH_DISCOVER.md](LANGWATCH_DISCOVER.md) | `langwatch-discover-import` (judge criterion run coverage + pass-rate floor) |
| Arize Phoenix playground | [PHOENIX_DISCOVER.md](PHOENIX_DISCOVER.md) | `phoenix-discover-import` (span evaluator annotation coverage + pass-rate floor) |
| Confident AI DeepEval golden tests | [DEEPEVAL_DISCOVER.md](DEEPEVAL_DISCOVER.md) | `deepeval-discover-import` (per-metric golden test-case coverage + pass-rate floor) |
| TruLens feedback tracking | [TRULENS_DISCOVER.md](TRULENS_DISCOVER.md) | `trulens-discover-import` (per-feedback record coverage + pass-rate floor) |
| OpenLit OTel guardrails | [OPENLIT_DISCOVER.md](OPENLIT_DISCOVER.md) | `openlit-discover-import` (per-guardrail span coverage + pass-rate floor) |
| OpenLLMetry GenAI eval spans | [OPENLLMETRY_DISCOVER.md](OPENLLMETRY_DISCOVER.md) | `openllmetry-discover-import` (per-instrumentation eval-attribute coverage) |
| MLflow GenAI scorers | [MLFLOW_DISCOVER.md](MLFLOW_DISCOVER.md) | `mlflow-discover-import` (per-scorer assessment coverage + pass-rate floor) |
| Saved MLflow GenAI evaluation rows | [MLFLOW_EVALUATION_RESULT.md](MLFLOW_EVALUATION_RESULT.md) | `mlflow-evaluation-import` (row-level score coverage, missing feedback, and scorer errors) |
| Laminar eval suites | [LAMINAR_DISCOVER.md](LAMINAR_DISCOVER.md) | `laminar-discover-import` (per-case run coverage + pass-rate floor) |
| Helicone gateway eval properties | [HELICONE_DISCOVER.md](HELICONE_DISCOVER.md) | `helicone-discover-import` (per-property request-log coverage + pass-rate floor) |
| LiteLLM router deployments | [LITELLM_DISCOVER.md](LITELLM_DISCOVER.md) | `litellm-discover-import` (per-deployment request success coverage + rate floor) |
| Garak LLM vulnerability probes | [GARAK_DISCOVER.md](GARAK_DISCOVER.md) | `garak-discover-import` (per-probe safe-attempt coverage + safe-rate floor; vs promptfoo assertions) |
| Portkey gateway guardrail policies | [PORTKEY_DISCOVER.md](PORTKEY_DISCOVER.md) | `portkey-discover-import` (per-policy guardrail check coverage + clean-rate floor) |
| Agenta testset variant evaluators | [AGENTA_DISCOVER.md](AGENTA_DISCOVER.md) | `agenta-discover-import` (per-evaluator testset row coverage on a pinned variant label) |
| Evidently LLM test descriptors | [EVIDENTLY_DISCOVER.md](EVIDENTLY_DISCOVER.md) | `evidently-discover-import` (per-descriptor snapshot sample coverage + pass-rate floor) |
| OpenAI Evals registry tasks | [OPENAI_EVALS_DISCOVER.md](OPENAI_EVALS_DISCOVER.md) | `openai-evals-discover-import` (per-task suite sample coverage + pass-rate floor) |
| Eleuther lm-evaluation-harness tasks | [LM_EVAL_HARNESS_DISCOVER.md](LM_EVAL_HARNESS_DISCOVER.md) | `lm-eval-harness-discover-import` (per-task few-shot doc coverage + metric floor) |
| ModelScope EvalScope benchmarks | [EVALSCOPE_DISCOVER.md](EVALSCOPE_DISCOVER.md) | `evalscope-discover-import` (per-task native suite sample coverage + score floor) |
| RouteLLM router policy eval | [ROUTELLM_DISCOVER.md](ROUTELLM_DISCOVER.md) | `routellm-discover-import` (per-route policy win-rate coverage on RouterBench; vs LiteLLM deployments) |
| RagaAI Catalyst experiment metrics | [RAGAAI_CATALYST_DISCOVER.md](RAGAAI_CATALYST_DISCOVER.md) | `ragaai-catalyst-discover-import` (per-metric dataset row coverage on Catalyst experiments; vs DeepEval goldens) |
| Agno team session eval | [AGNO_DISCOVER.md](AGNO_DISCOVER.md) | `agno-discover-import` (per-session tool-step coverage by team_mode; vs generic harness task rollups) |
| Pydantic AI tool validation | [PYDANTIC_AI_DISCOVER.md](PYDANTIC_AI_DISCOVER.md) | `pydantic-ai-discover-import` (per-tool Pydantic schema validation on agent runs; vs Agno session steps) |
| smolagents CodeAgent | [SMOLAGENTS_DISCOVER.md](SMOLAGENTS_DISCOVER.md) | `smolagents-discover-import` (per-code-step interpreter coverage on CodeAgent runs; vs Pydantic tool validation) |
| browserbase/mcp or browserbase/sdk hosted browser infra for agents | [BROWSERBASE_DISCOVER.md](BROWSERBASE_DISCOVER.md) | `browserbase-discover-import` (per-session connect latency, page load budget, concurrent tab ceiling; not Stagehand action rows or browser-use navigation steps) |
| browser-use agents | [BROWSER_USE_DISCOVER.md](BROWSER_USE_DISCOVER.md) | `browser-use-discover-import` (per-DOM/navigation-step action coverage on browser automation runs; vs smolagents code interpreter) |
| crewAI crews | [CREWAI_DISCOVER.md](CREWAI_DISCOVER.md) | `crewai-discover-import` (per-crew-task delegation coverage on multi-agent Crew runs; vs browser navigation) |
| langchain-ai/langchain LCEL runnable chains | [LANGCHAIN_DISCOVER.md](LANGCHAIN_DISCOVER.md) | `langchain-discover-import` (per-LCEL-runnable-step execution/tool/latency coverage; vs mem0 memory slots) |
| LangGraph stateful graphs | [LANGGRAPH_DISCOVER.md](LANGGRAPH_DISCOVER.md) | `langgraph-discover-import` (per-graph-node edge/interrupt/retry coverage on checkpointed runs; vs crew task delegation) |
| AutoGen group chats | [AUTOGEN_DISCOVER.md](AUTOGEN_DISCOVER.md) | `autogen-discover-import` (per-agent-turn coverage in group chats; vs LangGraph node edges or crew task delegation) |
| LlamaIndex agentic RAG | [LLAMA_INDEX_DISCOVER.md](LLAMA_INDEX_DISCOVER.md) | `llama-index-discover-import` (per-workflow-step RAG coverage; vs LangGraph node interrupts or AutoGen chat turns) |
| run-llama/llama_parse document API | [LLAMAPARSE_DISCOVER.md](LLAMAPARSE_DISCOVER.md) | `llamaparse-discover-import` (per-document page parse coverage; vs Unstructured partition rows or ParseBench dimensions) |
| neo4j-labs/llm-graph-builder docs→knowledge graph for GraphRAG agents | [LLM_GRAPH_BUILDER_DISCOVER.md](LLM_GRAPH_BUILDER_DISCOVER.md) | `llm-graph-builder-discover-import` (per-source-chunk entity/ relation materialization; vs Graphiti episode merges or GraphRAG community reports) |
| pathway-ai/pathway streaming RAG ingest | [PATHWAY_DISCOVER.md](PATHWAY_DISCOVER.md) | `pathway-discover-import` (per-stream-operator batch commit and watermark lag coverage; vs LlamaParse document pages or Haystack RAG components) |
| docling-project/docling PDF/layout conversion | [DOCLING_DISCOVER.md](DOCLING_DISCOVER.md) | `docling-discover-import` (per-conversion-stage layout coverage; vs Pathway stream operators or LlamaParse document pages) |
| opendatalab/MinerU PDF-to-markdown extraction | [MINERU_DISCOVER.md](MINERU_DISCOVER.md) | `mineru-discover-import` (per-content-block-type extraction coverage; vs Docling conversion stages or Unstructured partition rows) |
| datalab-to/marker fast PDF→markdown layout heuristics | [MARKER_DISCOVER.md](MARKER_DISCOVER.md) | `marker-discover-import` (per-page assembly coverage; vs MinerU block types or Docling stages) |
| datalab-to/surya document OCR + layout detection | [SURYA_DISCOVER.md](SURYA_DISCOVER.md) | `surya-discover-import` (per-layout-region-type detection coverage; vs Marker page assembly or MinerU block types) |
| allenai/olmocr VLM-based PDF OCR pipeline | [OLMOCR_DISCOVER.md](OLMOCR_DISCOVER.md) | `olmocr-discover-import` (per-page VLM transcript fidelity; vs Surya layout regions or Marker page assembly) |
| PaddlePaddle/PaddleOCR det+rec OCR stack | [PADDLEOCR_DISCOVER.md](PADDLEOCR_DISCOVER.md) | `paddleocr-discover-import` (per-text-line det+rec coverage; vs olmOCR page tokens or Surya layout boxes) |
| facebookresearch/nougat academic PDF→markdown LaTeX | [NOUGAT_DISCOVER.md](NOUGAT_DISCOVER.md) | `nougat-discover-import` (per-academic-block-kind decode coverage; vs olmOCR page tokens or PaddleOCR text lines) |
| deepseek-ai/DeepSeek-OCR document tiling VLM OCR | [DEEPSEEK_OCR_DISCOVER.md](DEEPSEEK_OCR_DISCOVER.md) | `deepseek-ocr-discover-import` (per-document-tile VLM read coverage; vs olmOCR whole-page tokens or Nougat block kinds) |
| jlowin/fastmcp Python MCP server framework | [FASTMCP_DISCOVER.md](FASTMCP_DISCOVER.md) | `fastmcp-discover-import` (per-registered MCP tool invocation + schema exercise; not browser-use action steps or Stagehand DOM nodes) |
| All-Hands-AI/OpenHands autonomous dev agent sandbox | [OPENHANDS_DISCOVER.md](OPENHANDS_DISCOVER.md) | `openhands-discover-import` (per-agent-iteration sandbox action + check coverage; not FastMCP tool rows or browser-use navigation steps) |
| camel-ai/camel multi-agent communication framework | [CAMEL_DISCOVER.md](CAMEL_DISCOVER.md) | `camel-discover-import` (per-society-role turn + tool-call coverage; not OpenHands iteration rows or crewAI crew-task delegation) |
| a2aproject/A2A Agent2Agent inter-agent messaging protocol | [A2A_DISCOVER.md](A2A_DISCOVER.md) | `a2a-discover-import` (per-message-kind delivery + payload-field coverage; not CAMEL role turns or FastMCP tool invocations) |
| google/adk-python Google Agent Development Kit | [ADK_DISCOVER.md](ADK_DISCOVER.md) | `adk-discover-import` (per-session tool call + args-field coverage; not A2A message kinds or FastMCP MCP tool lists) |
| Skyvern-AI/skyvern browser automation workflow agents | [SKYVERN_DISCOVER.md](SKYVERN_DISCOVER.md) | `skyvern-discover-import` (per-step success rate, captcha/block budget, workflow duration ceiling; not Mastra branch checks or Bee handoffs) |
| mastra-ai/mastra TypeScript agent workflows | [MASTRA_DISCOVER.md](MASTRA_DISCOVER.md) | `mastra-discover-import` (per-workflow-step execution coverage; not ADK session tools or LangGraph nodes if distinct) |
| i-am-bee/beeai-framework IBM Bee multi-agent swarms | [BEEAI_DISCOVER.md](BEEAI_DISCOVER.md) | `beeai-discover-import` (per-agent-role task + handoff coverage; not Mastra workflow steps or CAMEL society roles) |
| modelscope/agentscope multi-agent dev platform | [AGENTSCOPE_DISCOVER.md](AGENTSCOPE_DISCOVER.md) | `agentscope-discover-import` (per-pipeline-stage participant routing; not Bee agent roles) |
| BrainInc/atomic-agents composable atomic capabilities | [ATOMIC_AGENTS_DISCOVER.md](ATOMIC_AGENTS_DISCOVER.md) | `atomic-agents-discover-import` (per-capability-slot binding coverage; not AgentScope pipeline stages) |
| kyegomez/swarms multi-agent swarm orchestration | [SWARMS_DISCOVER.md](SWARMS_DISCOVER.md) | `swarms-discover-import` (per-swarm-member duty + collaboration graph coverage; not Bee handoffs or Atomic capability slots) |
| PrefectHQ/ControlFlow structured LLM control flow | [CONTROLFLOW_DISCOVER.md](CONTROLFLOW_DISCOVER.md) | `controlflow-discover-import` (per-flow-task context + dependency coverage; not Mastra workflow steps or Marvin orchestration tasks) |
| microsoft/agent-framework Microsoft Agent Framework | [AGENT_FRAMEWORK_DISCOVER.md](AGENT_FRAMEWORK_DISCOVER.md) | `agent-framework-discover-import` (per-framework-plugin hook coverage; not Google ADK session tools or ControlFlow flow-task deps) |
| ComposioHQ/composio agent tool/action integrations | [COMPOSIO_DISCOVER.md](COMPOSIO_DISCOVER.md) | `composio-discover-import` (per-connected-app action execution; not Agent Framework plugin hooks or ControlFlow flow-task deps) |
| e2b-dev/E2B cloud sandboxes for agents | [E2B_DISCOVER.md](E2B_DISCOVER.md) | `e2b-discover-import` (per-sandbox resource-kind utilization; not OpenHands iteration actions or Composio app actions) |
| daytonaio/daytona dev workspaces for AI agents | [DAYTONA_DISCOVER.md](DAYTONA_DISCOVER.md) | `daytona-discover-import` (per-workspace service reachability; not e2b sandbox resource kinds) |
| modal-labs/modal serverless GPU for ML agents | [MODAL_DISCOVER.md](MODAL_DISCOVER.md) | `modal-discover-import` (per-function cold-start + GPU/CPU quota + concurrency ceiling; not e2b sandbox kinds or Daytona ports) |
| AgentOps-AI/agentops agent observability / session monitoring | [AGENTOPS_DISCOVER.md](AGENTOPS_DISCOVER.md) | `agentops-discover-import` (per-session step coverage + tool-call failure rate + duration ceiling; not Langfuse scores, Phoenix playground evals, or Helicone gateway properties) |
| runpod/runpod-python GPU cloud for inference and agents | [RUNPOD_DISCOVER.md](RUNPOD_DISCOVER.md) | `runpod-discover-import` (per-pod GPU utilization headroom + queue wait vs budget + endpoint cold-start; not Modal function quotas, e2b sandbox kinds, or Daytona workspace ports) |
| northflank/northflank deploy and run containers for teams/agents | [NORTHFLANK_DISCOVER.md](NORTHFLANK_DISCOVER.md) | `northflank-discover-import` (per-service health-check pass rate + deployment revision lag + autoscaling headroom; not RunPod GPU pods, Modal functions, or Daytona workspace ports) |
| blaxel-ai/blaxel agent sandboxes / isolated execution for AI agents | [BLAXEL_DISCOVER.md](BLAXEL_DISCOVER.md) | `blaxel-discover-import` (per-sandbox network egress budget + filesystem quota headroom + session TTL ceiling; not e2b resource kinds, Daytona workspace ports, or Northflank service rollups) |
| carlostapiacl/sandbox-conformance runnable sandbox security contracts | [SANDBOX_CONFORMANCE_DISCOVER.md](SANDBOX_CONFORMANCE_DISCOVER.md) | `sandbox-conformance-discover-import` (per-contract escape and control-break results from a published run; does not execute probes) |
| baserun-ai/baserun SDK for testing/evaluating LLM apps and agents in prod-like runs | [BASERUN_DISCOVER.md](BASERUN_DISCOVER.md) | `baserun-discover-import` (per-experiment case coverage vs budget, latency p95 vs ceiling, cost milli vs cap; not AgentOps sessions, Langfuse scores, or Braintrust autoeval grader rollups) |
| HKUDS/RAG-Anything multimodal RAG pipeline | [RAG_ANYTHING_DISCOVER.md](RAG_ANYTHING_DISCOVER.md) | `rag-anything-discover-import` (per-modality bundle coverage with cross-modal link fusion ceiling; vs MinerU block types or LightRAG clusters) |
| DSPy programmatic LM opt | [DSPY_DISCOVER.md](DSPY_DISCOVER.md) | `dspy-discover-import` (per-module compile/eval coverage; vs LlamaIndex retrieval steps or LangGraph node interrupts) |
| Instructor structured outputs | [INSTRUCTOR_DISCOVER.md](INSTRUCTOR_DISCOVER.md) | `instructor-discover-import` (per-response-field Pydantic validation; vs DSPy module scoring) |
| Microsoft Semantic Kernel plugins | [SEMANTIC_KERNEL_DISCOVER.md](SEMANTIC_KERNEL_DISCOVER.md) | `semantic-kernel-discover-import` (per-plugin-function invoke coverage; vs Instructor field validation) |
| Mirascope decorated calls | [MIRASCOPE_DISCOVER.md](MIRASCOPE_DISCOVER.md) | `mirascope-discover-import` (per-decorated-call coverage; vs Semantic Kernel plugin invokes) |
| Outlines constrained generation | [OUTLINES_DISCOVER.md](OUTLINES_DISCOVER.md) | `outlines-discover-import` (per-guide-step constraint coverage; vs Mirascope parse failures) |
| Guardrails LLM validation rails | [GUARDRAILS_DISCOVER.md](GUARDRAILS_DISCOVER.md) | `guardrails-discover-import` (per-validator check coverage; vs Outlines guide steps) |
| BoundaryML typed BAML functions | [BAML_DISCOVER.md](BAML_DISCOVER.md) | `baml-discover-import` (per-function schema coverage; vs Guardrails validator rails) |
| Prefect Marvin structured tasks | [MARVIN_DISCOVER.md](MARVIN_DISCOVER.md) | `marvin-discover-import` (per-task orchestration coverage; vs BAML function schema rows) |
| SGLang structured LLM serving | [SGLANG_DISCOVER.md](SGLANG_DISCOVER.md) | `sglang-discover-import` (per-serving-batch RadixAttention coverage; vs Marvin orchestration tasks) |
| vLLM PagedAttention LLM serving | [VLLM_DISCOVER.md](VLLM_DISCOVER.md) | `vllm-discover-import` (per-scheduler-slot coverage; vs SGLang serving-batch rows) |
| ggml-org/llama.cpp edge/local GGUF inference | [LLAMA_CPP_DISCOVER.md](LLAMA_CPP_DISCOVER.md) | `llama-cpp-discover-import` (per-inference-slot ctx/batch/thermal coverage; vs Firecrawl crawl pages) |
| ollama/ollama local model pull & serve runtime | [OLLAMA_DISCOVER.md](OLLAMA_DISCOVER.md) | `ollama-discover-import` (per-model-layer pull/disk/startup coverage; vs llama.cpp inference slots) |
| jina-ai/Reader URL → clean markdown for LLM/RAG | [JINA_READER_DISCOVER.md](JINA_READER_DISCOVER.md) | `jina-reader-discover-import` (per-fetch-chunk chunk/token/render coverage; vs Firecrawl crawl pages) |
| ScrapeGraphAI/Scrapegraph-ai LLM-guided scrape graphs | [SCRAPEGRAPH_DISCOVER.md](SCRAPEGRAPH_DISCOVER.md) | `scrapegraph-discover-import` (per-graph-node field/hallucination coverage; vs Jina Reader chunks) |
| InternLM LMDeploy TurboMind serving | [LMDEPLOY_DISCOVER.md](LMDEPLOY_DISCOVER.md) | `lmdeploy-discover-import` (per-inference-pipeline-stage coverage; vs Guidance template steps) |
| deepset Haystack RAG / agent pipelines | [HAYSTACK_DISCOVER.md](HAYSTACK_DISCOVER.md) | `haystack-discover-import` (per-pipeline-component RAG coverage; vs LMDeploy inference stages) |
| NVIDIA TensorRT-LLM optimized inference engines | [TENSORRT_LLM_DISCOVER.md](TENSORRT_LLM_DISCOVER.md) | `tensorrt-llm-discover-import` (per-engine-build fusion/workspace/latency coverage; vs Haystack RAG components) |
| Microsoft DeepSpeed ZeRO distributed training | [DEEPSPEED_DISCOVER.md](DEEPSPEED_DISCOVER.md) | `deepspeed-discover-import` (per-ZeRO-shard param/comm/overflow coverage; vs TensorRT-LLM engine builds) |
| Unstructured-IO document ETL for LLM/RAG | [UNSTRUCTURED_DISCOVER.md](UNSTRUCTURED_DISCOVER.md) | `unstructured-discover-import` (per-document partition element/table/OCR coverage; vs DeepSpeed ZeRO shards) |
| chroma-core/Chroma embedded vector DB | [CHROMA_DISCOVER.md](CHROMA_DISCOVER.md) | `chroma-discover-import` (per-collection segment index/latency/drift coverage; vs Unstructured document partitions) |
| qdrant/qdrant vector search engine | [QDRANT_DISCOVER.md](QDRANT_DISCOVER.md) | `qdrant-discover-import` (per-payload index filter/ef/recall coverage; vs Chroma collection segments) |
| lancedb/lancedb columnar vector tables | [LANCEDB_DISCOVER.md](LANCEDB_DISCOVER.md) | `lancedb-discover-import` (per-table fragment compaction/index/staleness coverage; vs Qdrant payload indexes) |
| weaviate/weaviate hybrid vector + GraphQL store | [WEAVIATE_DISCOVER.md](WEAVIATE_DISCOVER.md) | `weaviate-discover-import` (per-class shard object/BM25/hybrid-recall coverage; vs LanceDB table fragments) |
| milvus-io/milvus distributed vector database | [MILVUS_DISCOVER.md](MILVUS_DISCOVER.md) | `milvus-discover-import` (per-partition segment flush/seal/consistency coverage; vs Weaviate class shards) |
| mem0ai/mem0 long-term memory layer for agents | [MEM0_DISCOVER.md](MEM0_DISCOVER.md) | `mem0-discover-import` (per-memory-slot fact/recall/staleness retention coverage; vs Milvus partition segments) |
| getzep/zep temporal knowledge graph memory | [ZEP_DISCOVER.md](ZEP_DISCOVER.md) | `zep-discover-import` (per-session-episode fact/edge/temporal-drift graph coverage; vs LangChain LCEL runnable steps) |
| getzep/graphiti temporal knowledge graph for agents | [GRAPHITI_DISCOVER.md](GRAPHITI_DISCOVER.md) | `graphiti-discover-import` (per-episode entity merge/edge-churn/temporal-conflict coverage; vs Zep session_rollup shards) |
| microsoft/graphrag community-summary index | [GRAPHRAG_DISCOVER.md](GRAPHRAG_DISCOVER.md) | `graphrag-discover-import` (per-community report generation/claims/leakage coverage; vs LightRAG vector hits) |
| HKUDS/LightRAG graph+vector dual-level RAG | [LIGHTRAG_DISCOVER.md](LIGHTRAG_DISCOVER.md) | `lightrag-discover-import` (per-community cluster dual-index node/vector-hit/drift coverage; vs Graphiti episode shards) |
| letta-ai/letta stateful agents / MemGPT core memory | [LETTA_DISCOVER.md](LETTA_DISCOVER.md) | `letta-discover-import` (per-core-memory-block slots/tool/context coverage; vs Zep session episodes) |
| topoteretes/cognee knowledge graph memory | [COGNEE_DISCOVER.md](COGNEE_DISCOVER.md) | `cognee-discover-import` (per-ingest-node triple/embed/graph-drift coverage; vs Letta core memory blocks) |
| mendableai/firecrawl web crawl/scrape | [FIRECRAWL_DISCOVER.md](FIRECRAWL_DISCOVER.md) | `firecrawl-discover-import` (per-crawl-page fetch/block/depth coverage; vs Cognee ingest nodes) |
| Guidance constrained interleaved DSL | [GUIDANCE_DISCOVER.md](GUIDANCE_DISCOVER.md) | `guidance-discover-import` (per-template-step branch/token coverage; vs vLLM scheduler slots) |
| AutoEvals LLM graders | [AUTOEVALS_DISCOVER.md](AUTOEVALS_DISCOVER.md) | `autoevals-discover-import` (per-grader example coverage + pass-rate floor) |
| LangSmith dataset evaluators | [LANGSMITH_DISCOVER.md](LANGSMITH_DISCOVER.md) | `langsmith-discover-import` (per-evaluator dataset row coverage + pass-rate floor) |
| Weave evaluation scorers | [WEAVE_DISCOVER.md](WEAVE_DISCOVER.md) | `weave-discover-import` (per-scorer example coverage + pass-rate floor) |
| Ragas RAG sample metrics | [RAGAS_DISCOVER.md](RAGAS_DISCOVER.md) | `ragas-discover-import` (per-metric sample coverage + pass-rate floor) |
| Promptfoo YAML assertions | [PROMPTFOO_DISCOVER.md](PROMPTFOO_DISCOVER.md) | `promptfoo-discover-import` (per-assertion prompt row coverage + pass-rate floor) |
| Judgeval agent judges | [JUDGEVAL_DISCOVER.md](JUDGEVAL_DISCOVER.md) | `judgeval-discover-import` (per-judge trace label coverage + positive-rate floor) |

## Local smoke (CI mirror)

```bash
pip install -e .
tracebench context-benchmark examples/context-benchmark.json
tracebench context-pr-evidence examples/kga-sql-context-smoke.json
tracebench harness-import-harbor-paired examples/roller/wildclaw-paired-sketch.json --json-out /tmp/h.json
tracebench harness-benchmark /tmp/h.json --bootstrap 100
tracebench evidence-ledger-baseline --inputs examples/evidence-ledgers/inputs.jsonl --json-out /tmp/evidence-pred.jsonl
tracebench evidence-ledger-score --inputs examples/evidence-ledgers/inputs.jsonl --labels examples/evidence-ledgers/labels.jsonl /tmp/evidence-pred.jsonl --json-out /tmp/evidence-report.json
tracebench general-case-context-import examples/agent-eval-platform/tool-calling-sketch.jsonl --benchmark-id smoke --json-out /tmp/general-context.json
tracebench mcpmark-discover-import examples/mcpmark/report-sketch.json --json-out /tmp/mcpmark-discover.json
tracebench evalview-discover-import examples/evalview/diff-sketch.json --json-out /tmp/evalview-discover.json
tracebench agent-skills-eval-discover-import examples/agent-skills-eval/report-sketch.json --json-out /tmp/skills-eval-discover.json
tracebench skillgrade-discover-import examples/skillgrade/summary-sketch.json --json-out /tmp/skillgrade-discover.json
tracebench harbor-run-discover-import examples/harbor/run-summary-sketch.json --json-out /tmp/harbor-run-discover.json
tracebench tau2-discover-import examples/tau2/run-summary-sketch.json --json-out /tmp/tau2-discover.json
tracebench claw-eval-discover-import examples/claw-eval/pass3-summary-sketch.json --json-out /tmp/claw-eval-discover.json
tracebench frontier-harness-discover-import examples/frontier-harness/run-summary-sketch.json --json-out /tmp/frontier-harness-discover.json
tracebench sanityharness-discover-import examples/sanityharness/summary-sketch.json --json-out /tmp/sanityharness-discover.json
tracebench rsi-eval-discover-import examples/rsi-eval/run-summary-sketch.json --json-out /tmp/rsi-eval-discover.json
tracebench dab-discover-import examples/dab/summary-sketch.json --json-out /tmp/dab-discover.json
tracebench browsecomp-discover-import examples/browsecomp/summary-sketch.json --json-out /tmp/browsecomp-discover.json
tracebench skillevaluator-discover-import examples/skillevaluator/summary-sketch.json --json-out /tmp/skillevaluator-discover.json
tracebench cloudflare-security-audit-import examples/cloudflare-security-audit/findings-sketch.json --json-out /tmp/cloudflare-security-discover.json
tracebench verdict-discover-import examples/verdict/summary-sketch.json --json-out /tmp/verdict-discover.json
tracebench abstain-discover-import examples/abstain/summary-sketch.json --json-out /tmp/abstain-discover.json
# unittest: tests.test_portfolio_discover_smoke (174 offline discover-import rows; examples/portable-discover/README.md)
# unittest: tests.test_discover_ship_gate (discover-ship-gate CLI; DISCOVER_SHIP_COMPOSE.md)
```

**Cross-repo abstain compose:** ds-decision + ChartScope `abstain_portfolio_export` + `evidence-ledger-score` share `false_successes` gates — tracker `github-portfolio/ABSTAIN_GATE_COMPOSE.md`.

**Hub discover compose:** agent-evals-lab [`DISCOVER_COMPOSE_CATALOG.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_COMPOSE_CATALOG.md) (**165** trend + **4** portfolio compose guides); **175** sketch manifest (`verify_discover_ship_sketches.py`) — owners [`DISCOVER_SHIP_MANIFEST_INDEX.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_SHIP_MANIFEST_INDEX.md); gate [`portfolio_goal_verify.sh`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/scripts/portfolio_goal_verify.sh) — see [DISCOVER_SHIP_COMPOSE.md](DISCOVER_SHIP_COMPOSE.md).

Trend intake: improvement workspace `github-portfolio/TREND_LEDGER.jsonl` and `WEEKLY_TREND_SCAN.md`.
