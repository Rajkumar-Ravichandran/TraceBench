# Portfolio RELAI / discover stack

Three repos emit **compatible discover-shaped audit JSON** without calling RELAI Harbor or LLM graders in CI.

```mermaid
flowchart LR
  subgraph pinned ["Pinned regression"]
    TB_CTX["TraceBench context-benchmark"]
    TB_RELAI["tracebench context-relai-export"]
    FEED["Alerts feed_health_gates"]
    FEED_RELAI["--relai-out"]
  end
  subgraph discover ["Human / RELAI discover"]
    DISC["agent-eval-loop discover"]
  end
  KGA["KGA export_tracebench_context"] --> TB_CTX
  TB_CTX --> TB_RELAI
  TB_RELAI --> DISC
  SWEEP["source-health.json"] --> FEED
  FEED --> FEED_RELAI
  FEED_RELAI --> DISC
  AUTOFA["autofa-discover-import"] --> DISC
  CROP["agent-crop-discover-import"] --> DISC
  TINMAN["tinman-openclaw-discover-import"] --> DISC
  MCPMARK["mcpmark-discover-import"] --> DISC
  EVALVIEW["evalview-discover-import"] --> DISC
  SKILLSEVAL["agent-skills-eval-discover-import"] --> DISC
  SKILLGRADE["skillgrade-discover-import"] --> DISC
  HARBORRUN["harbor-run-discover-import"] --> DISC
  TAU2["tau2-discover-import"] --> DISC
  CLAWEVAL["claw-eval-discover-import"] --> DISC
  FRONTIER["frontier-harness-discover-import"] --> DISC
  SANITY["sanityharness-discover-import"] --> DISC
  RSIEVAL["rsi-eval-discover-import"] --> DISC
  DAB["dab-discover-import"] --> DISC
  BC["browsecomp-discover-import"] --> DISC
  SKILLEVAL["skillevaluator-discover-import"] --> DISC
  VERDICT["verdict-discover-import"] --> DISC
  ABSTAIN["abstain-discover-import"] --> DISC
  ACG["acg-discover-import"] --> DISC
  RESOLVE["resolvelab-discover-import"] --> DISC
  TRACELY["tracely-discover-import"] --> DISC
  TRACERECHECK["tracerecheck-discover-import"] --> DISC
  AEC["aec-discover-import"] --> DISC
  TEB["teb-discover-import"] --> DISC
  WAZA["waza-discover-import"] --> DISC
  KITARU["kitaru-discover-import"] --> DISC
  VAE["vercel-agent-eval-discover-import"] --> DISC
  PB["parsebench-discover-import"] --> DISC
  SE["strands-eval-discover-import"] --> DISC
  RB["roller-bench-discover-import"] --> DISC
  ASE["assert-eval-discover-import"] --> DISC
  WG["waku-gate-discover-import"] --> DISC
  HS["hindsight-session-discover-import"] --> DISC
  SL["safelabs-eval-discover-import"] --> DISC
  CPB["clawprobench-discover-import"] --> DISC
  ADJ["agentdojo-discover-import"] --> DISC
  PB["pinchbench-discover-import"] --> DISC
  SLW["seclaw-discover-import"] --> DISC
  ADR["adr-detector-discover-import"] --> DISC
  KVL["kevlar-discover-import"] --> DISC
  REL["agent-eval-loop-discover-import"] --> DISC
  ADRR["adr-bench-run-discover-import"] --> DISC
  AICG["aicgseceval-discover-import"] --> DISC
  CP["cyberplayground-discover-import"] --> DISC
  CPW["cyberplayground-web-discover-import"] --> DISC
  SB["skillsbench-discover-import"] --> DISC
  NG["nemogym-discover-import"] --> DISC
  AE["agentenv-discover-import"] --> DISC
  CB["clawbench-discover-import"] --> DISC
  PP["pandaprobe-discover-import"] --> DISC
  TR["traceroot-discover-import"] --> DISC
  AS["agentstrace-discover-import"] --> DISC
  ARail["agentrail-discover-import"] --> DISC
  NocaD["noca-discover-import"] --> DISC
  H2D["harness2-discover-import"] --> DISC
  ShanD["shannon-discover-import"] --> DISC
  WbD["websitebench-discover-import"] --> DISC
  IfD["ifixai-discover-import"] --> DISC
  MleD["mlebench-discover-import"] --> DISC
  VrfD["verifiers-discover-import"] --> DISC
  GskD["giskard-discover-import"] --> DISC
  FagiD["futureagi-discover-import"] --> DISC
  LfD["langfuse-discover-import"] --> DISC
  OpD["opik-discover-import"] --> DISC
  LwD["langwatch-discover-import"] --> DISC
  PhD["phoenix-discover-import"] --> DISC
  DeD["deepeval-discover-import"] --> DISC
  TlD["trulens-discover-import"] --> DISC
  OlD["openlit-discover-import"] --> DISC
  OlmD["openllmetry-discover-import"] --> DISC
  MlD["mlflow-discover-import"] --> DISC
  LaD["laminar-discover-import"] --> DISC
  HeD["helicone-discover-import"] --> DISC
  LtD["litellm-discover-import"] --> DISC
  GkD["garak-discover-import"] --> DISC
  PkD["portkey-discover-import"] --> DISC
  AgD["agenta-discover-import"] --> DISC
  EvD["evidently-discover-import"] --> DISC
  OeD["openai-evals-discover-import"] --> DISC
  LeD["lm-eval-harness-discover-import"] --> DISC
  EsD["evalscope-discover-import"] --> DISC
  RlD["routellm-discover-import"] --> DISC
  RcD["ragaai-catalyst-discover-import"] --> DISC
  AgD2["agno-discover-import"] --> DISC
  PaD["pydantic-ai-discover-import"] --> DISC
  SmD["smolagents-discover-import"] --> DISC
  BbD["browserbase-discover-import"] --> DISC
  BuD["browser-use-discover-import"] --> DISC
  CrD["crewai-discover-import"] --> DISC
  LcD["langchain-discover-import"] --> DISC
  LgD["langgraph-discover-import"] --> DISC
  AuD["autogen-discover-import"] --> DISC
  LiD["llama-index-discover-import"] --> DISC
  LpD["llamaparse-discover-import"] --> DISC
  LgbD["llm-graph-builder-discover-import"] --> DISC
  PwD["pathway-discover-import"] --> DISC
  DlD["docling-discover-import"] --> DISC
  MuD["mineru-discover-import"] --> DISC
  MkD["marker-discover-import"] --> DISC
  SyD["surya-discover-import"] --> DISC
  OcD["olmocr-discover-import"] --> DISC
  PoD["paddleocr-discover-import"] --> DISC
  NgD["nougat-discover-import"] --> DISC
  DsD["deepseek-ocr-discover-import"] --> DISC
  FmD["fastmcp-discover-import"] --> DISC
  OhD["openhands-discover-import"] --> DISC
  CaD["camel-discover-import"] --> DISC
  A2D["a2a-discover-import"] --> DISC
  AdD["adk-discover-import"] --> DISC
  MaD["mastra-discover-import"] --> DISC
  SvD["skyvern-discover-import"] --> DISC
  BeD["beeai-discover-import"] --> DISC
  AsD["agentscope-discover-import"] --> DISC
  AaD["atomic-agents-discover-import"] --> DISC
  SwD["swarms-discover-import"] --> DISC
  CfD["controlflow-discover-import"] --> DISC
  AfD["agent-framework-discover-import"] --> DISC
  CoD["composio-discover-import"] --> DISC
  E2B["e2b-discover-import"] --> DISC
  DAYTONA["daytona-discover-import"] --> DISC
  MODAL["modal-discover-import"] --> DISC
  AoD["agentops-discover-import"] --> DISC
  RpD["runpod-discover-import"] --> DISC
  NfD["northflank-discover-import"] --> DISC
  BxD["blaxel-discover-import"] --> DISC
  BrD["baserun-discover-import"] --> DISC
  RaD["rag-anything-discover-import"] --> DISC
  DyD["dspy-discover-import"] --> DISC
  InD["instructor-discover-import"] --> DISC
  SkD["semantic-kernel-discover-import"] --> DISC
  MsD["mirascope-discover-import"] --> DISC
  OlD["outlines-discover-import"] --> DISC
  GrD["guardrails-discover-import"] --> DISC
  BaD["baml-discover-import"] --> DISC
  MvD["marvin-discover-import"] --> DISC
  SgD["sglang-discover-import"] --> DISC
  VlD["vllm-discover-import"] --> DISC
  LcD["llama-cpp-discover-import"] --> DISC
  OlD["ollama-discover-import"] --> DISC
  LmD["lmdeploy-discover-import"] --> DISC
  HyD["haystack-discover-import"] --> DISC
  TrD["tensorrt-llm-discover-import"] --> DISC
  DsD["deepspeed-discover-import"] --> DISC
  UsD["unstructured-discover-import"] --> DISC
  ChD["chroma-discover-import"] --> DISC
  QdD["qdrant-discover-import"] --> DISC
  LnD["lancedb-discover-import"] --> DISC
  WaiD["weaviate-discover-import"] --> DISC
  MvD["milvus-discover-import"] --> DISC
  M0D["mem0-discover-import"] --> DISC
  ZpD["zep-discover-import"] --> DISC
  GiD["graphiti-discover-import"] --> DISC
  GrD["graphrag-discover-import"] --> DISC
  LrD["lightrag-discover-import"] --> DISC
  LtD["letta-discover-import"] --> DISC
  CgD["cognee-discover-import"] --> DISC
  FcD["firecrawl-discover-import"] --> DISC
  GdD["guidance-discover-import"] --> DISC
  AeD["autoevals-discover-import"] --> DISC
  LsD["langsmith-discover-import"] --> DISC
  WvD["weave-discover-import"] --> DISC
  RgD["ragas-discover-import"] --> DISC
  PfD["promptfoo-discover-import"] --> DISC
  JrD["jina-reader-discover-import"] --> DISC
  SgAiD["scrapegraph-discover-import"] --> DISC
  C4D["crawl4ai-discover-import"] --> DISC
  ShD["stagehand-discover-import"] --> DISC
  JvD["judgeval-discover-import"] --> DISC
```

