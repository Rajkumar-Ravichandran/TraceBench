# Mirascope discover import

Trend slice for [MirascopeAI/mirascope](https://github.com/MirascopeAI/mirascope) decorated LLM calls → portable `mirascope.call_rollup/v1` → TraceBench **`mirascope-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench mirascope-discover-import \
  examples/mirascope/hold-sketch.json --json-out /tmp/mirascope-discover.json
```

Pinned hold: `examples/mirascope/hold-sketch.json`. Hub: `MIRASCOPE_DISCOVER_COMPOSE.md`.