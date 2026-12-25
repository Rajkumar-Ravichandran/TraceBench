# Pathway discover import

Trend slice for [pathway-ai/pathway](https://github.com/pathway-ai/pathway) streaming incremental data pipelines for RAG/LLM → portable `pathway.pipeline_rollup/v1` → TraceBench **`pathway-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench pathway-discover-import \
  examples/pathway/hold-sketch.json --json-out /tmp/pathway-discover.json
```

Pinned hold: `examples/pathway/hold-sketch.json`. Hub: [PATHWAY_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/PATHWAY_DISCOVER_COMPOSE.md).