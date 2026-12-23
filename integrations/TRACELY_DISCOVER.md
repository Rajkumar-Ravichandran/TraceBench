# Tracely regression gate → discover import

[Tracely-ai](https://github.com/jwuthri-cloud/Tracely-ai) blocks merges when promoted regression cases fail after `tracely replay` / `tracely gate`. TraceBench does **not** call the Tracely API in CI; it imports a **portable gate manifest** JSON (same shape as the gate response) and emits RELAI-shaped discover audits via `tracely-discover-import`.

```bash
tracebench tracely-discover-import examples/tracely/gate-run-sketch.json \
  --json-out /tmp/tracely-discover.json
tracebench discover-ship-gate /tmp/tracely-discover.json --json-out /tmp/ship-receipt.json
```

Pair with **harness-eval-verdict** / **verdict** importers when combining multi-evaluator gates; use **rsi-lab** `gate-round` when the gate receipt should feed weekly hold receipts.

Hub compose (row builder parity): agent-evals-lab [`TRACELY_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/TRACELY_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/tracely/gate-run-sketch.json`](../examples/tracely/gate-run-sketch.json).