# LangSmith discover import

Trend slice for [LangSmith](https://smith.langchain.com) dataset evaluators → portable `langsmith.evaluator_rollup/v1` → TraceBench **`langsmith-discover-import`** → **`discover-ship-gate`**.

Each **evaluator** row needs `examples_observed == examples_required` and pass-rate floor (default 850 milli). Distinct from Langfuse trace scores, Opik experiment metrics, and Braintrust AutoEvals graders.

```bash
PYTHONPATH=src python -m tracebench langsmith-discover-import \
  examples/langsmith/hold-sketch.json --json-out /tmp/langsmith-discover.json
```

Pinned hold: `examples/langsmith/hold-sketch.json`. Hub: `LANGSMITH_DISCOVER_COMPOSE.md`.