Optional offline discover: [AutoFA](AUTOFA.md) failure cards and [agent-crop](AGENT_CROP.md) local `events.jsonl` friction map into the same audit JSON as pinned `context-relai-export`.

## Commands

**Tool-output retention (warehouse / SQL agents):**

```bash
# From knowledge-graph-data-agent: eval/export_tracebench_context.py → benchmark.json
tracebench context-benchmark benchmark.json --json-out /tmp/ctx-report.json
tracebench context-relai-export benchmark.json --json-out /tmp/ctx-relai-audit.json
```

**Feed sweep metadata (dashboard agents):**

```bash
# Near-Real-Time-Alerts
node scripts/analyze_source_history.mjs --memory-dir memory --out /tmp/source-health.json
node scripts/feed_health_gates.mjs --report /tmp/source-health.json \
  --gates examples/feed-health-gates.json --relai-out /tmp/feed-relai-audit.json
```

**Coding-agent PRs (session vs regression):**

- Session: `agent-strace review` ([AGENT_TRACE.md](AGENT_TRACE.md))
- Optional friction: `tracebench agent-crop-discover-import` on local `~/.agentcrop/data/events.jsonl` when drafting new benchmark cases ([AGENT_CROP.md](AGENT_CROP.md))
- Regression: paste `tracebench context-pr-evidence` markdown into the PR; optional `evidence_need_graph` on exports ([PROACTIVE_INQUIRER.md](PROACTIVE_INQUIRER.md))

## JSON shape (shared ideas)

| Field | TraceBench `context-relai-export` | Alerts `--relai-out` |
|-------|-------------------------------------|----------------------|
| Gate status | `gate_status` | `gate_status` |
| Findings | `findings[]` with `excerpts[].redacted_text` | same |
| Producer | `tracebench.context-relai-export` | `alerts.feed-health-relai-export` |
| Offline discover cards | 39 `*-discover-import` producers including `tracebench.acg-discover-import` ([ACG.md](ACG.md)); full list in [`examples/portable-discover/README.md`](../examples/portable-discover/README.md) | — |

Neither bundle replaces Harbor frozen evals ([AGENT_EVAL_LOOP.md](AGENT_EVAL_LOOP.md)). They give discover workflows **redacted, deterministic** evidence to cite when drafting scenarios.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Index: `github-portfolio/EVAL_STACK.md`.