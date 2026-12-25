# RunPod discover import

Trend slice for [runpod/runpod-python](https://github.com/runpod/runpod-python) (RunPod GPU cloud for inference and agents) → portable `runpod.pod_rollup/v1` → TraceBench **`runpod-discover-import`** → **`discover-ship-gate`**.

Each **pod** row needs `gpu_util_headroom_units` budget, `queue_wait_p99_ms` within `queue_wait_budget_ms`, and `endpoint_cold_start_p99_ms` within `endpoint_cold_start_budget_ms` on the pinned **endpoint_id + deploy_env + runtime_profile**.

```bash
PYTHONPATH=src python -m tracebench runpod-discover-import \
  examples/runpod/hold-sketch.json --json-out /tmp/runpod-discover.json
```

Pinned hold: `examples/runpod/hold-sketch.json`. Hub: `RUNPOD_DISCOVER_COMPOSE.md`.