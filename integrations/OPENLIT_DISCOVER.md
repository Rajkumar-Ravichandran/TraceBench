# OpenLit discover import

Trend slice for [openlit/openlit](https://github.com/openlit/openlit) OTel guardrails → portable `openlit.guardrail_span_rollup/v1` → TraceBench **`openlit-discover-import`** → **`discover-ship-gate`**.

Each **guardrail** row needs `spans_observed == spans_required` and pass-rate floor (default 850 milli). Distinct from TruLens feedback records, Langfuse score coverage, and Phoenix span evaluators.

```bash
PYTHONPATH=src python -m tracebench openlit-discover-import \
  examples/openlit/hold-sketch.json --json-out /tmp/openlit-discover.json
```

Pinned hold: `examples/openlit/hold-sketch.json`. Hub: `OPENLIT_DISCOVER_COMPOSE.md`. Sibling OTel eval coverage: [OPENLLMETRY_DISCOVER.md](OPENLLMETRY_DISCOVER.md).