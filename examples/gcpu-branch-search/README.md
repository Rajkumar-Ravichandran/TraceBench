# GCPU visible branch search analysis

This folder contains TraceBench's analysis of the upstream GCPU visible-mode result for 100 tasks. It was generated from the commit-pinned result in [Generated-Computers/GCPU](https://github.com/Generated-Computers/GCPU/blob/f551250d4876407c2a19f9f9a8b5c4f5834f65eb/bench/agentic/results/k4_visible_2026-12-16.json).

The visible selector passed 74 tasks. The greedy branch passed 65. The paired task bootstrap interval for the difference was 3 to 16 percentage points. The oracle upper bound passed 89 tasks. It is not a visible selection result.

The visible selector used 105.96 calls per task on average. The greedy branch used 26.84. Median wall time was 81.42 seconds for branch search and 65.47 seconds for the greedy branch. Branch search rescued 10 greedy failures and lost one greedy pass.

The JSON and HTML reports include task IDs and recorded measurements. They do not include prompts or tool output. See [the integration notes](../../integrations/GCPU_BRANCH_SEARCH.md) for the method and limits.
