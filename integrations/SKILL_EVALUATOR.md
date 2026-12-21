# NVIDIA SkillEvaluator (trend note)

[NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) is a fast-rising repo for **static and live evaluation of Agent Skills** (quality, security, overlap, harness compatibility).

## Fit for this portfolio

| Repo | Suggested use |
|------|----------------|
| **knowledge-graph-data-agent** | `skillevaluator validate` on packaged `skills/` before release |
| **TraceBench** | Keep trajectory/context gates here; add SkillEvaluator in that repo's CI, not duplicated logic |
| **ds-decision-agents** | Validate any new `skills/` folders that steer decision workflows |

## Minimal CI pattern (GitHub)

```bash
pip install skillevaluator
skillevaluator validate ./skills --tiers 1
```

Tier 1 avoids LLM keys. Use `skillevaluator ci init` in the target repo when you want the upstream template PR.

## Twist vs upstream

SkillEvaluator scores **skill folders**. TraceBench scores **runtime traces and tool-output retention**. Use both: skills pass static gates, traces pass regression gates.

Portable tier-1 failure rollups → RELAI discover: [`SKILLEVALUATOR_DISCOVER.md`](SKILLEVALUATOR_DISCOVER.md) (`skillevaluator-discover-import`).

Ledger: [`github-portfolio/TREND_LEDGER.jsonl`](../../github-portfolio/TREND_LEDGER.jsonl).