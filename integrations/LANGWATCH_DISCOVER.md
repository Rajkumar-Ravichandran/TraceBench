# LangWatch discover import

Trend slice for [langwatch/langwatch](https://github.com/langwatch/langwatch) agent scenario testing → portable `langwatch.scenario_suite_rollup/v1` → TraceBench **`langwatch-discover-import`** → **`discover-ship-gate`**.

Twist: **scenario criterion coverage** — each LangWatch judge criterion in an agent test suite must complete its simulated-run window and meet `min_pass_rate_milli`; complements `opik-discover-import` dataset metrics and `langfuse-discover-import` trace scores without calling LangWatch in CI.

```bash
PYTHONPATH=src python -m tracebench langwatch-discover-import \
  examples/langwatch/hold-sketch.json --json-out /tmp/langwatch-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/langwatch-discover.json
```

Hub compose: agent-evals-lab [`LANGWATCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/LANGWATCH_DISCOVER_COMPOSE.md) (`compose_langwatch_discover_stack.py`).