# AutoEvals discover import

Trend slice for [braintrustdata/autoevals](https://github.com/braintrustdata/autoevals) graders → portable `autoevals.grader_rollup/v1` → TraceBench **`autoevals-discover-import`** → **`discover-ship-gate`**.

Each **grader** row needs `examples_observed == examples_required` and pass-rate floor (default 850 milli). Distinct from MLflow GenAI scorers, Helicone gateway properties, and DeepEval golden metrics.

```bash
PYTHONPATH=src python -m tracebench autoevals-discover-import \
  examples/autoevals/hold-sketch.json --json-out /tmp/autoevals-discover.json
```

Pinned hold: `examples/autoevals/hold-sketch.json`. Hub: `AUTOEVALS_DISCOVER_COMPOSE.md`.