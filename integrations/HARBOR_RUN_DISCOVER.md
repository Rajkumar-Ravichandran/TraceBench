# Harbor run summaries (discover)

[harbor-framework/harbor](https://github.com/harbor-framework/harbor) (~8k stars, fast-moving agent eval framework) runs datasets such as Terminal-Bench and browser rebuild tasks via sandboxes + verifiers. Ecosystem map: [TERMINAL_BENCH_COMPOSE.md](TERMINAL_BENCH_COMPOSE.md).

## Portfolio twist: failed tasks → offline discover audits

TraceBench does **not** call `harbor run` in CI. It imports a **portable run summary** JSON (task-level `success`, optional `failure_reason`, optional ATIF trajectory status) and emits RELAI-shaped discover audits via `harbor-run-discover-import`.

For summaries exported via [RSI Eval](https://github.com/Danielxu0208/rsi_eval) `collect_result` (benchmark catalog + target entrypoint metadata), use [`RSI_EVAL.md`](RSI_EVAL.md) / `rsi-eval-discover-import` instead.

| Harbor / WebsiteBench | TraceBench |
|-----------------------|------------|
| Per-task verifier pass/fail | `success` boolean per `task_id` |
| ATIF trajectory metadata | optional `atif_trajectory_status` on failed rows |
| Leaderboard / bench-report | `gate_status` + capped `findings[]` for discover drafts |
| Paired harness A/B | separate CLI: `harness-import-harbor-paired` ([WEBSITE_BENCH.md](WEBSITE_BENCH.md)) |

## Workflow

```bash
python -m pip install -e .
tracebench harbor-run-discover-import examples/harbor/run-summary-sketch.json \
  --json-out /tmp/harbor-discover.json
tracebench discover-ship-gate /tmp/harbor-discover.json
# pinned sketch → hold (2/3 tasks failed; see test_portfolio_discover_ship_smoke)
```

Export shape: `schema_version` (1), `run_id`, `benchmark_id`, `model`, `summary` task counts, and `task_results[]`. See `examples/harbor/run-summary-sketch.json`.

Hub compose (pinned sketch): agent-evals-lab [`HARBOR_RUN_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/HARBOR_RUN_DISCOVER_COMPOSE.md) (manifest `harbor-run-sketch`).

Compose with [PORTFOLIO_RELAI_STACK.md](PORTFOLIO_RELAI_STACK.md) and [AGENT_EVAL_LOOP.md](AGENT_EVAL_LOOP.md).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.