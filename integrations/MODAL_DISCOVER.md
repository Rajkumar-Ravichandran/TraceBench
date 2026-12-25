# Modal discover import

Trend slice for [modal-labs/modal](https://github.com/modal-labs/modal) (serverless GPU / containers / sandboxes for ML agents) → portable `modal.function_rollup/v1` → TraceBench **`modal-discover-import`** → **`discover-ship-gate`**.

Each **function** row needs `quota_headroom_units` budget, `cold_start_p99_ms` within `cold_start_budget_ms`, and `concurrent_peak` under the app `concurrent_invocations_ceiling` on the pinned **app_id + deploy_env + runtime_profile**.

```bash
PYTHONPATH=src python -m tracebench modal-discover-import \
  examples/modal/hold-sketch.json --json-out /tmp/modal-discover.json
```

Pinned hold: `examples/modal/hold-sketch.json`. Hub: `MODAL_DISCOVER_COMPOSE.md`.