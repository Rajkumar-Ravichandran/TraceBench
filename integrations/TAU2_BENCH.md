# τ-bench 2.0 (tau2) trend note

[sierra-research/tau2-bench](https://github.com/sierra-research/tau2-bench) (~2.6k stars, Dec 2025) benchmarks **tool–agent–user** collaboration in airline, retail, telecom (plus intake / banking_knowledge), with text and voice tracks and post-hoc judges.

## Portfolio twist: portable simulation summaries → discover

TraceBench does **not** run `tau2 run` or `tau2 judges` in CI (LLM simulators, API keys, voice). It imports **portable run summary** JSON (per-task `success`, `domain`, optional `failure_reason`) and emits RELAI-shaped discover audits via `tau2-discover-import`.

| τ-bench | TraceBench |
|---------|------------|
| Task reward + NL assertions | `success` boolean per `task_id` (author maps from simulation export) |
| Domain × language cells | `domain` + `language` on each row; `pattern` `tau2-task:{domain}:{language}` |
| Leaderboard submissions | Offline `findings[]` for discover → freeze → pin workflows |

```bash
python -m pip install -e .
tracebench tau2-discover-import examples/tau2/run-summary-sketch.json \
  --json-out /tmp/tau2-discover.json
```

Hub compose (row builder parity): agent-evals-lab [`TAU2_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/TAU2_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/tau2/run-summary-sketch.json`](../examples/tau2/run-summary-sketch.json).

Compose with `context-benchmark` on warehouse tool-output cases ([KGA_TOOL_OUTPUT.md](KGA_TOOL_OUTPUT.md)) and [PORTFOLIO_RELAI_STACK.md](PORTFOLIO_RELAI_STACK.md).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.