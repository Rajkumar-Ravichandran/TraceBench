# NVIDIA NOCA computer-use traces (offline)

[NVIDIA NOCA](https://github.com/NVIDIA/NOCA) (~9k★, Dec 2025) is a fast-rising **sandboxed computer-use** stack (desktop, browser, terminal) with recorded task events. TraceBench does **not** run VMs, browsers, or NOCA itself. This integration converts **exported task events** to ATIF v2 and applies deterministic OTLP/ATIF gates you already use for agent regressions.

## Twist vs NOCA

| NOCA | TraceBench |
|------|------------|
| Live sandboxes, approvals, recordings | Frozen `noca task events` JSON only |
| Task success / UX | Tool presence, errors, ordering, compaction ratios |
| Cost / token dashboards | Optional `agentbus.cost.usd` on paired OTLP ([AGENTBUS.md](AGENTBUS.md)) |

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

Importer checks event ordering, paired tool start/complete, and case ID hygiene. It drops prompts, screenshots, and raw task IDs from ATIF output. Missing events or partial exports are import failures—not silent passes. See README § NVIDIA NOCA for full rejection rules.

Discover import: [NOCA_DISCOVER.md](NOCA_DISCOVER.md) (`noca-discover-import` on portable task-eval rollup).

## Portfolio fit

Pairs with [knowledge-graph-data-agent](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent) warehouse context gates and [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) simulator exports: **computer-use** traces here, **decision / causal** simulators there—same TraceBench score/compare CLI.