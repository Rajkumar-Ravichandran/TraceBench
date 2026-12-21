# Evidence Ledgers Mini (trend note)

[stevezkw1998/evidence-ledgers](https://github.com/stevezkw1998/evidence-ledgers) (~200★, Dec 2025) is a **synthetic** audit for GUI agents: when a compressed trajectory drops entity fields, a verifier must **abstain** (not guess), **fail** on contradiction, or **success** only with decision-minimal step pointers. Scoring is deterministic (no LLM judge).

## Portfolio twist: abstain gate beside context evidence

TraceBench already scores **missing required evidence** on `context-benchmark` cases and optional **need-graph recall** ([PROACTIVE_INQUIRER.md](PROACTIVE_INQUIRER.md)). Evidence Ledgers formalize the same discipline for **ledger + pointer** verdicts—useful when the trace is a GUI step log rather than warehouse tool JSON.

```bash
tracebench evidence-ledger-baseline \
  --inputs examples/evidence-ledgers/inputs.jsonl \
  --json-out /tmp/evidence-predictions.jsonl
tracebench evidence-ledger-score \
  --inputs examples/evidence-ledgers/inputs.jsonl \
  --labels examples/evidence-ledgers/labels.jsonl \
  /tmp/evidence-predictions.jsonl \
  --json-out /tmp/evidence-report.json
```

| Upstream | TraceBench |
|----------|------------|
| `evaluator.py verify` / `score` | `evidence_ledger.py` + CLI above |
| 16-case `data/*.jsonl` (CC BY 4.0) | `examples/evidence-ledgers/` + [ATTRIBUTION.md](../examples/evidence-ledgers/ATTRIBUTION.md) |
| Model predictions JSONL | CI smoke via verifier baseline (100% verdict + evidence match) |

**Out of scope:** Running real OSWorld / AppAgent trajectories or training judges. Pair ledger abstain gates with RELAI discover imports ([AGENT_CROP.md](AGENT_CROP.md), [AUTOFA.md](AUTOFA.md)) when friction is “claimed success without visible state.”

**Decision simulators:** [ds-decision-agents `ABSTAIN_COMPOSE`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/docs/integrations/ABSTAIN_COMPOSE.md) exports the same `false_successes` gate when causal runs answer instead of abstaining on non-identifiable scenarios.

**Chart vision:** [ChartScope `ABSTAIN_COMPOSE`](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark/blob/main/docs/integrations/ABSTAIN_COMPOSE.md) applies the gate on unanswerable synthetic chart rows.

Portfolio hub: `github-portfolio/ABSTAIN_GATE_COMPOSE.md`.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.