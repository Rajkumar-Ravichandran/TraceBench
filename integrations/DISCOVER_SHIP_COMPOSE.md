# Discover → ship gate compose

TraceBench **imports** portable harness summaries into RELAI discover audits. [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) decides whether that audit allows a **ship**-shaped release or needs **hold** / **abstain_review**.

## CLI

```bash
tracebench skillevaluator-discover-import examples/skillevaluator/summary-sketch.json \
  --json-out /tmp/discover.json
tracebench discover-ship-gate /tmp/discover.json --json-out /tmp/ship-receipt.json
# exit 1 when decision is hold or abstain_review
```

Logic mirrors `dsal.relai_discover_ship_receipt.grade_relai_discover_for_ship` (parity test when sibling repo is present).

## Portfolio stack

1. KGA `compose_tier1_discover_stack.py` — tier-1 rows → portable + AutoFA export → optional discover imports ([#201](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/pull/201)).
2. TraceBench `*-discover-import` — RELAI audit JSON.
3. `discover-ship-gate` — release-shaped decision without LLM judges.
4. ds-decision causal / abstain simulators — ground truth for *when* agents should abstain ([`TRACE_DISCOVER_COMPOSE`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/docs/integrations/TRACE_DISCOVER_COMPOSE.md)).

Tests: `tests.test_discover_ship_gate`, `tests.test_portfolio_discover_smoke` (**26** portable importers), `tests.test_portfolio_discover_ship_smoke` (compose contracts + harbor/inspect/langextract **hold**). CI: `.github/workflows/portfolio-discover-ship.yml`.