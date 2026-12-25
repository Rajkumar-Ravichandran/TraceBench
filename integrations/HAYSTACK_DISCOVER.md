# Haystack discover import

Trend slice for [deepset-ai/haystack](https://github.com/deepset-ai/haystack) modular RAG / agent pipelines → portable `haystack.pipeline_rollup/v1` → TraceBench **`haystack-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench haystack-discover-import \
  examples/haystack/hold-sketch.json --json-out /tmp/haystack-discover.json
```

Pinned hold: `examples/haystack/hold-sketch.json`. Hub: `HAYSTACK_DISCOVER_COMPOSE.md`.