# ProactiveInquirer trend (need graphs, no judge)

[dolev31/ProactiveInquirer](https://github.com/dolev31/ProactiveInquirer) scores agent proactivity with **need graphs** recovered from benchmark structure: horizontal needs (stated up front) and vertical needs (unlocked only after earlier evidence). Metrics avoid LLM judges.

## Portfolio twist: need graphs on context benchmarks

TraceBench already gates flat `required_evidence` recall. Cases may add optional `evidence_need_graph` so retention must respect **dependency order** (parent need satisfied before child markers count).

```json
"evidence_need_graph": {
  "schema_version": 1,
  "nodes": [
    {"id": "vendor-context", "requires": [], "markers": ["PartnerB"]},
    {"id": "fcr-metric", "requires": ["vendor-context"], "markers": ["fcr_rate"]}
  ]
},
"minimum_need_graph_recall": { "log-dedupe": 1.0 }
```

Reports include per-strategy `need_graph.need_recall`, `horizontal_need_recall`, `vertical_need_recall`, and gate failures on `minimum_need_graph_recall`. Implementation: `src/tracebench/need_graph.py`.

Example: `examples/kga-sql-context-smoke.json` (pairs with KGA [`TRACE_BENCH_CONTEXT.md`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/docs/integrations/TRACE_BENCH_CONTEXT.md)).

We do **not** ship Q&D training or LiteLLM rollouts in CI. Need graphs complement pinned gates; they do not replace RELAI discover exports ([PORTFOLIO_RELAI_STACK.md](PORTFOLIO_RELAI_STACK.md)).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.