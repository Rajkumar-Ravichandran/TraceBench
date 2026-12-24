# Instructor discover import

Trend slice for [instructor-ai/instructor](https://github.com/instructor-ai/instructor) structured LLM outputs → portable `instructor.response_validation_rollup/v1` → TraceBench **`instructor-discover-import`** → **`discover-ship-gate`**.

Each **response-field** row needs full Pydantic field coverage (`fields_validated` / `fields_required`), zero schema drift (`validation_errors` within ceiling), and repair attempts within `max_repair_attempts` on the pinned **model_id + response_model + schema_hash** — not DSPy program-module scoring.

```bash
PYTHONPATH=src python -m tracebench instructor-discover-import \
  examples/instructor/hold-sketch.json --json-out /tmp/instructor-discover.json
```

Pinned hold: `examples/instructor/hold-sketch.json`. Hub: `INSTRUCTOR_DISCOVER_COMPOSE.md`.