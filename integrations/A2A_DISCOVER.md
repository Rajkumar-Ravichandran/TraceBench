# A2A discover import

Trend slice for [a2aproject/A2A](https://github.com/a2aproject/A2A) Agent2Agent protocol → portable `a2a.exchange_rollup/v1` → TraceBench **`a2a-discover-import`** → **`discover-ship-gate`**.

Each **message kind** row needs full delivery budget, payload-field validation budget, and session ceiling on the pinned **session_id + transport_profile + auth_profile**.

```bash
PYTHONPATH=src python -m tracebench a2a-discover-import \
  examples/a2a/hold-sketch.json --json-out /tmp/a2a-discover.json
```

Pinned hold: `examples/a2a/hold-sketch.json`. Hub: `A2A_DISCOVER_COMPOSE.md`.