# Near-Real-Time-Alerts feed health → ship gate

[Near-Real-Time-Alerts](https://github.com/Rajkumar-Ravichandran/Near-Real-Time-Alerts) gates **feed sweep metadata** (latency, error rate, consecutive degraded runs). Gate failures export as RELAI discover audits via `alerts.feed-health-relai-export` (`--relai-out` on `feed_health_gates.mjs`).

Unlike portable `*-discover-import` harnesses, feed health is **native RELAI export** — TraceBench grades it directly with [`discover-ship-gate`](DISCOVER_SHIP_COMPOSE.md).

## Pinned sketch

[`examples/feed-health/sketch-relai-audit.json`](../examples/feed-health/sketch-relai-audit.json) — from `examples/source-health-sketch.json` + `compose_feed_health_discover_stack.mjs` (expected **hold**).

```bash
tracebench discover-ship-gate examples/feed-health/sketch-relai-audit.json
```

## Compose (NRT repo)

```bash
node scripts/compose_feed_health_discover_stack.mjs \
  --report examples/source-health-sketch.json \
  --gates examples/feed-health-gates.json \
  --out-dir output/feed-compose \
  --tracebench-import
```

Hub manifest case **`feed-health-relai`**: agent-evals-lab [`DISCOVER_SHIP_MANIFEST_INDEX.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_SHIP_MANIFEST_INDEX.md). Portfolio gate: [`portfolio_goal_verify.sh`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/scripts/portfolio_goal_verify.sh).

Stack diagram: [`PORTFOLIO_RELAI_STACK.md`](PORTFOLIO_RELAI_STACK.md).