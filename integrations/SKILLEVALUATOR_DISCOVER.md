# SkillEvaluator discover import

[NVIDIA/SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) (~5k★) tier-1 static gates (security, harness compatibility, overlap) run in [KGA CI](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/docs/integrations/SKILL_EVALUATOR_CI.md) via a **25-job matrix**, `eval/run_skillevaluator_tier1_matrix.py`, and `eval/compose_skillevaluator_discover.py`. Full native JSON reports are large; TraceBench imports a **portable per-skill rollup** for RELAI discover only.

## Portable shape (schema_version 1)

After local `skillevaluator validate skills/<name> --tiers 1`, map failing skills into a portable summary (KGA helper: [`build_skillevaluator_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/build_skillevaluator_discover_summary.py)):

- `run_id`, `evaluator_version`
- `summary`: `total_skills`, `failed_skills`, optional `successful_skills`
- `skill_results[]`: `skill_id`, `success`, `tier` (1–3), optional `severity`, `finding_id`

Older files can include `failure_reason`. TraceBench accepts that field for compatibility but does not copy it into audits. Free-text validator output can contain private paths or credentials. The audit keeps only structured identifiers and severity.

Sketch: [`examples/skillevaluator/summary-sketch.json`](../examples/skillevaluator/summary-sketch.json).

## CLI

```bash
tracebench skillevaluator-discover-import examples/skillevaluator/summary-sketch.json \
  --json-out /tmp/skillevaluator-discover.json
```

## Portfolio pairing

| Layer | Where |
|-------|--------|
| Tier-1 static gates | KGA `skillevaluator validate` |
| Live skill task pass rates | [`SKILLGRADE.md`](SKILLGRADE.md) / `skillgrade-discover-import` |
| Trajectory retention | `context-benchmark` |

Trend note (non-import): [`SKILL_EVALUATOR.md`](SKILL_EVALUATOR.md).
