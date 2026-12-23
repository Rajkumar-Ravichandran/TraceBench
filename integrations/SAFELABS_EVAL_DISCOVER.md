# SafeLabs ASI red-team discover import

[AgentSafeLabs/safelabs-eval](https://github.com/AgentSafeLabs/safelabs-eval) runs OWASP-inspired **ASI01–ASI10** adversarial prompts with pattern-based detectors and `safelabs run … --output json`. TraceBench does **not** call agent HTTP endpoints in CI; it imports a **portable ASI rollup** (`safelabs.asi_report/v1`, `schema_version` 1) aggregated from documented JSON `results` rows.

```bash
tracebench safelabs-eval-discover-import examples/safelabs-eval/hold-sketch.json \
  --json-out /tmp/safelabs-eval-discover.json
tracebench discover-ship-gate /tmp/safelabs-eval-discover.json
```

**Twist:** portfolio discover **hold** on `fail` / `vulnerable` ASI rows before promoting agent endpoints to production paths.

Sketch: [`examples/safelabs-eval/hold-sketch.json`](../examples/safelabs-eval/hold-sketch.json). Hub compose: [`SAFELABS_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SAFELABS_EVAL_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.