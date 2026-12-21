# GCPU branch-search evaluation

GCPU runs several agent branches for one task. In visible mode, its tests select a branch and cancel other branches when possible. Its result file also records `oracle_pass_at_k`, which reports whether any branch passed the hidden tests. That field is an upper bound. It is not the visible selector's result.

TraceBench analyzes the recorded result file without running GCPU or a model:

```bash
tracebench branch-search-benchmark gcpu-visible-results.json \
  --bootstrap 10000 --seed 42 \
  --json-out output/branch-search.json \
  --html-out output/branch-search.html
```

The input must use GCPU visible verification mode. The adapter checks the run summary against the task rows, requires unique task IDs and complete branch slots, validates the selected branch and measurements, rejects duplicate JSON keys, and caps file size, task count, branch count, and bootstrap work.

The report contains:

- Greedy, selected-branch, and oracle pass rates with Wilson 95% intervals.
- The paired selected-minus-greedy pass-rate change with a task bootstrap interval.
- Greedy failures rescued, greedy passes lost, and oracle passes missed by selection.
- Calls, cancelled branches, and median wall time for the greedy branch and branch search.

The bootstrap resamples tasks only. It does not capture model variation or repeated-run variation. Call and timing totals are descriptive because parallel branches can contend for the same GPU. The report includes task IDs and aggregate measurements. It does not include prompt or tool-output text.

## Published result analysis

The example report reads GCPU's `k4_visible_2026-12-16.json` at commit [`f551250d4876407c2a19f9f9a8b5c4f5834f65eb`](https://github.com/Generated-Computers/GCPU/tree/f551250d4876407c2a19f9f9a8b5c4f5834f65eb/bench/agentic). The JSON report and standalone HTML are in [this folder](../examples/gcpu-branch-search/).

On 100 tasks, the visible selector passed 74 tasks and the greedy branch passed 65. The paired task bootstrap interval for the 9 percentage-point change was 3 to 16 points. The oracle upper bound passed 89 tasks, so the selector missed 15 oracle successes. Branch search used a mean of 105.96 calls per task, compared with 26.84 calls in the greedy branch. Median wall time was 81.42 seconds for branch search and 65.47 seconds for the greedy branch. The selected result rescued 10 greedy failures and lost one greedy pass.

This analysis records the values in the pinned upstream result. It does not rerun the benchmark, verify the hidden tests, or establish performance on another model, task suite, or device. The oracle value is a ceiling, not an observed product mode.
