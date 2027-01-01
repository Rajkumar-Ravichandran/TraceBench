# Terminal-Bench / Harbor ecosystem (offline compose)

Fast-moving repos around [Terminal-Bench](https://www.tbench.ai) share **Harbor sandboxes + verifiers**. TraceBench does not run them in CI; it imports **portable failure summaries** into RELAI discover audits and optional paired harness stats.

## Choose an import path

| Upstream signal | Portable JSON source | TraceBench CLI | Doc |
|-----------------|---------------------|----------------|-----|
| Raw Harbor / ATIF run export | `benchmark_id`, `model`, `task_results[]` | `harbor-run-discover-import` | [HARBOR_RUN_DISCOVER.md](HARBOR_RUN_DISCOVER.md) |
| RSI Eval `collect_result` trials | `benchmark_name`, `target_label`, verifier pass/fail | `rsi-eval-discover-import` | [RSI_EVAL.md](RSI_EVAL.md) |
| Browser rebuild (WebsiteBench) paired trials | Harbor paired metrics JSON | `harness-import-harbor-paired` + `harness-benchmark` | [WEBSITE_BENCH.md](WEBSITE_BENCH.md) |
| Meta-Harness / TB2 agent scaffolds | _(live `harbor run` only)_ | use Harbor or RSI paths above after export | defer: `github-portfolio/integrations/META_HARNESS_DEFER.md` |

## Portfolio compose order

1. Pinned OTLP / context gates — `context-benchmark`, `context-relai-export`.
2. Portable harness failures — discover imports above (failed tasks → findings).
3. Repeated paired trials — bootstrap success/cost/duration ([ROLLER.md](ROLLER.md)).
4. Abstain / decision gates — ds-decision [`TRACE_DISCOVER_COMPOSE`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/docs/integrations/TRACE_DISCOVER_COMPOSE.md).

## Before portable imports (human discover)

Use [relai-ai/agent-eval-loop](https://github.com/relai-ai/agent-eval-loop) **discover** on merged PRs or traces, then freeze evals in Harbor. TraceBench mirrors discover outputs offline via [`AGENT_EVAL_LOOP.md`](AGENT_EVAL_LOOP.md) and `context-relai-export` — portfolio CI never runs Harbor discovery containers.

Example sketches: [examples/terminal-bench/README.md](../examples/terminal-bench/README.md). All portable discover sketches (174): [examples/portable-discover/README.md](../examples/portable-discover/README.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Full discover list: [PORTFOLIO_EVALS.md](PORTFOLIO_EVALS.md).
