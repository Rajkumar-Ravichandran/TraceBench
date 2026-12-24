# Pydantic AI discover import

Trend slice for [pydantic/pydantic-ai](https://github.com/pydantic/pydantic-ai) agent framework → portable `pydantic_ai.tool_validation_rollup/v1` → TraceBench **`pydantic-ai-discover-import`** → **`discover-ship-gate`**.

Each **tool call** row needs full Pydantic schema validation coverage and retry ceiling on the pinned **agent_name + model_name + deps_profile**.

```bash
PYTHONPATH=src python -m tracebench pydantic-ai-discover-import \
  examples/pydantic-ai/hold-sketch.json --json-out /tmp/pydantic-ai-discover.json
```

Pinned hold: `examples/pydantic-ai/hold-sketch.json`. Hub: `PYDANTIC_AI_DISCOVER_COMPOSE.md`.