# Microsoft ASSERT discover import

[responsibleai/ASSERT](https://github.com/responsibleai/ASSERT) writes per-run `scores.jsonl` judge verdicts and `metrics.json` token telemetry under `artifacts/results/<suite>/<run>/`. TraceBench does **not** run the assert-ai pipeline or LLM judges in CI; it imports a **portable dimension-flag rollup** (`assert.eval_report/v1`, `schema_version` 1) derived from the same flagged dimensions `assert_ai.results.load_run_summary` aggregates.

```bash
tracebench assert-eval-discover-import examples/assert-eval/hold-sketch.json \
  --json-out /tmp/assert-eval-discover.json
tracebench discover-ship-gate /tmp/assert-eval-discover.json
```

**Twist:** portfolio agent stacks gate on offline ASSERT dimension rollups before promoting policy or tool-use changes tied to spec-driven eval suites.

Sketch: [`examples/assert-eval/hold-sketch.json`](../examples/assert-eval/hold-sketch.json). Hub compose: [`ASSERT_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/ASSERT_EVAL_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.