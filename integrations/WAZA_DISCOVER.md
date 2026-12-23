# Microsoft Waza discover import

[microsoft/waza](https://github.com/microsoft/waza) evaluates agent skills and workflows with grader-weighted tasks. TraceBench does **not** run `waza` or download LFS release binaries in CI; it imports a **portable rollup** (`schema_version` 1: `summary` + `failures[]`) via `waza-discover-import`.

```bash
tracebench waza-discover-import examples/waza/hold-sketch.json \
  --json-out /tmp/waza-discover.json
tracebench discover-ship-gate /tmp/waza-discover.json
```

**Twist:** grader-weighted skill eval suites become discover findings separate from Harbor task runners and harness-eval verdict exports.

Sketch: [`examples/waza/hold-sketch.json`](../examples/waza/hold-sketch.json). Hub compose: [`WAZA_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/WAZA_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.