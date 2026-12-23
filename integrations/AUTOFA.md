# NVIDIA AutoFA (trend note)

[NVIDIA/AutoFA](https://github.com/NVIDIA/AutoFA) (~750+ stars, fast-rising agent failure analysis) explains *why* agent evals failed using Harbor / NeMo Gym runs: bottom-up discovery, taxonomy classification, and detector reuse.

## Portfolio twist: discover cards + pinned gates

AutoFA uses LLM judges for classification and discovery mining. TraceBench keeps **deterministic** context and harness gates. This bridge imports **portable failure cards** (redacted excerpts only) into the same discover JSON shape as `context-relai-export` and Alerts `--relai-out`.

| AutoFA | TraceBench |
|--------|------------|
| Discover detectors from traces | `autofa-discover-import` → RELAI-shaped audit |
| Taxonomy classify (LLM) | Out of CI; document only |
| Harbor / EvalRDL inputs | Complements `harness-import-harbor-paired` success/cost stats |

```bash
tracebench autofa-discover-import examples/autofa/discover-sketch.json \
  --json-out /tmp/autofa-relai-audit.json
```

Use the audit when drafting frozen scenarios; keep regression on `context-benchmark` JSON.

## KGA tier-1 producer (deterministic)

Failed SkillEvaluator tier-1 rows → portable cards: [AUTOFA_COMPOSE.md](AUTOFA_COMPOSE.md). Pinned example: `examples/autofa/kga-skillevaluator-tier1-sketch.json`.

Hub compose (card rows): agent-evals-lab [`AUTOFA_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AUTOFA_DISCOVER_COMPOSE.md). Pinned card sketch: [`examples/autofa/discover-sketch.json`](../examples/autofa/discover-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Compose: [PORTFOLIO_RELAI_STACK.md](PORTFOLIO_RELAI_STACK.md).