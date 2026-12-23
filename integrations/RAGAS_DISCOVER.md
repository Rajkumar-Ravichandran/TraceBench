# Ragas discover import

Trend slice for [explodinggradients/ragas](https://github.com/explodinggradients/ragas) RAG metrics → portable `ragas.sample_metric_rollup/v1` → TraceBench **`ragas-discover-import`** → **`discover-ship-gate`**.

Each **metric** row needs `samples_observed == samples_required` and pass-rate floor (default 850 milli). Distinct from DeepEval golden tests (`tests_*` fields) and Giskard scenario checks.

```bash
PYTHONPATH=src python -m tracebench ragas-discover-import \
  examples/ragas/hold-sketch.json --json-out /tmp/ragas-discover.json
```

Pinned hold: `examples/ragas/hold-sketch.json`. Hub: `RAGAS_DISCOVER_COMPOSE.md`.