# SlopCodeBench checkpoint report example

The JSONL input and reports in this folder are synthetic. They show two problems, adjacent checkpoints, a checkpoint with zero regression tests, and a code-quality tool version change.

Rebuild the reports from the included input:

```bash
tracebench scbench-trajectory examples/scbench/checkpoint_results.jsonl \
  --json-out examples/scbench/trajectory.json \
  --html-out examples/scbench/trajectory.html
```

The HTML file opens locally. It does not use a network connection.
