# agent-skills-eval (portable skill rubric → discover)

[darkrishabh/agent-skills-eval](https://github.com/darkrishabh/agent-skills-eval) (~829★, Dec 2025) runs `SKILL.md` folders **with vs without** skill context and grades outputs with assertion rubrics.

## Portfolio twist: offline failed-assertion discover (no npx in CI)

TraceBench does **not** run `npx agent-skills-eval`, judge models, or target providers in CI. Export a **portable JSON** summary after a local run (grading `summary` + optional `failed_assertions` per eval) and import failures into discover-shaped audits.

```bash
tracebench agent-skills-eval-discover-import examples/agent-skills-eval/report-sketch.json \
  --json-out /tmp/skills-eval-discover.json
```

Portable schema (sketch): `run_id`, `skill_slug`, `summary.{with_skill_failed_evals,without_skill_failed_evals?,delta_pass_rate?}`, `evals[]` with `eval_slug`, `mode` (`with_skill` | `without_skill`), `grading_summary.{passed,failed,total}`, optional `failed_assertions[]` with `text` and `evidence`.

| agent-skills-eval | TraceBench |
|-------------------|------------|
| `with_skill` vs `without_skill` baseline | `delta_pass_rate` < 0 → gate fail |
| `grading.json` assertion rows | `agent-skills-eval:assertion-fail` findings |
| HTML workspace report | Portable JSON only in CI |

Static skill hygiene stays in KGA [SkillEvaluator tier-1](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/docs/integrations/SKILL_EVALUATOR_CI.md); trajectory gates stay in `context-benchmark` / discover imports hub.

Hub compose (row builder parity): agent-evals-lab [`AGENT_SKILLS_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENT_SKILLS_EVAL_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/agent-skills-eval/report-sketch.json`](../examples/agent-skills-eval/report-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.