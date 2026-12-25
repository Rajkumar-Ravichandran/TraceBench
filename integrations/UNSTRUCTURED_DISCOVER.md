# Unstructured discover import

Trend slice for [Unstructured-IO/unstructured](https://github.com/Unstructured-IO/unstructured) document ETL for LLM/RAG → portable `unstructured.partition_rollup/v1` → TraceBench **`unstructured-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench unstructured-discover-import \
  examples/unstructured/hold-sketch.json --json-out /tmp/unstructured-discover.json
```

Pinned hold: `examples/unstructured/hold-sketch.json`. Hub: `UNSTRUCTURED_DISCOVER_COMPOSE.md`.