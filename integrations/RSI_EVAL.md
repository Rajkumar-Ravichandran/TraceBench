# RSI Eval trend (portable discover)

[RSI Eval](https://github.com/Danielxu0208/rsi_eval) wraps Harbor-family benchmarks (Terminal-Bench, SWE-bench, and more) for recursive self-improvement loops with a common per-trial result format. Ecosystem map: [TERMINAL_BENCH_COMPOSE.md](TERMINAL_BENCH_COMPOSE.md).

TraceBench does **not** run `rsi-eval evaluate` in CI (Harbor, sandboxes, API keys). It imports a **portable trial summary** JSON (per-task `success`, optional `reward`, optional `failure_reason`) and emits RELAI-shaped discover audits via `rsi-eval-discover-import`.

Map from rsi_eval runs: trial `task_id` + verifier pass/fail → `task_results[]`; benchmark catalog name → `benchmark_name`; agent entrypoint/model → `target_label`.

For raw Harbor ATIF exports without rsi-eval metadata, prefer [`HARBOR_RUN_DISCOVER.md`](HARBOR_RUN_DISCOVER.md).

## CLI

```bash
tracebench rsi-eval-discover-import examples/rsi-eval/run-summary-sketch.json \
  --json-out /tmp/rsi-eval-discover.json
```

Hub compose (row builder parity): agent-evals-lab [`RSI_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/RSI_EVAL_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/rsi-eval/run-summary-sketch.json`](../examples/rsi-eval/run-summary-sketch.json).