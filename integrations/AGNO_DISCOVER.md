# Agno discover import

Trend slice for [agno-agi/agno](https://github.com/agno-agi/agno) proactive agent platform → portable `agno.session_eval_rollup/v1` → TraceBench **`agno-discover-import`** → **`discover-ship-gate`**.

Each **session** row needs full tool-step coverage and pass-rate floor on the pinned **agent_name + team_mode** (coordinate/route/broadcast/tasks).

```bash
PYTHONPATH=src python -m tracebench agno-discover-import \
  examples/agno/hold-sketch.json --json-out /tmp/agno-discover.json
```

Pinned hold: `examples/agno/hold-sketch.json`. Hub: `AGNO_DISCOVER_COMPOSE.md`.