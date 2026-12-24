# smolagents discover import

Trend slice for [huggingface/smolagents](https://github.com/huggingface/smolagents) CodeAgent → portable `smolagents.code_step_rollup/v1` → TraceBench **`smolagents-discover-import`** → **`discover-ship-gate`**.

Each **code step** row needs full interpreter block coverage, zero error spike, and retry ceiling on the pinned **agent_id + model_id + sandbox_profile**.

```bash
PYTHONPATH=src python -m tracebench smolagents-discover-import \
  examples/smolagents/hold-sketch.json --json-out /tmp/smolagents-discover.json
```

Pinned hold: `examples/smolagents/hold-sketch.json`. Hub: `SMOLAGENTS_DISCOVER_COMPOSE.md`.