# OpenAI Evals discover import

Trend slice for [openai/evals](https://github.com/openai/evals) registry task suites → portable `openai_evals.registry_task_rollup/v1` → TraceBench **`openai-evals-discover-import`** → **`discover-ship-gate`**.

Each **task** row needs `samples_observed == samples_required` and pass-rate floor on the pinned **registry suite** (vs LangSmith `experiment_name` on a dataset run).

```bash
PYTHONPATH=src python -m tracebench openai-evals-discover-import \
  examples/openai-evals/hold-sketch.json --json-out /tmp/openai-evals-discover.json
```

Pinned hold: `examples/openai-evals/hold-sketch.json`. Hub: `OPENAI_EVALS_DISCOVER_COMPOSE.md`.