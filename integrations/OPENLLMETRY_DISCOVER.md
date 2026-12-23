# OpenLLMetry discover import

Trend slice for [traceloop/openllmetry](https://github.com/traceloop/openllmetry) OTel GenAI instrumentation → portable `openllmetry.gen_ai_eval_span_rollup/v1` → TraceBench **`openllmetry-discover-import`** → **`discover-ship-gate`**.

Each **instrumentation** row needs `spans_observed == spans_required` and GenAI eval-attribute coverage floor (default 850 milli). Distinct from OpenLit guardrail-span rollups.

```bash
PYTHONPATH=src python -m tracebench openllmetry-discover-import \
  examples/openllmetry/hold-sketch.json --json-out /tmp/openllmetry-discover.json
```

Pinned hold: `examples/openllmetry/hold-sketch.json`. Hub: `OPENLLMETRY_DISCOVER_COMPOSE.md`.