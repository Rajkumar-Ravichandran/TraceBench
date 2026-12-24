# DSPy discover import

Trend slice for [stanfordnlp/dspy](https://github.com/stanfordnlp/dspy) programmatic LM optimization → portable `dspy.program_module_rollup/v1` → TraceBench **`dspy-discover-import`** → **`discover-ship-gate`**.

Each **module** row needs full example scoring budget, zero metric-miss spike, and bootstrap ceiling on the pinned **program_id + optimizer + lm_profile**.

```bash
PYTHONPATH=src python -m tracebench dspy-discover-import \
  examples/dspy/hold-sketch.json --json-out /tmp/dspy-discover.json
```

Pinned hold: `examples/dspy/hold-sketch.json`. Hub: `DSPY_DISCOVER_COMPOSE.md`.