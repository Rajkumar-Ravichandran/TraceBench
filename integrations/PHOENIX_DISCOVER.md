# Phoenix discover import

Trend slice for [Arize-ai/phoenix](https://github.com/Arize-ai/phoenix) playground span evaluators → portable `phoenix.playground_eval_rollup/v1` → TraceBench **`phoenix-discover-import`** → **`discover-ship-gate`**.

Each **evaluator** row needs `spans_observed == spans_required` and `pass_rate_milli >= min_pass_rate_milli` (default 850). Gaps: `pass_rate_floor`, `sample_shortfall`, `evaluator_missing`, `inconclusive`. Distinct from Langfuse trace scores, Opik dataset experiment metrics, and LangWatch scenario judge criteria.

```bash
PYTHONPATH=src python -m tracebench phoenix-discover-import \
  examples/phoenix/hold-sketch.json \
  --json-out /tmp/phoenix-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/phoenix-discover.json
```

Pinned hold sketch: `examples/phoenix/hold-sketch.json` (expected **hold**). Hub compose: agent-evals-lab `compose_phoenix_discover_stack.py` + `PHOENIX_DISCOVER_COMPOSE.md`.