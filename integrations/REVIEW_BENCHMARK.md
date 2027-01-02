# Source-code review benchmark

`tracebench review-benchmark` scores structured code-review findings against a labelled source-diff benchmark. It runs locally and does not invoke an agent, contact a model service, or inspect a Git repository.

## Use cases

- Compare review configurations on the same fixed source changes.
- Measure missed defects and unsupported findings.
- Check whether a cited source quote supports a labelled defect.
- Measure whether repeated runs report the same findings and defect coverage.
- Build small, controlled regression fixtures for a review workflow.

## Input contract

The benchmark JSON uses `schema_version: 1`, a unique `id`, and a `files` array. Each file has a repository-relative POSIX path, its complete text, and one or more 1-based `changed_ranges`. The `defects` array has unique IDs, a file path, an affected line range, a category, and the line numbers that provide direct evidence. Every defect must overlap a declared changed range. A defect can have an `axis`, such as `standards` or `spec`; omitted axes use `general`.

The results JSON uses `schema_version: 1`, the matching `benchmark_id`, and a `runs` array. Each run has a unique ID, a reviewer label, and findings. Each finding has a unique run-local ID, file path, category, 1-based line range, a short claim summary, and optional evidence entries. An evidence entry has a 1-based source line and a quoted substring. Findings can include the same `axis` values as defects. Axis labels are case-insensitive, 1 to 64 characters, and use a letter followed by letters, digits, periods, underscores, or hyphens. A run can include `reviewed_files`, a list of benchmark file paths that the reviewer reports it inspected, or `reported_files_reviewed`, a count reported by a tool. The list can be empty. Unknown and duplicate paths are rejected. If neither field is present, coverage is unknown. A reported count does not prove which files the reviewer inspected.

A run can also include optional `measurements`: `duration_seconds`, `input_tokens`, `output_tokens`, `total_tokens`, `cache_read_tokens`, and `cache_write_tokens`. Duration must be finite and non-negative. Token counts must be non-negative integers. Missing measurements stay unknown; they are not treated as zero. Reviewer means report the count of measured runs for each field. These values do not include a monetary cost because provider prices and billing rules differ.

`tracebench review-import-ocr` converts one complete Open Code Review JSON report. It rejects reports with incomplete status, a review-budget overrun, failed file coverage, or failed code-comment tools. The import preserves findings, line locations, category, and the reported file count. It does not infer categories, axes, evidence quotes, or severity. Imported findings use the `general` axis. Missing categories become `uncategorized`, which do not match labelled defect categories unless the benchmark uses that category. Open Code Review JSON has no required evidence-quote field, so imported matches do not receive evidence-valid credit.

See [`../examples/review-quality/benchmark.json`](../examples/review-quality/benchmark.json) and [`../examples/review-quality/results.json`](../examples/review-quality/results.json) for complete examples.

Run the two-axis fixture locally:

```bash
tracebench review-benchmark \
  examples/review-quality/axis-benchmark.json \
  examples/review-quality/axis-results.json \
  --json-out output/review-axes.json \
  --html-out output/review-axes.html
```

### Compare review results across checkpoints

Use `tracebench review-trajectory` when each revision has its own labelled benchmark and structured reviewer results. The manifest lists checkpoint IDs in chronological order and points to files relative to the manifest. Paths cannot escape the manifest directory. Each checkpoint uses the existing review benchmark schema.

```bash
tracebench review-trajectory \
  examples/review-quality/trajectory/manifest.json \
  --json-out output/review-trajectory.json \
  --html-out output/review-trajectory.html
```

Defect IDs are the link between adjacent checkpoints. Keep an ID only when it names the same defect. The report shows mean overall precision, recall, and F1, mean recall for newly introduced defects, mean recall for defects that persist from the prior checkpoint, and counts of new, persistent, and resolved labels. Recall for a subset is the mean per-run fraction of that subset detected. Subset recall is `null` when its denominator is empty. The first checkpoint has no transition metrics.

Precision and F1 make broad over-reporting visible beside detection recall. This report measures only the supplied labels and review runs. It does not infer defect identity, code erosion, task completion, or general review quality. It does not import SlopCodeBench output. See [`trajectory/`](../examples/review-quality/trajectory/) for a complete offline example.

## Metric definitions

- **True positive** means one finding matches one defect by exact file path, case-insensitive category and axis, and overlapping line ranges.
- **False positive** means a finding has no unmatched defect with a matching file, category, axis, and line range. Duplicate findings do not increase true positives.
- **False negative** means a labelled defect has no matched finding.
- **Precision, recall, and F1** use these one-to-one matches. Empty findings produce zero precision and F1. A non-empty labelled defect set is required.
- **Evidence valid** means a matched finding includes at least one quote that occurs on one of that defect's labelled evidence lines.
- **Finding stability** is mean pairwise Jaccard similarity over normalized file, category, axis, line-range, and claim-summary signatures for runs by the same reviewer. The report stores a one-way summary fingerprint for this calculation and does not expose claim text.
- **Defect stability** is mean pairwise Jaccard similarity over the sets of detected defect IDs for runs by the same reviewer.
- **Reported file coverage** is the number of paths in `reviewed_files`, or the tool-reported file count in `reported_files_reviewed`, divided by the number of benchmark files. This value is self-reported. It does not prove that the reviewer read or correctly analyzed those files. Missing coverage data stays unknown and does not count as zero.

The matching and stability rules are deterministic. Run order and finding order do not change the output. The report contains scores and match IDs. It does not include source contents or evidence quotes.

The JSON report includes overall metrics and a separate metric group for each axis found in the benchmark or run. Findings with an axis that has no labelled defects count as false positives on that axis; recall and F1 are `null` because that axis has no labelled defect denominator. Reviewer means are also grouped by axis. The report also keeps observed time and token measurements separate from quality scores. This keeps standards and specification checks visible as separate results and supports a quality-versus-resource comparison when the source reviewer reports those measurements.

To keep report size bounded, each benchmark and each run can use at most 50 distinct axes.

## Limits

This is a deterministic scorer. It does not test whether an agent can discover a defect, assess prose quality, prove a defect is exploitable, or establish production defect-detection rates. A benchmark is useful only when its labels and changed-line ranges are reviewed by people who understand the code. Synthetic examples demonstrate the format. They are not empirical results.

Keep benchmark labels separate from the input given to a reviewer when you run a blind evaluation. The example puts labels and source text in one file for easy local testing. Do not use that layout for a blind trial.
