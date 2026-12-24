# LangGraph discover import

Trend slice for [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) stateful agent graphs → portable `langgraph.graph_node_rollup/v1` → TraceBench **`langgraph-discover-import`** → **`discover-ship-gate`**.

Each **graph-node** row needs full edge traversal, zero interrupt spike, and retry-loop ceiling on the pinned **graph_id + checkpoint_policy + thread_id**.

```bash
PYTHONPATH=src python -m tracebench langgraph-discover-import \
  examples/langgraph/hold-sketch.json --json-out /tmp/langgraph-discover.json
```

Pinned hold: `examples/langgraph/hold-sketch.json`. Hub: `LANGGRAPH_DISCOVER_COMPOSE.md`.