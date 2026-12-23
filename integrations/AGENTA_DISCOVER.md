# Agenta discover import

Trend slice for [Agenta-AI/agenta](https://github.com/Agenta-AI/agenta) testset variant evaluators → portable `agenta.variant_evaluator_rollup/v1` → TraceBench **`agenta-discover-import`** → **`discover-ship-gate`**.

Each **evaluator** row needs `examples_observed == examples_required` and pass-rate floor on the pinned **variant** (vs LangSmith `experiment_name` on a dataset experiment).

```bash
PYTHONPATH=src python -m tracebench agenta-discover-import \
  examples/agenta/hold-sketch.json --json-out /tmp/agenta-discover.json
```

Pinned hold: `examples/agenta/hold-sketch.json`. Hub: `AGENTA_DISCOVER_COMPOSE.md`.
