# Skillgrade (portable eval summary → discover)

[mgechev/skillgrade](https://github.com/mgechev/skillgrade) (~740★, 2025) is an **eval.yaml + grader** harness for coding agents (deterministic scripts, optional LLM rubrics, human review). `skillgrade --format=json` writes `summary.json` as an `EvalReport[]` (`task`, `pass_rate`, `pass_pow_k`, `trials`, `metadata`).

## Portfolio twist: offline sub-threshold task discover (no skillgrade in CI)

TraceBench does **not** run `skillgrade`, Docker sandboxes, or agent API keys in CI. After a local `--smoke` or `--regression` run, map tasks under your `--threshold` into portable JSON and import discover failures.

```bash
tracebench skillgrade-discover-import examples/skillgrade/summary-sketch.json \
  --json-out /tmp/skillgrade-discover.json
```

Portable schema (sketch): `run_id`, `eval_name`, `pass_rate_threshold` (default 0.8), `tasks[]` with `task`, `pass_rate`, optional `pass_pow_k`, `metadata`, `detail`.

| Skillgrade | TraceBench |
|------------|------------|
| `summary.json` EvalReport rows | Sub-threshold `pass_rate` → findings |
| `pass_pow_k` robustness | Carried in excerpt text when exported |
| `--ci --threshold` exit code | `gate_status` fail when any task below threshold |

Pair with [AGENT_SKILLS_EVAL.md](AGENT_SKILLS_EVAL.md) rubric imports and KGA SkillEvaluator tier-1 static gates.

Hub compose (row builder parity): agent-evals-lab [`SKILLGRADE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SKILLGRADE_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/skillgrade/summary-sketch.json`](../examples/skillgrade/summary-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.