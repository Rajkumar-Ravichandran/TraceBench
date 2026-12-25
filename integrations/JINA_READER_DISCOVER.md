# Jina Reader fetch-chunk discover (trend)

Trend slice for [jina-ai/Reader](https://github.com/jina-ai/Reader) URL → clean markdown for LLM/RAG → portable `jina.reader_rollup/v1` → TraceBench **`jina-reader-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench jina-reader-discover-import \
  examples/jina-reader/hold-sketch.json --json-out /tmp/jina-reader-discover.json
```

Pinned hold: `examples/jina-reader/hold-sketch.json`. Hub: [JINA_READER_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/JINA_READER_DISCOVER_COMPOSE.md).