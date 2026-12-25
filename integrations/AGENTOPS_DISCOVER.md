# AgentOps discover import

Trend slice for [AgentOps-AI/agentops](https://github.com/AgentOps-AI/agentops) (agent observability / session monitoring) → portable `agentops.session_rollup/v1` → TraceBench **`agentops-discover-import`** → **`discover-ship-gate`**.

Each **session** row needs `step_count` within `step_coverage_budget`, `tool_failure_rate_milli` under its budget, and `duration_ms` under the project `session_duration_ceiling_ms`.

```bash
PYTHONPATH=src python -m tracebench agentops-discover-import \
  examples/agentops/hold-sketch.json --json-out /tmp/agentops-discover.json
```

Pinned hold: `examples/agentops/hold-sketch.json`. Hub: `AGENTOPS_DISCOVER_COMPOSE.md`.