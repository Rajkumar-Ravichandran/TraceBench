# Tool Eval Bench discover import

[tool-eval-bench](https://github.com/SeraphimSerapis/tool-eval-bench) stress-tests OpenAI-compatible stacks with deterministic mock-tool scenarios. TraceBench does **not** run `tool-eval-bench` against live servers in CI; it imports a **portable rollup** (`schema_version` 1: `summary` + `failures[]`) via `teb-discover-import`.

```bash
tracebench teb-discover-import examples/tool-eval-bench/hold-sketch.json \
  --json-out /tmp/teb-discover.json
tracebench discover-ship-gate /tmp/teb-discover.json
```

**Twist:** serving-stack tool-call regressions become discover findings separate from task harnesses (Harbor, Inspect, claw-eval).

Sketch: [`examples/tool-eval-bench/hold-sketch.json`](../examples/tool-eval-bench/hold-sketch.json). Hub compose: [`TEB_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/TEB_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.