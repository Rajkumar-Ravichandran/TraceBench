# Weaviate discover import

Trend slice for [weaviate/weaviate](https://github.com/weaviate/weaviate) hybrid vector + GraphQL store → portable `weaviate.class_rollup/v1` → TraceBench **`weaviate-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench weaviate-discover-import \
  examples/weaviate/hold-sketch.json --json-out /tmp/weaviate-discover.json
```

Pinned hold: `examples/weaviate/hold-sketch.json`. Hub: `WEAVIATE_DISCOVER_COMPOSE.md`.