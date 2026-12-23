# Agent Eval Contract discover import

[jakyeamos/agent-eval-contract](https://github.com/jakyeamos/agent-eval-contract) defines pydantic contracts for eval tasks, runs, scores, and failures. TraceBench does **not** run harnesses or depend on the PyPI package in CI; it imports a **portable bundle** (`schema_version` 1: `eval_run` + `eval_failures[]`) and emits RELAI-shaped discover audits via `aec-discover-import`.

```bash
tracebench aec-discover-import examples/agent-eval-contract/hold-sketch.json \
  --json-out /tmp/aec-discover.json
tracebench discover-ship-gate /tmp/aec-discover.json
```

**Twist:** harness-agnostic eval failure typing (`verification_gap`, …) becomes discover findings separate from harness-eval-verdict rollups and Harbor trial summaries.

Sketch: [`examples/agent-eval-contract/hold-sketch.json`](../examples/agent-eval-contract/hold-sketch.json). Hub compose: [`AEC_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AEC_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.