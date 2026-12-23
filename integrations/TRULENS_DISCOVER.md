# TruLens discover import

Trend slice for [truera/trulens](https://github.com/truera/trulens) feedback functions → portable `trulens.feedback_run_rollup/v1` → TraceBench **`trulens-discover-import`** → **`discover-ship-gate`**.

Each **feedback function** row needs `records_observed == records_required` and pass-rate floor (default 850 milli). Distinct from DeepEval golden metrics, Phoenix span evaluators, and Opik experiment dataset items.

```bash
PYTHONPATH=src python -m tracebench trulens-discover-import \
  examples/trulens/hold-sketch.json --json-out /tmp/trulens-discover.json
```

Pinned hold: `examples/trulens/hold-sketch.json`. Hub: `TRULENS_DISCOVER_COMPOSE.md`.