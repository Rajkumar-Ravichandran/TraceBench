# Hindsight session-gate discover import

[hindsightai/hindsight](https://github.com/hindsightai/hindsight) exports **session detail** JSON with per-thought agent feedback (`used`, `known`, `all_clear`, `outdated`). TraceBench does **not** run a Hindsight server in CI; it imports a **portable session-gate rollup** (`hindsight.session_gate/v1`, `schema_version` 1) derived from those exports (see also [`HINDSIGHT.md`](HINDSIGHT.md) for OTLP recall and benchmark reporters).

```bash
tracebench hindsight-session-discover-import examples/hindsight-session/hold-sketch.json \
  --json-out /tmp/hindsight-session-discover.json
tracebench discover-ship-gate /tmp/hindsight-session-discover.json
```

**Twist:** portfolio harness stacks discover **hold** on `outdated` thought feedback before promoting memory-bank or recall changes.

Sketch: [`examples/hindsight-session/hold-sketch.json`](../examples/hindsight-session/hold-sketch.json). Hub compose: [`HINDSIGHT_SESSION_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/HINDSIGHT_SESSION_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.