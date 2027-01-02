# Changelog

## 2027-01-02

- Keep free-text SkillEvaluator failure reasons out of portable discover audits. Preserve structured finding IDs and severity.
- Reject oversized integer timestamps and rounded floats above the signed 64-bit nanosecond limit with a clear input error.
- Add exact JSON Pointer value checks to context benchmarks. This can detect when tool-output reduction changes a structured value or its type, with optional recall gates and offline report details.
- Add an offline SlopCodeBench checkpoint report for pass rates and code-quality measurements. Compare code-quality deltas only across adjacent checkpoints with the same scb-check version, and render maximum-complexity counts as integers.
- Move the long integration-link list off the README opening screen into a grouped integration index. Put the quick start before the index link so new users can find setup steps faster.
- Show mean overall precision and F1 beside recall in review checkpoint trajectory output. This exposes broad over-reporting in the same comparison and keeps the existing per-checkpoint scoring method.

## 2027-01-01

- Add `review-trajectory` to compare labelled source-review results across ordered checkpoints. It reports overall, newly introduced, and persistent-defect recall, plus new, persistent, and resolved label counts. Inputs stay local and use stable user-defined defect IDs; the command does not import SlopCodeBench data or claim to measure code erosion.
- Add dependency-aware execution waves to `worktree-plan`. Validate dependency references and cycles, and serialize known literal path conflicts in its deterministic schedule proposal.
- Add `futureagi-discover-import` for portable Future AGI simulation rollups. The importer validates scenario and goal counts, checks reported gate status, bounds failure-summary input, and omits labels and free-text failure details from audits. Add an offline sketch, CLI tests, and portfolio documentation.
- Replace GitHub workflow instructions in the main guide and portfolio integrations with local pre-merge checks. Add a test that rejects `.github/workflows/` recommendations in TraceBench docs.
- Show reviewer means for input, output, total, cache-read, and cache-write tokens in HTML benchmark reports. Each value includes its measured-run count.
- Add duration-parser regression coverage for `us`, `µs`, `μs`, and `ns` elapsed-time units.

## 2026-12-31

- Keep Cloudflare security-audit imports at `unknown` when no confirmed finding exists, because the separate coverage ledger is not imported or validated; report coverage as `not_assessed`.
- Add paired task-bootstrap intervals for Pass^3 rates and show the results in the harness benchmark HTML report.
- Report unresolved Git merge conflicts and their stage modes in `tracebench worktree-audit`; fail the worker audit until the conflict is resolved.
- Extended `tracebench worktree-audit` to report renamed paths and staged or unstaged file-mode changes, including file-type changes such as regular files replaced by symlinks.
- Added the OpenTelemetry GenAI per-invocation inference-call and tool-call histograms to the offline metric report. The report preserves each invocation separately, including nested agents, and validates the convention units and required operation name.
- Added a bounded local importer for native DeepSeek Harness v4 JSONL session logs. It validates event order and tool-result pairing, maps failures, excludes prompt and tool payloads from reports, and uses log sequence for ordered-tool checks without inventing timestamp precision. Missing result status stays unknown.
- Preserve Open Code Review elapsed time and token measurements in source-review benchmark results. Reports show run values and reviewer means with measured-run counts; missing values remain unknown and no monetary cost is inferred.
- Added optional review axes to the source-review benchmark. Reports score each axis separately and prevent findings on one axis from matching defects on another; omitted axes use the `general` default. Mobile HTML reports keep wide tables in keyboard-accessible scroll regions.
- Added an offline OTLP report for current OpenTelemetry GenAI token counters and histograms. It keeps points separate, limits copied attributes, and reports legacy metric presence without guessing its meaning.
- Validate OTLP metric type and aggregation temporality, and retain histogram temporality in each data point.
- Added an explicit opt-in to include up to 25 case references per recurring failure pattern in local triage reports. Default reports remain aggregate-only; long and over-limit references are counted as omitted.
- Added a bounded offline sandbox-conformance version comparison. It checks comparable scope and complete coverage, reports per-contract transitions, and fails on candidate blockers, missing contained results, or scope drift.
- Added a local Pi Telemetry `StoredTrace` interchange importer with span, event, link, timing, status, and schema-driven evidence redaction support.
- Kept multi-line envelope detection inside the shared trace-file size limit.
- Added synthetic Pi trace and scoring examples, plus validation coverage for malformed and unsafe inputs.
- Redact dotted descendants of sensitive GenAI content fields in reports while preserving non-content usage metadata.

## 2026-12-30

- Preserve OpenTelemetry resource and scope schema URLs from their standard OTLP locations in trace evidence.
- Added a strict Open Code Review JSON importer for the code-review benchmark. It gates on
  completion status, preserves reported file counts, and rejects partial or failed reviews.
- Added offline ingestion for Monocle OpenTelemetry span-array exports, with input bounds, ID and timestamp checks, trace grouping, and a synthetic fixture.
- Added `uv.lock` and documented a locked local test setup for repeatable development installs.
- Fixed the worktree scope regression fixture so it marks its existing file change as planned
  and tests the intended sibling-prefix boundary.
- Added `tracebench worktree-plan` to report exact and parent/child overlaps in declared worker write scopes before parallel work starts. An optional strict mode returns non-zero when scopes overlap. Reports cap path examples and keep the full overlap count. The check is local and deterministic. It does not create worktrees or enforce file ownership.
- Extended `tracebench worktree-audit` to compare committed and uncommitted worker changes with declared `planned_paths`, and fail when a worker changes paths outside its scope.
- Made the offline demo print the IDs of regressed cases so users can find failures from the terminal summary.

## 2026-12-29

- Add local skill-audit freshness checks with optional trust policies and Ed25519 attestations. Reports bind audit results to skill content and state when freshness or signature checks cannot establish trust.
