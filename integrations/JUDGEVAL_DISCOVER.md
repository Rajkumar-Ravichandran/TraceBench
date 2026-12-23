# Judgeval discover import

Trend slice for [judgmentlabs/judgeval](https://github.com/judgmentlabs/judgeval) agent judges → portable `judgeval.judge_label_rollup/v1` → TraceBench **`judgeval-discover-import`** → **`discover-ship-gate`**.

Each **judge** row needs `traces_observed == traces_required` and positive-label rate floor (default 850 milli). Distinct from Braintrust AutoEvals grader rollup and Harbor trial summaries.

```bash
PYTHONPATH=src python -m tracebench judgeval-discover-import \
  examples/judgeval/hold-sketch.json --json-out /tmp/judgeval-discover.json
```

Pinned hold: `examples/judgeval/hold-sketch.json`. Hub: `JUDGEVAL_DISCOVER_COMPOSE.md`.