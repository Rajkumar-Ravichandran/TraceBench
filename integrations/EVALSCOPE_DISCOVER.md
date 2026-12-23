# EvalScope discover import

Trend slice for [modelscope/evalscope](https://github.com/modelscope/evalscope) unified LLM/VLM benchmarks → portable `evalscope.benchmark_task_rollup/v1` → TraceBench **`evalscope-discover-import`** → **`discover-ship-gate`**.

Each **task** row needs `samples_observed == samples_required` and score floor on the pinned **model_name + eval_suite** (vs lm-evaluation-harness `model_slug` / `task_group` few-shot harness runs).

```bash
PYTHONPATH=src python -m tracebench evalscope-discover-import \
  examples/evalscope/hold-sketch.json --json-out /tmp/evalscope-discover.json
```

Pinned hold: `examples/evalscope/hold-sketch.json`. Hub: `EVALSCOPE_DISCOVER_COMPOSE.md`.