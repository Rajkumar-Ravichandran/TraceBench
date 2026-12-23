# ZenML Kitaru discover import

[zenml-io/kitaru](https://github.com/zenml-io/kitaru) scores agent sessions with trust evaluators (`schema_version` 1 `EvaluatorResponse` rows). TraceBench does **not** run Kitaru workers or import session JSONL in CI; it imports a **portable rollup** (`summary` + failed `failures[]`) via `kitaru-discover-import`.

```bash
tracebench kitaru-discover-import examples/kitaru/hold-sketch.json \
  --json-out /tmp/kitaru-discover.json
tracebench discover-ship-gate /tmp/kitaru-discover.json
```

**Twist:** session-trust evaluator failures become discover findings separate from Harbor runners and Waza skill-eval rollups.

Sketch: [`examples/kitaru/hold-sketch.json`](../examples/kitaru/hold-sketch.json). Hub compose: [`KITARU_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/KITARU_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.