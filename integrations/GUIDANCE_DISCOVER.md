# Guidance discover import

Trend slice for [guidance-ai/guidance](https://github.com/guidance-ai/guidance) constrained / interleaved LLM generation DSL → portable `guidance.template_rollup/v1` → TraceBench **`guidance-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench guidance-discover-import \
  examples/guidance/hold-sketch.json --json-out /tmp/guidance-discover.json
```

Pinned hold: `examples/guidance/hold-sketch.json`. Hub: `GUIDANCE_DISCOVER_COMPOSE.md`.