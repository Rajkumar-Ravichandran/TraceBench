# SeClaw discover import

[seclaw-eval/seclaw-eval](https://github.com/seclaw-eval/seclaw-eval) grades OpenClaw security-risk tasks and writes aggregate `scores.json`. TraceBench does **not** run Docker benchmarks in CI; it imports a **portable scores rollup** (`seclaw.bench_scores/v1`, `schema_version` 1).

```bash
tracebench seclaw-discover-import examples/seclaw/hold-sketch.json \
  --json-out /tmp/seclaw-discover.json
tracebench discover-ship-gate /tmp/seclaw-discover.json
```

**Twist:** discover **hold** on sub-threshold SeClaw trajectory scores (default pass bar 0.8) before promoting agent policy changes — complements [AGENTDOJO_DISCOVER.md](AGENTDOJO_DISCOVER.md) injection pairs and [SAFELABS_EVAL_DISCOVER.md](SAFELABS_EVAL_DISCOVER.md) ASI patterns.

Sketch: [`examples/seclaw/hold-sketch.json`](../examples/seclaw/hold-sketch.json). Hub compose: [`SECLAW_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SECLAW_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.