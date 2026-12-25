# Baserun discover import

Trend slice for [baserun-ai/baserun](https://github.com/baserun-ai/baserun) (SDK for testing and evaluating LLM apps and agents in prod-like runs) → portable `baserun.experiment_rollup/v1` → TraceBench **`baserun-discover-import`** → **`discover-ship-gate`**.

Each **experiment** row needs `cases_run` meeting `cases_budget`, `latency_p95_ms` within `latency_ceiling_ms`, and `cost_milli` within `cost_cap_milli` on the pinned **project_slug + workspace_id + eval_suite_label**.

```bash
PYTHONPATH=src python -m tracebench baserun-discover-import \
  examples/baserun/hold-sketch.json --json-out /tmp/baserun-discover.json
```

Pinned hold: `examples/baserun/hold-sketch.json`. Hub: `BASERUN_DISCOVER_COMPOSE.md`.