# Milvus discover import

Trend slice for [milvus-io/milvus](https://github.com/milvus-io/milvus) distributed vector database → portable `milvus.partition_rollup/v1` → TraceBench **`milvus-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench milvus-discover-import \
  examples/milvus/hold-sketch.json --json-out /tmp/milvus-discover.json
```

Pinned hold: `examples/milvus/hold-sketch.json`. Hub: `MILVUS_DISCOVER_COMPOSE.md`.