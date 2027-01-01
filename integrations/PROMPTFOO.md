# Promptfoo (trend note)

[promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) (~29k stars, Dec 2026) is a declarative YAML framework for LLM evals, **tool-call**, and **trace** assertions — often with LLM rubrics or red-team probes.

## Portfolio twist: deterministic gates only

TraceBench already scores OTLP and context benchmarks **without API keys**. We use promptfoo as a local runner while keeping graders offline:

| promptfoo idea | TraceBench implementation |
|----------------|---------------------------|
| `trace` / `tool-call` assertions | OTLP suite + `context-benchmark` gates |
| `javascript` assertion | `scripts/promptfoo_deterministic_gates.js` shells to `tracebench` |
| Non-zero exit blocks merge | Run the command locally before review; include its result in the PR description |

No model providers are configured in the example config — echo provider satisfies the runner; assertions do the real work.

## Run locally

```bash
python -m pip install -e .
export TRACEBENCH_ROOT="$(pwd)"
npx promptfoo@0.128.0 eval -c examples/promptfoo/deterministic-gates.yaml
```

Requires Node **^22.22.2** (promptfoo engine constraint). On older Node, use `tracebench` CLI gates directly (documented in `AGENT_TRACE.md`).

## When to use full promptfoo

Add LLM rubrics or red-team (`promptfoo redteam`) only for **exploratory** scans. Pinned regression stays in TraceBench JSON/HTML/JUnit outputs so results stay reproducible.

Portable assertion rollup discover gate: [PROMPTFOO_DISCOVER.md](PROMPTFOO_DISCOVER.md) (`promptfoo-discover-import`). Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Composes with [agent-trace](AGENT_TRACE.md) (session vs regression layers).
