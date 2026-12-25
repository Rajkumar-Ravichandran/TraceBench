# E2B discover import

Trend slice for [e2b-dev/E2B](https://github.com/e2b-dev/E2B) (cloud sandboxes / code interpreter for agents) → portable `e2b.sandbox_rollup/v1` → TraceBench **`e2b-discover-import`** → **`discover-ship-gate`**.

Each **sandbox resource kind** row needs full `used_units` budget, `timeout_hits` satisfaction, and sandbox unit ceiling on the pinned **sandbox_id + runtime_profile + template_id**.

```bash
PYTHONPATH=src python -m tracebench e2b-discover-import \
  examples/e2b/hold-sketch.json --json-out /tmp/e2b-discover.json
```

Pinned hold: `examples/e2b/hold-sketch.json`. Hub: `E2B_DISCOVER_COMPOSE.md`.