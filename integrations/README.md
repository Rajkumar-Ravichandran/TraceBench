# TraceBench integration guides

These guides connect local TraceBench checks to external trace formats, agent
frameworks, and benchmark exports. Each guide states what data it accepts and
what it leaves unknown. TraceBench does not run the external agent or send the
input data to a service.

## Trace and context tools

- [OpenTelemetry observability](OTEL_OBSERVABILITY.md) — relate live trace collection to pinned local regression checks.
- [Agent Trace](AGENT_TRACE.md) — validate session evidence before merge with `context-pr-evidence`.
- [Headroom](HEADROOM.md) — compare an evidence-gated `log-dedupe` context strategy with naive compression.
- [Context Sandbox Lab](CONTEXT_SANDBOX.md) — test local tool-output retrieval and evidence-size trade-offs.
- [Knowledge Graph Data Agent](KGA_TOOL_OUTPUT.md) — export SQL and tool dumps to context benchmarks.
- [Hindsight](HINDSIGHT.md) — build synthetic OTLP recall suites and summarize local sessions.

## Evaluation and benchmark imports

- [Promptfoo](PROMPTFOO.md) — use the offline bridge and deterministic gates.
- [Agent Eval Loop](AGENT_EVAL_LOOP.md) — export redacted discover bundles from traces.
- [WebsiteBench](WEBSITE_BENCH.md) — import paired Harbor browser-rebuild trials.
- [claw-eval](CLAW_EVAL.md) — inspect Pass^3 robustness from harness benchmark reports.
- [Agent Evaluation Platform](AGENT_EVAL_PLATFORM.md) — turn `required_answer_facts` into context evidence gates.
- [MCPMark](MCPMARK.md) — import failed MCP Verified task summaries.
- [EvalView](EVALVIEW.md) — import golden tool-sequence changes and regressions.
- [Agent crop](AGENT_CROP.md) — import local coding-agent friction JSONL.
- [Roller](ROLLER.md) — import paired harness collection statistics.
- [Evidence Ledgers](EVIDENCE_LEDGERS.md) — score abstention and false success in compressed GUI trajectories.
- [GCPU branch search](GCPU_BRANCH_SEARCH.md) — compare visible selection with oracle pass@k and tool-call counts.
- [Future AGI](FUTUREAGI_DISCOVER.md) — validate simulation rollups and export privacy-bounded failure evidence.
- [AutoFA](AUTOFA.md) — import portable failure-discovery cards from agent traces.
- [Cloudflare security audit](CLOUDFLARE_SECURITY_AUDIT.md) — preserve verified findings and code-location evidence.
- [Tinman OpenClaw Eval](TINMAN_OPENCLAW.md) — import failed security probes.

## Portfolio composition

- [Evaluation portfolio index](PORTFOLIO_EVALS.md) — compare supported offline evaluation layers.
- [RELAI stack](PORTFOLIO_RELAI_STACK.md) — combine discover exports with agent-strace evidence.
- [Portable discover examples](../examples/portable-discover/README.md) — inspect synthetic import sketches for Skillgrade, Harbor, RSI Eval, DAB, SkillEvaluator, τ-bench, and related tools.
- [Terminal-Bench and Harbor composition](TERMINAL_BENCH_COMPOSE.md) — map supported harness data to local report flows.
