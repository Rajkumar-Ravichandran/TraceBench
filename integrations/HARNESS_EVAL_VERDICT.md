# Harness eval verdict (portable discover)

TraceBench does **not** run replay sandboxes or shell evaluators in CI. It imports a **portable verdict summary** (per-evaluator `pass` / `fail` / `inconclusive` / `error`) and emits RELAI-shaped discover audits.

## CLI

```bash
tracebench harness-eval-verdict-discover-import examples/harness-eval/verdict-sketch.json \
  --json-out /tmp/harness-eval-discover.json
tracebench discover-ship-gate /tmp/harness-eval-discover.json --json-out /tmp/ship-receipt.json
```

Sketch `verdict-sketch.json` includes one required **fail** → **hold** on `discover-ship-gate`.

## Field mapping

| Verdict summary | Discover |
|-----------------|----------|
| `task_id`, `target_label` | Finding pattern + excerpts |
| `evaluator_results[].status` | `fail`/`error` on required rows → findings |
| `summary.failed` | `gate_status` fail when any required blocker |