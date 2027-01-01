# claw-eval Pass^3 (trend note)

[claw-eval/claw-eval](https://github.com/claw-eval/claw-eval) (~1k stars) grades agentic LLMs with a **Pass^3** rule: a task counts as solved only if **all three** independent trials succeed (reducing lucky single-run passes).

## Portfolio twist: Pass^3 on imported harness trials

TraceBench does not run claw-eval’s 300 tasks. When a `harness-benchmark` (or Harbor import) has **at least three paired trials per task**, `harness-benchmark` reports a `pass_cubed` block:

- Per-task credit for baseline and candidate harness names
- Macro **Pass^3 rate** (% of tasks with three consecutive trial successes)
- A paired task-bootstrap interval for each rate and for the candidate-minus-baseline difference

Use alongside mean success rate (which treats trials independently). Pass^3 is stricter and matches claw-eval’s robustness story for harness A/B comparisons. The interval resamples task outcomes, not the three trials inside each task. It can be unstable for small task sets and does not prove general performance. Both JSON and HTML reports show the estimates and intervals.

```bash
tracebench harness-benchmark examples/harness-benchmark.json --json-out /tmp/report.json
# inspect report["pass_cubed"]
```

**Discover drafts:** map tasks that missed Pass^3 to RELAI audits (offline portable JSON, no claw-eval runner in CI):

```bash
tracebench claw-eval-discover-import examples/claw-eval/pass3-summary-sketch.json \
  --json-out /tmp/claw-eval-discover.json
```

Sketch shape: per-task `pass_cubed`, `trial_successes`, optional `failure_reason` (`examples/claw-eval/pass3-summary-sketch.json`).

Hub compose (row builder parity): agent-evals-lab [`CLAW_EVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/CLAW_EVAL_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/claw-eval/pass3-summary-sketch.json`](../examples/claw-eval/pass3-summary-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Related: [WEBSITE_BENCH.md](WEBSITE_BENCH.md) Harbor imports.
