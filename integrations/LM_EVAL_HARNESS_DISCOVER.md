# LM Evaluation Harness discover import

Trend slice for [EleutherAI/lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) few-shot task suites → portable `lm_eval_harness.task_rollup/v1` → TraceBench **`lm-eval-harness-discover-import`** → **`discover-ship-gate`**.

Each **task** row needs `samples_observed == samples_required` and metric floor on the pinned **model + task group** (vs OpenAI Evals `registry_name` / `suite_name` on registry YAML suites).

```bash
PYTHONPATH=src python -m tracebench lm-eval-harness-discover-import \
  examples/lm-eval-harness/hold-sketch.json --json-out /tmp/lm-eval-harness-discover.json
```

Pinned hold: `examples/lm-eval-harness/hold-sketch.json`. Hub: `LM_EVAL_HARNESS_DISCOVER_COMPOSE.md`.