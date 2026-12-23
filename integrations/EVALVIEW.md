# EvalView golden diff (portable → discover)

[hidai25/eval-view](https://github.com/hidai25/eval-view) (~145★, Dec 2025) snapshots agent **tool order and outputs** against golden baselines — flags `TOOLS_CHANGED`, `OUTPUT_CHANGED`, and `REGRESSION` without LLM judges on the diff itself.

## Portfolio twist: RELAI discover on golden diff summary (no evalview in CI)

TraceBench does **not** run `evalview run` or cloud adapters in CI. Export a **portable diff JSON** after `evalview run --diff` (or hand-build from golden reports) and import failed statuses into discover-shaped audits.

```bash
tracebench evalview-discover-import examples/evalview/diff-sketch.json \
  --json-out /tmp/evalview-discover.json
```

Portable schema: `run_id`, `summary.{passed,tools_changed,output_changed,regression}`, `cases[]` with `test_case`, `status`, optional `detail`.

| EvalView | TraceBench |
|----------|------------|
| `evalview golden save` + `run --diff` | Offline portable JSON only |
| TOOLS_CHANGED / REGRESSION | `evalview-golden:*` findings |
| Deploy gate | `gate_status` fail if `regression` or `tools_changed` > 0 |

Complements OTLP `evaluate` suites and [AGENT_EVAL_PLATFORM.md](AGENT_EVAL_PLATFORM.md) answer-fact imports.

Hub compose (row builder parity): agent-evals-lab [`EVALVIEW_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/EVALVIEW_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/evalview/diff-sketch.json`](../examples/evalview/diff-sketch.json) (`examples/evalview/ATTRIBUTION.md`).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.