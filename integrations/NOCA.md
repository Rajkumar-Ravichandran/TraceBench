# NVIDIA NOCA computer-use traces (offline)

[NVIDIA NOCA](https://github.com/NVIDIA/NOCA) is an open computer-use agent for desktop, browser, and terminal work in isolated target environments. It records task events, results, approvals, and intermediate state. TraceBench does **not** run NOCA or provision its sandboxes. It converts exported task events to ATIF v2 for deterministic offline evaluation.

## Twist vs NOCA

| NOCA | TraceBench |
|------|------------|
| Live sandboxes, approvals, recordings | Frozen `noca task events` JSON only |
| Task success / UX | Tool presence, errors, ordering, and reported token-budget assertions |
| Reported model-response token usage | ATIF input/output totals when every response has valid counts; existing token-budget assertions |
| Cost dashboards | Optional `agentbus.cost.usd` on paired OTLP ([AGENTBUS.md](AGENTBUS.md)); the NOCA importer does not estimate cost |

## Workflow

```bash
tracebench noca-import examples/noca-events-demo.json \
  --case-id computer-use-demo \
  --atif-out /tmp/noca.atif.jsonl
tracebench score --suite examples/noca-demo-suite.json \
  --traces /tmp/noca.atif.jsonl
```

Bundled demo: `examples/noca-events-demo.json` + `examples/noca-demo-suite.json` (requires `browser` and `computer` tools, `no_tool_errors`).

## Limits

Importer checks event ordering, paired tool start/complete, and case ID hygiene. It drops prompts, responses, screenshots, and raw task IDs from ATIF output. It records token totals only when every model response has valid usage; otherwise it omits both totals to avoid partial measurements. The totals cover reported model responses and are not a billing estimate. Missing events or partial exports are import failures—not silent passes. TraceBench does not verify NOCA approvals or task correctness. See README § NVIDIA NOCA for full rejection rules.

Discover import: [NOCA_DISCOVER.md](NOCA_DISCOVER.md) (`noca-discover-import` on portable task-eval rollup).

## Portfolio fit

Pairs with [knowledge-graph-data-agent](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent) warehouse context gates and [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) simulator exports: **computer-use** traces here, **decision / causal** simulators there—same TraceBench score/compare CLI.
