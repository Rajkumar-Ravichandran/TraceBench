# Qdrant discover import

Trend slice for [qdrant/qdrant](https://github.com/qdrant/qdrant) vector search engine → portable `qdrant.payload_rollup/v1` → TraceBench **`qdrant-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench qdrant-discover-import \
  examples/qdrant/hold-sketch.json --json-out /tmp/qdrant-discover.json
```

Pinned hold: `examples/qdrant/hold-sketch.json`. Hub: `QDRANT_DISCOVER_COMPOSE.md`.