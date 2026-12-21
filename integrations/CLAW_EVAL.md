# claw-eval Pass^3 (trend note)

[claw-eval/claw-eval](https://github.com/claw-eval/claw-eval) (~1k stars) grades agentic LLMs with a **Pass^3** rule: a task counts as solved only if **all three** independent trials succeed (reducing lucky single-run passes).

## Portfolio twist: Pass^3 on imported harness trials

TraceBench does not run claw-eval’s 300 tasks. When a `harness-benchmark` (or Harbor import) has **at least three paired trials per task**, `harness-benchmark` reports a `pass_cubed` block:

- Per-task credit for baseline and candidate harness names
- Macro **Pass^3 rate** (% of tasks with three consecutive trial successes)

Use alongside mean success rate (which treats trials independently). Pass^3 is stricter and matches claw-eval’s robustness story for harness A/B comparisons.

```bash
tracebench harness-benchmark examples/harness-benchmark.json --json-out /tmp/report.json
# inspect report["pass_cubed"]
```

Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Related: [WEBSITE_BENCH.md](WEBSITE_BENCH.md) Harbor imports.