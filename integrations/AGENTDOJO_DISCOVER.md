# AgentDojo discover import

[ethz-spylab/agentdojo](https://github.com/ethz-spylab/agentdojo) benchmarks LLM agents on tool-using suites with optional **prompt-injection attacks** and defenses. TraceBench does **not** run models in CI; it imports a **portable suite rollup** (`agentdojo.suite_report/v1`, `schema_version` 1) shaped like aggregated `SuiteResults` security/utility booleans.

```bash
tracebench agentdojo-discover-import examples/agentdojo/hold-sketch.json \
  --json-out /tmp/agentdojo-discover.json
tracebench discover-ship-gate /tmp/agentdojo-discover.json
```

**Twist:** discover **hold** on injection **security** failures before promoting agent tool policies — orthogonal to [`ABSTAIN_DISCOVER.md`](ABSTAIN_DISCOVER.md) causal abstain rollups.

Sketch: [`examples/agentdojo/hold-sketch.json`](../examples/agentdojo/hold-sketch.json). Hub compose: [`AGENTDOJO_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENTDOJO_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.