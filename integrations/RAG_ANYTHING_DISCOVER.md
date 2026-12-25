# RAG-Anything modality-bundle discover (trend)

Trend slice for [HKUDS/RAG-Anything](https://github.com/HKUDS/RAG-Anything) multimodal RAG (text / image / table in one pipeline) → portable `rag_anything.modality_rollup/v1` → TraceBench **`rag-anything-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench rag-anything-discover-import \
  examples/rag-anything/hold-sketch.json --json-out /tmp/rag-anything-discover.json
```

Pinned hold: `examples/rag-anything/hold-sketch.json`. Hub: [RAG_ANYTHING_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/RAG_ANYTHING_DISCOVER_COMPOSE.md).