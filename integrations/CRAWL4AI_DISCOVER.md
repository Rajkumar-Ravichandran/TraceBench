# Crawl4AI crawl-URL discover (trend)

Trend slice for [unclecode/crawl4ai](https://github.com/unclecode/crawl4ai) async LLM-friendly web crawl → portable `crawl4ai.session_rollup/v1` → TraceBench **`crawl4ai-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench crawl4ai-discover-import \
  examples/crawl4ai/hold-sketch.json --json-out /tmp/crawl4ai-discover.json
```

Pinned hold: `examples/crawl4ai/hold-sketch.json`. Hub: [CRAWL4AI_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/CRAWL4AI_DISCOVER_COMPOSE.md).