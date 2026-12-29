# Source-code review benchmark

`tracebench review-benchmark` scores structured code-review findings against a labelled source-diff benchmark. It runs locally and does not invoke an agent, contact a model service, or inspect a Git repository.

## Use cases

- Compare review configurations on the same fixed source changes.
- Measure missed defects and unsupported findings.
- Check whether a cited source quote supports a labelled defect.
- Measure whether repeated runs report the same findings and defect coverage.
- Build small, controlled regression fixtures for a review workflow.

## Input contract

The benchmark JSON uses `schema_version: 1`, a unique `id`, and a `files` array. Each file has a repository-relative POSIX path, its complete text, and one or more 1-based `changed_ranges`. The `defects` array has unique IDs, a file path, an affected line range, a category, and the line numbers that provide direct evidence. Every defect must overlap a declared changed range.

The results JSON uses `schema_version: 1`, the matching `benchmark_id`, and a `runs` array. Each run has a unique ID, a reviewer label, and findings. Each finding has a unique run-local ID, file path, category, 1-based line range, a short claim summary, and optional evidence entries. An evidence entry has a 1-based source line and a quoted substring. A run can also include `reviewed_files`, a list of benchmark file paths that the reviewer reports it inspected. The list can be empty. Unknown and duplicate paths are rejected. If the field is present, it must include every file with a reported finding. If the field is absent, coverage is unknown.

See [`../examples/review-quality/benchmark.json`](../examples/review-quality/benchmark.json) and [`../examples/review-quality/results.json`](../examples/review-quality/results.json) for complete examples.

## Metric definitions

- **True positive** means one finding matches one defect by exact file path, case-insensitive category, and overlapping line ranges.
- **False positive** means a finding has no unmatched defect with a matching file, category, and line range. Duplicate findings do not increase true positives.
- **False negative** means a labelled defect has no matched finding.
- **Precision, recall, and F1** use these one-to-one matches. Empty findings produce zero precision and F1. A non-empty labelled defect set is required.
- **Evidence valid** means a matched finding includes at least one quote that occurs on one of that defect's labelled evidence lines.
- **Finding stability** is mean pairwise Jaccard similarity over normalized file, category, line-range, and claim-summary signatures for runs by the same reviewer. The report stores a one-way summary fingerprint for this calculation and does not expose claim text.
- **Defect stability** is mean pairwise Jaccard similarity over the sets of detected defect IDs for runs by the same reviewer.
- **Reported file coverage** is the number of unique paths in `reviewed_files` divided by the number of benchmark files. This value is self-reported. It does not prove that the reviewer read or correctly analyzed those files. Missing coverage data stays unknown and does not count as zero.

The matching and stability rules are deterministic. Run order and finding order do not change the output. The report contains scores and match IDs. It does not include source contents or evidence quotes.

## Limits

This is a deterministic scorer. It does not test whether an agent can discover a defect, assess prose quality, prove a defect is exploitable, or establish production defect-detection rates. A benchmark is useful only when its labels and changed-line ranges are reviewed by people who understand the code. Synthetic examples demonstrate the format. They are not empirical results.

Keep benchmark labels separate from the input given to a reviewer when you run a blind evaluation. The example puts labels and source text in one file for easy local testing. Do not use that layout for a blind trial.
