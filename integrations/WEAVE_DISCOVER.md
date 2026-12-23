# Weave discover import

Trend slice for [wandb/weave](https://github.com/wandb/weave) evaluation scorers → portable `weave.scorer_rollup/v1` → TraceBench **`weave-discover-import`** → **`discover-ship-gate`**.

Each **scorer** row needs `examples_observed == examples_required` and pass-rate floor (default 850 milli). Distinct from LangSmith `evaluator_rollup` experiment naming and W&B run logging.

```bash
PYTHONPATH=src python -m tracebench weave-discover-import \
  examples/weave/hold-sketch.json --json-out /tmp/weave-discover.json
```

Pinned hold: `examples/weave/hold-sketch.json`. Hub: `WEAVE_DISCOVER_COMPOSE.md`.