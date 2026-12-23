# Laminar discover import

Trend slice for [lmnr-ai/lmnr](https://github.com/lmnr-ai/lmnr) (Laminar) eval suites → portable `laminar.eval_suite_rollup/v1` → TraceBench **`laminar-discover-import`** → **`discover-ship-gate`**.

Each **eval case** row needs `runs_observed == runs_required` and pass-rate floor (default 850 milli). Distinct from MLflow judge scorers, LangWatch scenario criteria, and Opik experiment metrics.

```bash
PYTHONPATH=src python -m tracebench laminar-discover-import \
  examples/laminar/hold-sketch.json --json-out /tmp/laminar-discover.json
```

Pinned hold: `examples/laminar/hold-sketch.json`. Hub: `LAMINAR_DISCOVER_COMPOSE.md`.