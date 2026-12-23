# Waku Agent release-gate discover import

[ShenSeanChen/waku-agent](https://github.com/ShenSeanChen/waku-agent) runs `make gate` / `waku.ops.release_gate`, persisting `eval_report.json` with deterministic and judge verdicts. TraceBench does **not** run Waku eval suites or LLM judges in CI; it imports a **portable release-gate rollup** (`waku.release_gate/v1`, `schema_version` 1).

```bash
tracebench waku-gate-discover-import examples/waku-gate/hold-sketch.json \
  --json-out /tmp/waku-gate-discover.json
tracebench discover-ship-gate /tmp/waku-gate-discover.json
```

**Twist:** portfolio harness stacks gate on offline Waku deterministic gate failures before promoting loop or memory changes.

Sketch: [`examples/waku-gate/hold-sketch.json`](../examples/waku-gate/hold-sketch.json). Hub compose: [`WAKU_GATE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/WAKU_GATE_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.