# DeepEval discover import

Trend slice for [confident-ai/deepeval](https://github.com/confident-ai/deepeval) golden test metrics → portable `deepeval.golden_test_rollup/v1` → TraceBench **`deepeval-discover-import`** → **`discover-ship-gate`**.

Each **metric** row needs `tests_observed == tests_required` and `pass_rate_milli >= min_pass_rate_milli` (default 850). Distinct from Opik experiment dataset items, Phoenix span evaluators, and LangWatch scenario criteria.

```bash
PYTHONPATH=src python -m tracebench deepeval-discover-import \
  examples/deepeval/hold-sketch.json \
  --json-out /tmp/deepeval-discover.json
```

Pinned hold sketch: `examples/deepeval/hold-sketch.json`. Hub: `DEEPEVAL_DISCOVER_COMPOSE.md`.