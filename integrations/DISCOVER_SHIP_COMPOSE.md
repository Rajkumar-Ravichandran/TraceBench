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

Local tests: `tests.test_discover_ship_gate`, `tests.test_portfolio_discover_smoke` (**173** portable importers), and `tests.test_portfolio_discover_ship_smoke` (compose contracts + harbor/inspect/langextract **hold**). Run them with `python -m unittest tests.test_discover_ship_gate tests.test_portfolio_discover_smoke tests.test_portfolio_discover_ship_smoke`. This repo does not use GitHub Actions.

## Hub compose (agent-evals-lab)

Per-domain row builders and pinned sketch decisions: [`DISCOVER_COMPOSE_CATALOG.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_COMPOSE_CATALOG.md) (**165** trend guides + **4** portfolio: agent-crop, AutoFA, Verdict pricer, Harbor run). Case owners: [`DISCOVER_SHIP_MANIFEST_INDEX.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_SHIP_MANIFEST_INDEX.md). Manifest verifier: [`portfolio_goal_verify.sh`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/scripts/portfolio_goal_verify.sh) (**13** pytest crosswalk + **175** manifest cases) — hub [`DISCOVER_SHIP_HUB.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_SHIP_HUB.md) (`test_portfolio_goal_verify_contract`).
