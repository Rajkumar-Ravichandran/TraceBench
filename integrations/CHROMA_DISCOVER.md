# Chroma discover import

Trend slice for [chroma-core/chroma](https://github.com/chroma-core/chroma) embedded vector database → portable `chroma.collection_rollup/v1` → TraceBench **`chroma-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench chroma-discover-import \
  examples/chroma/hold-sketch.json --json-out /tmp/chroma-discover.json
```

Pinned hold: `examples/chroma/hold-sketch.json`. Hub: `CHROMA_DISCOVER_COMPOSE.md`.