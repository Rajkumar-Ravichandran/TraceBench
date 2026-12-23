# Vercel agent-eval discover import

[vercel-labs/agent-eval](https://github.com/vercel-labs/agent-eval) runs framework coding-agent experiments with EVAL.ts fixtures and writes `summary.json` per eval. TraceBench does **not** run Docker sandboxes or agent CLIs in CI; it imports a **portable experiment rollup** (`schema_version` 1) via `vercel-agent-eval-discover-import`.

```bash
tracebench vercel-agent-eval-discover-import examples/vercel-agent-eval/hold-sketch.json \
  --json-out /tmp/vercel-agent-eval-discover.json
tracebench discover-ship-gate /tmp/vercel-agent-eval-discover.json
```

**Twist:** EVAL.ts pass-rate experiment digests become discover findings separate from Harbor runners and Kitaru session-trust evals.

Sketch: [`examples/vercel-agent-eval/hold-sketch.json`](../examples/vercel-agent-eval/hold-sketch.json). Hub compose: [`VERCEL_AGENT_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/VERCEL_AGENT_EVAL_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.