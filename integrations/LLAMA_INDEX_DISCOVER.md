# LlamaIndex discover import

Trend slice for [run-llama/llama_index](https://github.com/run-llama/llama_index) agentic RAG workflows → portable `llama_index.workflow_step_rollup/v1` → TraceBench **`llama-index-discover-import`** → **`discover-ship-gate`**.

Each **workflow-step** row needs full step budget, zero retrieval-miss spike, and rerank floor on the pinned **workflow_id + index_profile + tenant_id**.

```bash
PYTHONPATH=src python -m tracebench llama-index-discover-import \
  examples/llama-index/hold-sketch.json --json-out /tmp/llama-index-discover.json
```

Pinned hold: `examples/llama-index/hold-sketch.json`. Hub: `LLAMA_INDEX_DISCOVER_COMPOSE.md`.