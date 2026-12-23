# Strands Evals discover import

[strands-agents/evals](https://github.com/strands-agents/evals) runs agent experiments and writes `EvaluationReport` JSON (`overall_score`, `test_passes`, per-case `reasons`). TraceBench does **not** run Strands experiments in CI; it imports a **portable case-failure rollup** (`schema_version` 1) via `strands-eval-discover-import`.

```bash
tracebench strands-eval-discover-import examples/strands-eval/hold-sketch.json \
  --json-out /tmp/strands-eval-discover.json
tracebench discover-ship-gate /tmp/strands-eval-discover.json
```

**Twist:** portfolio agent stacks gate on offline Strands report rollups before promoting tool-use or structured-output changes.

Sketch: [`examples/strands-eval/hold-sketch.json`](../examples/strands-eval/hold-sketch.json). Hub compose: [`STRANDS_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/STRANDS_EVAL_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.