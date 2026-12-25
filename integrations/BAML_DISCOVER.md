# BAML discover import

Trend slice for [BoundaryML/baml](https://github.com/BoundaryML/baml) typed LLM functions → portable `baml.function_rollup/v1` → TraceBench **`baml-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench baml-discover-import \
  examples/baml/hold-sketch.json --json-out /tmp/baml-discover.json
```

Pinned hold: `examples/baml/hold-sketch.json`. Hub: `BAML_DISCOVER_COMPOSE.md`.