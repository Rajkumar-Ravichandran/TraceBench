# Langfuse discover import

Trend slice for [langfuse/langfuse](https://github.com/langfuse/langfuse) LLM observability → portable `langfuse.score_rollup/v1` → TraceBench **`langfuse-discover-import`** → **`discover-ship-gate`**.

Twist: **named-score coverage** — each configured Langfuse eval score must meet sample window size and `min_pass_rate_milli`; complements NRT feed-health gates and `evalview-discover-import` golden diffs without calling the Langfuse API in CI.

```bash
PYTHONPATH=src python -m tracebench langfuse-discover-import \
  examples/langfuse/hold-sketch.json --json-out /tmp/langfuse-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/langfuse-discover.json
```

Hub compose: agent-evals-lab [`LANGFUSE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/LANGFUSE_DISCOVER_COMPOSE.md) (`compose_langfuse_discover_stack.py`).