# crewAI discover import

Trend slice for [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI) multi-agent crews → portable `crewai.crew_task_rollup/v1` → TraceBench **`crewai-discover-import`** → **`discover-ship-gate`**.

Each **crew-task** row needs full delegation coverage, zero tool-error spike, and human-input ceiling on the pinned **crew_id + process + manager_llm**.

```bash
PYTHONPATH=src python -m tracebench crewai-discover-import \
  examples/crewai/hold-sketch.json --json-out /tmp/crewai-discover.json
```

Pinned hold: `examples/crewai/hold-sketch.json`. Hub: `CREWAI_DISCOVER_COMPOSE.md`.