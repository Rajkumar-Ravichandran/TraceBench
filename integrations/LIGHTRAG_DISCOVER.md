# LightRAG discover import

Trend slice for [HKUDS/LightRAG](https://github.com/HKUDS/LightRAG) graph+vector dual-level RAG → portable `lightrag.community_rollup/v1` → TraceBench **`lightrag-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench lightrag-discover-import \
  examples/lightrag/hold-sketch.json --json-out /tmp/lightrag-discover.json
```

Pinned hold: `examples/lightrag/hold-sketch.json`. Hub: [LIGHTRAG_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/LIGHTRAG_DISCOVER_COMPOSE.md).