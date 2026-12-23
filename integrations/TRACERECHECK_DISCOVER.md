# TraceRecheck discover import

[TraceRecheck](https://github.com/energix-ai/tracerecheck-eval-harness) checks an agent’s **claimed release version** against a **build manifest** the agent did not author (`tracerecheck recheck`). TraceBench does **not** run bpftrace or kernel record in CI; it imports a **portable recheck verdict** JSON (`schema_version` 1) and emits RELAI-shaped discover audits via `tracerecheck-discover-import`.

```bash
tracebench tracerecheck-discover-import examples/tracerecheck/recheck-sketch.json \
  --json-out /tmp/tracerecheck-discover.json
tracebench discover-ship-gate /tmp/tracerecheck-discover.json
```

**Twist:** release-claim verification is separate from trace-quality scoring (`tracecheck`) and from Tracely regression gates — mismatches become high-confidence discover findings without executing the harness Linux root path.

Sketch: [`examples/tracerecheck/recheck-sketch.json`](../examples/tracerecheck/recheck-sketch.json). Hub compose: [`TRACERECHECK_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/TRACERECHECK_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.