# Helicone discover import

Trend slice for [Helicone/helicone](https://github.com/Helicone/helicone) gateway eval properties → portable `helicone.gateway_property_rollup/v1` → TraceBench **`helicone-discover-import`** → **`discover-ship-gate`**.

Each **eval property** row needs `logs_observed == logs_required` and pass-rate floor (default 850 milli). Distinct from Langfuse named score coverage and Laminar eval-suite cases.

```bash
PYTHONPATH=src python -m tracebench helicone-discover-import \
  examples/helicone/hold-sketch.json --json-out /tmp/helicone-discover.json
```

Pinned hold: `examples/helicone/hold-sketch.json`. Hub: `HELICONE_DISCOVER_COMPOSE.md`.