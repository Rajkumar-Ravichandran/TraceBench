# Blaxel discover import

Trend slice for [blaxel-ai/blaxel](https://github.com/blaxel-ai/blaxel) (agent sandboxes and isolated execution for AI agents) → portable `blaxel.sandbox_rollup/v1` → TraceBench **`blaxel-discover-import`** → **`discover-ship-gate`**.

Each **sandbox** row needs `egress_headroom_mebi` network budget, `fs_quota_headroom_mebi` filesystem quota headroom, and `session_ttl_ms` within `session_ttl_ceiling_ms` on the pinned **org_id + sandbox_pool_id + runtime_profile**.

```bash
PYTHONPATH=src python -m tracebench blaxel-discover-import \
  examples/blaxel/hold-sketch.json --json-out /tmp/blaxel-discover.json
```

Pinned hold: `examples/blaxel/hold-sketch.json`. Hub: `BLAXEL_DISCOVER_COMPOSE.md`.