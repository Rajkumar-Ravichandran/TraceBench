# Inspect AI eval summaries (discover)

[UKGovernmentBEIS/inspect_ai](https://github.com/UKGovernmentBEIS/inspect_ai) (~3.6k★, fast-growing agent/LLM eval framework from UK AISI) runs composable eval tasks with scorers and sandboxes. TraceBench does **not** call `inspect eval` in CI. It imports a **portable run summary** (per-sample scorer pass/fail) and emits RELAI-shaped discover audits via `inspect-eval-discover-import`.

| Inspect | TraceBench portable |
|---------|---------------------|
| Eval task + samples | `eval_id`, `sample_results[]` |
| Scorer outcome | `success` boolean + `scorer` name |
| Multi-epoch runs | optional `epoch` on samples |

## Workflow

```bash
python -m pip install -e .
tracebench inspect-eval-discover-import examples/inspect/run-summary-sketch.json \
  --json-out /tmp/inspect-discover.json
tracebench discover-ship-gate /tmp/inspect-discover.json
# pinned sketch → hold (2/3 samples failed)
```

Export shape: `schema_version` (1), `run_id`, `eval_id`, `model`, `summary` sample counts, and `sample_results[]`. See `examples/inspect/run-summary-sketch.json`.

Hub compose (row builder parity): agent-evals-lab [`INSPECT_EVAL_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/INSPECT_EVAL_COMPOSE.md) (`compose_inspect_discover_stack`). Pinned sketch: [`examples/inspect/run-summary-sketch.json`](../examples/inspect/run-summary-sketch.json); hub manifest case `inspect-eval-sketch`. See also [DISCOVER_SHIP_COMPOSE.md](DISCOVER_SHIP_COMPOSE.md).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.