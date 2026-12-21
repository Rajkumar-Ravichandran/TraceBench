# Agent Evaluation Platform (GeneralCase → context gates)

[KaelLee335/agent-evaluation-platform](https://github.com/KaelLee335/agent-evaluation-platform) (~60★, Dec 2025) scores tool-calling agents with **deterministic** rubrics: `required_answer_facts`, `forbidden_answer_facts`, tool-call shape, and replayable JSONL traces — LLM judge optional and side-channel only.

## Portfolio twist: answer-channel facts on `context-benchmark`

TraceBench does **not** run the platform harness or Enterprise Support agent in CI. It imports **General Benchmark Schema v1.0** JSONL and maps answer rubric fields onto pinned **log-dedupe** evidence recall (same discipline as KGA warehouse exports).

```bash
tracebench general-case-context-import \
  examples/agent-eval-platform/tool-calling-sketch.jsonl \
  --benchmark-id agent-eval-platform-sketch-v1 \
  --json-out /tmp/general-context.json
tracebench context-benchmark /tmp/general-context.json
```

| agent-evaluation-platform | TraceBench |
|---------------------------|------------|
| `rubric.required_answer_facts` | `required_evidence` |
| `rubric.forbidden_answer_facts` | `forbidden_content` |
| P0 deterministic evaluators | `context-benchmark` + optional `context-relai-export` |
| SQLite replay store | Out of scope for regression hub |

Pair with OTLP `evaluate` for tool-order checks and [TINMAN_OPENCLAW.md](TINMAN_OPENCLAW.md) for OpenClaw security discover.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.