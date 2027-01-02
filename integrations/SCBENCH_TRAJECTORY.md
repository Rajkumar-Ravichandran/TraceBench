# SlopCodeBench checkpoint trajectory report

[SlopCodeBench](https://github.com/SprocketLab/slop-code-bench) evaluates coding agents over ordered checkpoints as a project specification changes. Its [evaluation command](https://github.com/SprocketLab/slop-code-bench/blob/main/docs/commands/eval.md) writes one JSON object per checkpoint to `checkpoint_results.jsonl`. TraceBench reads that file and creates a local trajectory report. It does not run the SlopCodeBench agent, test suite, or code-quality checker.

```bash
tracebench scbench-trajectory outputs/my-run/checkpoint_results.jsonl \
  --json-out output/scbench-trajectory.json \
  --html-out output/scbench-trajectory.html
```

The importer groups rows by `problem` and sorts them by `idx`. The source `version` field is the problem version, not a file-format version. It must be a positive integer and must stay the same across the rows for one problem. The importer rejects duplicate indices and duplicate checkpoint IDs within a problem. It requires the problem, version, checkpoint, index, state, pass-rate, and regression-count fields. Code-quality measurements and run-cost fields can be missing or null. It omits the source `path` field and other unrecognized fields. Input is limited to 25 MiB and 2,000 non-empty rows.

Pass-rate deltas are reported in percentage points, only between consecutive checkpoint indices where both states are `ran`. Code-quality deltas for `verbosity`, `erosion`, and `cc_max` also require the same non-empty `scb_check_version` at both checkpoints. A failed or skipped checkpoint, version change, missing version, or index gap makes the matching comparison unavailable. The report gives a reason for each unavailable comparison. Zero regression tests produce no regression pass rate. Wide HTML tables support keyboard focus and horizontal scrolling.

The report is descriptive. It does not verify the source measurements, infer that one checkpoint caused a change, or establish general code quality. Do not compare code-quality values across different `scb_check_version` values. The example in [`examples/scbench`](../examples/scbench/README.md) is synthetic.
