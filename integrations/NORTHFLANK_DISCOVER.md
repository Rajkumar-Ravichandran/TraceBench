# Northflank discover import

Trend slice for [northflank/northflank](https://github.com/northflank/northflank) (deploy and run containers and services for teams and agents) → portable `northflank.service_rollup/v1` → TraceBench **`northflank-discover-import`** → **`discover-ship-gate`**.

Each **service** row needs `health_check_pass_rate_milli` budget, `revision_lag_ms` within `revision_lag_ceiling_ms`, and `autoscale_headroom_units` budget on the pinned **project_id + deploy_env + region**.

```bash
PYTHONPATH=src python -m tracebench northflank-discover-import \
  examples/northflank/hold-sketch.json --json-out /tmp/northflank-discover.json
```

Pinned hold: `examples/northflank/hold-sketch.json`. Hub: `NORTHFLANK_DISCOVER_COMPOSE.md`.