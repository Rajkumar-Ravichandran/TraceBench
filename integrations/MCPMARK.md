# MCPMark (portable MCP task report → discover)

[eval-sys/mcpmark](https://github.com/eval-sys/mcpmark) (~480★, MCPMark Verified Dec 2025) stress-tests agents across **Notion / GitHub / Filesystem / Postgres / Playwright** MCP environments with automated verifiers per task.

## Portfolio twist: offline failed-task discover (no MCP in CI)

TraceBench does **not** run MCPMark sandboxes or credentials in CI. Import a **portable task summary** JSON (counts + per-task `success`) so discover workflows see which MCP categories regressed.

```bash
tracebench mcpmark-discover-import examples/mcpmark/report-sketch.json \
  --json-out /tmp/mcpmark-discover.json
```

Portable schema (sketch): `run_id`, `summary.{total,successful,failed}_tasks`, `task_results[]` with `task_name`, `success`, `category_id`, optional `verification_error`. Set **`mcpmark_verified`: `true`** when the run used the default MCPMark Verified task set (Dec 2025); `false` emits a non-comparable discover finding. Build summaries from `save_model_summary` plus exported failures after a local MCPMark run.

| MCPMark | TraceBench |
|---------|------------|
| Isolated MCP env per task | Sketch JSON only in CI |
| Verifier scripts per task | `mcpmark-task:{category_id}` findings |
| Pass@1 / avg@k aggregation | `gate_status` from `failed_tasks` |

Row builder (postgres/filesystem MCP task rows): KGA [`eval/build_mcpmark_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/build_mcpmark_discover_summary.py) + [`examples/mcpmark/task-results-sketch.json`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/examples/mcpmark/task-results-sketch.json).

Hub compose (row builder parity): agent-evals-lab [`MCPMARK_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/MCPMARK_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/mcpmark/report-sketch.json`](../examples/mcpmark/report-sketch.json).

Pair with [AGENT_EVAL_PLATFORM.md](AGENT_EVAL_PLATFORM.md) answer-fact gates and [TINMAN_OPENCLAW.md](TINMAN_OPENCLAW.md) security probes.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.