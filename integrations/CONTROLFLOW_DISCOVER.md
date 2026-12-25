# ControlFlow discover import

Trend slice for [PrefectHQ/ControlFlow](https://github.com/PrefectHQ/ControlFlow) structured control flow for LLM tasks → portable `controlflow.task_rollup/v1` → TraceBench **`controlflow-discover-import`** → **`discover-ship-gate`**.

Each **flow task** row needs full `fields_populated` budget, downstream dependency satisfaction, and flow field ceiling on the pinned **flow_id + runner_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench controlflow-discover-import \
  examples/controlflow/hold-sketch.json --json-out /tmp/controlflow-discover.json
```

Pinned hold: `examples/controlflow/hold-sketch.json`. Hub: `CONTROLFLOW_DISCOVER_COMPOSE.md`.