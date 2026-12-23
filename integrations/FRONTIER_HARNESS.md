# FrontierHarness Eval trend note

[frontier-harness-eval/eval](https://github.com/frontier-harness-eval/eval) (~430★, Dec 2025) benchmarks **coding-agent harnesses** (CLI configs) on a fixed task suite with cost/pass-rate leaderboards ([frontierharness.org](https://frontierharness.org/leaderboard/v1.1/)).

## Portfolio twist: portable harness run summaries → discover

TraceBench does **not** replay 27k+ trials in CI. Import **portable per-task pass/fail** JSON for a harness configuration and emit RELAI-shaped discover audits via `frontier-harness-discover-import`.

| FrontierHarness | TraceBench |
|-----------------|------------|
| Harness pass rate on fixed tasks | `success` per `task_id` (author maps from eval export) |
| Config + model leaderboard | `harness` + `benchmark_version` on each row |
| Full replay | Offline `findings[]` for discover → freeze → pin |

```bash
tracebench frontier-harness-discover-import examples/frontier-harness/run-summary-sketch.json \
  --json-out /tmp/frontier-harness-discover.json
```

Pair with `harness-import-harbor-paired` / `harness-benchmark` ([ROLLER.md](ROLLER.md), [WEBSITE_BENCH.md](WEBSITE_BENCH.md)).

Hub compose (row builder parity): agent-evals-lab [`FRONTIER_HARNESS_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/FRONTIER_HARNESS_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/frontier-harness/run-summary-sketch.json`](../examples/frontier-harness/run-summary-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.