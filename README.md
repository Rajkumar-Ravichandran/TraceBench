# TraceBench

TraceBench turns saved OpenTelemetry (OTLP JSON), Monocle, MLflow trace JSON, ATIF, AG-UI, and DeepSeek Harness session logs into deterministic regression checks. It runs locally, needs no API key, does not call an agent, and does not send traces anywhere.

Its focus is **trace evidence**: compare the tool actions and recorded outcomes from two workflow versions, catch safety or orchestration regressions, and show the exact spans behind each result. It complements framework-specific evaluators by operating on exported traces rather than requiring a particular agent runtime.

### Related repos

- **[rag-eval-bench](https://github.com/Rajkumar-Ravichandran/rag-eval-bench)** — evaluate retrieval coverage and answer citations against a fixed corpus and gold set.
- **[context-sandbox-lab](https://github.com/Rajkumar-Ravichandran/context-sandbox-lab)** — test local tool-output retrieval with SQLite FTS5 and inspect evidence and output-size trade-offs. See the [TraceBench integration](integrations/CONTEXT_SANDBOX.md).
- **Trend integration:** evidence-gated `log-dedupe` context strategy (vs naive compression). See [integrations/HEADROOM.md](integrations/HEADROOM.md).
- **[knowledge-graph-data-agent](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent)** — export SQL/tool dumps to context benchmarks. See [integrations/KGA_TOOL_OUTPUT.md](integrations/KGA_TOOL_OUTPUT.md).
- **OTel observability trend** (Langfuse/OpenLit): how live traces relate to pinned regression. See [integrations/OTEL_OBSERVABILITY.md](integrations/OTEL_OBSERVABILITY.md).
- **agent-trace trend** (session validation before merge): pair with `context-pr-evidence`. See [integrations/AGENT_TRACE.md](integrations/AGENT_TRACE.md).
- **Promptfoo trend** (declarative eval CI): offline bridge via [integrations/PROMPTFOO.md](integrations/PROMPTFOO.md) and `examples/promptfoo/deterministic-gates.yaml`.
- **agent-eval-loop trend** (trace → frozen evals): redacted discover bundles via [integrations/AGENT_EVAL_LOOP.md](integrations/AGENT_EVAL_LOOP.md) and `tracebench context-relai-export`.
- **WebsiteBench trend** (Harbor browser rebuild evals): paired trial import via [integrations/WEBSITE_BENCH.md](integrations/WEBSITE_BENCH.md) and `tracebench harness-import-harbor-paired`.
- **claw-eval trend** (Pass^3 robustness): [integrations/CLAW_EVAL.md](integrations/CLAW_EVAL.md) on `harness-benchmark` reports with 3+ trials per task.
- **Portfolio compose:** [integrations/PORTFOLIO_EVALS.md](integrations/PORTFOLIO_EVALS.md) (eval layer index) · [integrations/PORTFOLIO_RELAI_STACK.md](integrations/PORTFOLIO_RELAI_STACK.md) (discover exports + agent-strace).
- **AutoFA trend** (failure discovery from agent traces): portable card import via [integrations/AUTOFA.md](integrations/AUTOFA.md) and `tracebench autofa-discover-import`.
- **ProactiveInquirer trend** (need-graph proactivity, no LLM judge): optional `evidence_need_graph` on context benchmarks — [integrations/PROACTIVE_INQUIRER.md](integrations/PROACTIVE_INQUIRER.md).
- **agent-crop trend** (local coding-agent friction JSONL): [integrations/AGENT_CROP.md](integrations/AGENT_CROP.md) and `tracebench agent-crop-discover-import`.
- **Roller trend** (harness collect + bench-report): paired harness stats via [integrations/ROLLER.md](integrations/ROLLER.md) and existing `harness-import-harbor-paired`.
- **Evidence Ledgers trend** (abstain vs false success on compressed GUI trajectories): deterministic scorer via [integrations/EVIDENCE_LEDGERS.md](integrations/EVIDENCE_LEDGERS.md) and `tracebench evidence-ledger-score`.
- **GCPU branch-search trend** (visible selection vs oracle pass@k): offline quality and tool-call analysis via [integrations/GCPU_BRANCH_SEARCH.md](integrations/GCPU_BRANCH_SEARCH.md) and `tracebench branch-search-benchmark`.
- **Hindsight trend** (isolated memory banks + session feedback): synthetic OTLP recall suites and offline session aggregates — [integrations/HINDSIGHT.md](integrations/HINDSIGHT.md).
- **Tinman OpenClaw Eval** (security probe JSON): failed attack rows → RELAI discover — [integrations/TINMAN_OPENCLAW.md](integrations/TINMAN_OPENCLAW.md).
- **Cloudflare security-audit skill** (verified findings JSON): preserve verdict and code-location evidence in an offline RELAI discover import — [integrations/CLOUDFLARE_SECURITY_AUDIT.md](integrations/CLOUDFLARE_SECURITY_AUDIT.md).
- **Agent Evaluation Platform** (GeneralCase JSONL): `required_answer_facts` → context evidence gates — [integrations/AGENT_EVAL_PLATFORM.md](integrations/AGENT_EVAL_PLATFORM.md).
- **MCPMark** (MCP Verified task summaries): failed tasks → RELAI discover — [integrations/MCPMARK.md](integrations/MCPMARK.md).
- **EvalView** (golden tool-sequence diff): portable TOOLS_CHANGED/REGRESSION → discover — [integrations/EVALVIEW.md](integrations/EVALVIEW.md).
- **Portable harness discover (offline summaries):** Skillgrade · agent-skills-eval · Harbor run · RSI Eval · DAB · SkillEvaluator · τ-bench · claw-eval Pass^3 · FrontierHarness · SanityHarness — [integrations/PORTFOLIO_EVALS.md](integrations/PORTFOLIO_EVALS.md) (`*-discover-import` CLIs; no sandboxes or API keys in CI). Sketch index: [examples/portable-discover/README.md](examples/portable-discover/README.md). Terminal-Bench / Harbor map: [integrations/TERMINAL_BENCH_COMPOSE.md](integrations/TERMINAL_BENCH_COMPOSE.md).
- **Future AGI simulation rollups:** validate scenario counts and export privacy-bounded failure evidence with [integrations/FUTUREAGI_DISCOVER.md](integrations/FUTUREAGI_DISCOVER.md) and `futureagi-discover-import`.

## Quick start

Requires Python 3.13 or newer. The project is tested on Python 3.13.18 and 3.15.3.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install .

tracebench validate examples/baseline.otlp.json
tracebench validate-suite examples/suite.json
tracebench capabilities
tracebench score \
  --suite examples/suite.json \
  --traces examples/baseline.otlp.json \
  --json-out output/baseline.json \
  --html-out output/baseline.html \
  --junit-out output/baseline.junit.xml
python scripts/demo.py --output output
```

The bundled baseline passes all 15 checks. The demo compares it with a deliberately regressed candidate, identifies three failing workflow cases (approval bypass, repeated document fetches and missing summarization, and a failed tool), and writes redacted JSON, standalone HTML, and JUnit XML reports. The demo exits successfully only when it catches the expected regressions.

To use the comparison as a local pre-merge gate on your own captured exports:

```bash
tracebench compare \
  --suite eval/suite.json \
  --baseline artifacts/baseline.otlp.json \
  --candidate artifacts/candidate.otlp.json \
  --json-out output/comparison.json \
  --html-out output/comparison.html \
  --junit-out output/comparison.junit.xml
```

`validate-suite` checks suite structure and assertion definitions before any traces are available. The compare command exits `0` when the candidate passes without missing or extra cases. It exits `1` for failed or not-evaluable assertions, regressions, missing cases, or unexpected cases. Invalid files and suite definitions exit `2` with a concise diagnostic.

### Compare saved evaluation reports

If you have already removed or archived the raw traces, compare two saved `score` JSON reports:

```bash
tracebench diff-reports \
  output/skill-before.json \
  output/skill-after.json \
  --json-out output/skill-diff.json \
  --html-out output/skill-diff.html \
  --junit-out output/skill-diff.junit.xml
```

The reports must use the same suite ID. The diff lists changed cases and assertions and keeps only case IDs, assertion IDs, assertion types, and statuses. It does not copy trace IDs, span evidence, messages, or input values. The command exits `1` when the candidate report fails, and `2` when a report is invalid or incompatible.

### Triage repeated comparison failures

When you have comparison JSON from several candidate runs against the same suite, group recurring assertion failures without copying trace evidence into another artifact:

```bash
tracebench triage \
  output/comparison-run-1.json \
  output/comparison-run-2.json \
  output/comparison-run-3.json \
  --json-out output/failure-triage.json \
  --html-out output/failure-triage.html
```

Triage reports the assertion type, fail or not-evaluable status, affected run positions, case counts, and run/case rates. Rates use all supplied runs and cases as denominators. It omits case IDs, assertion IDs, failure text, and span evidence. It groups all failures with the same assertion type and status. The input order defines run positions. Triage is an aggregate recurrence view. It does not infer causes, propose fixes, or set a quality gate. It needs at least two distinct comparison reports from the same suite.

For local debugging, add `--include-case-ids` to include up to 25 case references per pattern. A reference contains the input report position and case ID. IDs longer than 256 characters and references after the cap are omitted and counted. Case IDs can contain sensitive data. Review the output before sharing it. Assertion IDs, failure messages, and trace evidence remain excluded.

The `tracebench capabilities` command prints stable JSON for every supported assertion, its required and optional fields, and the limits of its recorded evidence. Integrations can use this command to discover suite capabilities without parsing README text. It needs no trace file or model API.

### Score source-code review findings

Use `review-benchmark` to measure structured review findings against labelled, local source-diff fixtures. It reports defect detection, false positives, evidence-quote validity, repeated-run consistency, and optional self-reported file coverage. It does not call a model or evaluate general code-review quality.

```bash
tracebench review-benchmark \
  examples/review-quality/benchmark.json \
  examples/review-quality/results.json \
  --json-out output/review-quality.json \
  --html-out output/review-quality.html
```

The benchmark file contains source text, changed line ranges, and defect labels. Keep it private when labels must remain hidden from reviewers. The results file contains one or more structured review runs. A finding matches a defect only when its file, category, and 1-based line range overlap. A matching finding counts as supported only when at least one quoted source line matches a labelled evidence line. A one-to-one matcher prevents duplicate findings from increasing recall. Repeated-run Jaccard scores show consistency. The included example is synthetic and makes no claim about real review-tool performance. See [integrations/REVIEW_BENCHMARK.md](integrations/REVIEW_BENCHMARK.md) for the data contract and limits.

Use `review-trajectory` to compare labelled results across ordered checkpoints. It reports overall precision, recall, and F1, plus mean recall for new and persistent defect IDs. Keep the same ID only for the same defect across revisions. The command does not infer code erosion or import another benchmark's output. See the complete local [checkpoint example](examples/review-quality/trajectory/manifest.json).

Benchmarks can set an `axis` on each defect and result finding, for example `standards` or `spec`. Findings match only defects on the same axis, file, category, and overlapping line range. The JSON report gives per-run and reviewer-mean scores for each axis, so a strong standards score cannot hide missed specification defects. An omitted axis is `general`, which keeps existing fixtures compatible. The synthetic [`axis-benchmark.json`](examples/review-quality/axis-benchmark.json) and [`axis-results.json`](examples/review-quality/axis-results.json) show this split. The Open Code Review importer does not infer review axes; its findings use `general` unless a source report has been mapped before scoring.

TraceBench can convert a complete [Open Code Review](https://github.com/alibaba/open-code-review) JSON report to this results format. The importer rejects partial, failed, budget-limited, or out-of-scope reports. It preserves the tool's reported file count as self-reported coverage, plus elapsed time and token counts when the source report provides them. These measurements are observations from the reviewer report; TraceBench does not estimate a monetary cost. It does not invent evidence quotes or score severity. Run the reviewer on an unlabeled copy of the benchmark source; keep the label file private:

```bash
tracebench review-import-ocr \
  examples/review-quality/benchmark.json \
  output/open-code-review.json \
  --reviewer open-code-review/model-label \
  --run-id review-1 \
  --out output/review-results.json
tracebench review-benchmark \
  examples/review-quality/benchmark.json \
  output/review-results.json \
  --json-out output/review-score.json
```

### Compare sandbox conformance versions

Use `sandbox-conformance-compare` to compare producer-reported runs for the same sandbox, profile,
specification, and corpus version. It reports per-contract transitions and fails when either run
has incomplete coverage, contract scope or definitions changed, or the candidate has a blocking
result or no contained contract. It does not execute sandbox probes or verify the producer. The bundled files are
synthetic sketches, not measured results. See
[integrations/SANDBOX_CONFORMANCE_COMPARE.md](integrations/SANDBOX_CONFORMANCE_COMPARE.md).

```bash
tracebench sandbox-conformance-compare \
  --baseline examples/sandbox-conformance/baseline-sketch.json \
  --candidate examples/sandbox-conformance/candidate-sketch.json \
  --json-out /tmp/sandbox-comparison.json
```

This example exits `1` because the candidate reports a new escape.

### Monocle span-array input

TraceBench reads [Monocle's local JSON export](https://github.com/monocle2ai/monocle): an array of OpenTelemetry spans with `context.trace_id`, `context.span_id`, timestamps, status, attributes, events, and resource attributes. This includes local files produced by [DeerFlow's Monocle exporter](https://github.com/bytedance/deer-flow/blob/main/docs/guide/observability.md). TraceBench groups spans by trace ID, preserves parent and link relationships, records case IDs when present, and maps Monocle tool spans to the standard `tool.name` field when their tool name is available. No Monocle package, API key, service, or network access is required.

### DeepSeek Harness session logs

TraceBench imports native local DeepSeek Harness session JSONL logs. It also reads bundled `.jsonl.zstd` logs when Python 3.14+ or the `zstd` extra is available. Normal trace commands detect the session header automatically. The importer validates event sequence, timestamps, tool call/result pairing, and required event types. It keeps tool names, call IDs, sequence numbers, and error state. It does not copy prompts, tool arguments, or tool output into the trace report. An interrupted call remains `UNSET`; TraceBench does not treat it as a success. Ordered-tool checks use event sequence numbers, so equal millisecond timestamps do not create false timing precision.

```bash
tracebench score --suite examples/deepseek-harness/demo-suite.json \
  --traces examples/deepseek-harness/session.jsonl \
  --json-out output/dsh-evaluation.json
```

See [the DeepSeek Harness integration note](integrations/DEEPSEEK_HARNESS.md) for the input contract and limits. This integration does not run DeepSeek Harness or claim task success from session metadata.

The example is synthetic and contains no real agent output:

```bash
tracebench validate examples/monocle/synthetic-trace.json
tracebench score --suite examples/monocle/demo-suite.json \
  --traces examples/monocle/synthetic-trace.json \
  --json-out output/monocle-report.json
```

The reader enforces the shared 25 MiB file limit and rejects duplicate JSON keys, invalid IDs, invalid timestamps, and conflicting case IDs. Raw span attributes remain trace data. Do not score exports that contain data you do not want in local reports.

### Pi Telemetry stored-trace input

TraceBench reads SDK-produced [Pi Telemetry `StoredTrace` records](https://raw.githubusercontent.com/earendil-works/pi/main/packages/telemetry/README.md) through the versioned `tracebench.pi-telemetry/v1` JSON envelope. Put the records returned by the Pi telemetry store in the envelope's `traces` array. Add `schemas` when you want schema fields marked `sensitive` to be removed from report evidence. Put `tracebench.case_id` in a span's attributes to map the trace to a suite case.

```bash
tracebench validate examples/pi-telemetry-demo.json
tracebench score --suite examples/pi-telemetry-demo-suite.json \
  --traces examples/pi-telemetry-demo.json \
  --json-out output/pi-telemetry-report.json
```

The reader maps stored spans, parent IDs, events, links, status, and millisecond timestamps into TraceBench spans. It hashes trace and span IDs into stable labels. This is not secure anonymization. Schema-marked values remain available to local assertions in memory and are redacted from report evidence. The envelope is a TraceBench interchange format; Pi does not define this file format. TraceBench does not connect to the Pi CLI, a model, or a telemetry service, and it does not import Pi metrics. You must provide the stored records. The bundled records are synthetic.

### ATIF v2.0 trajectory input

TraceBench also reads consolidated ATIF v2.x `.atif.jsonl` files and `.atif.tar.zst` archives. It creates one trace per trajectory and keeps retries and subagents separate. Root trajectory IDs map to suite case IDs by default. To use another case ID, set `trajectory.extensions["com.tracebench"].case_id`. Branches without this extension stay in the report's `trajectory_lineage` and do not count as unexpected test cases. Archives need `atif.jsonl` as the first entry. TraceBench reads that file in memory. It does not extract files or hydrate blob references. It rejects unsafe paths and links. It also reads gzip (`.gz`) and Zstandard (`.zst`) wrappers. Decompressed content stays within the same 25 MiB input limit. Zstandard uses Python 3.14+ built-in support. On Python 3.13, install `tracebench[zstd]`.

TraceBench can also read live ATIF v2 `.atif-e.jsonl` event logs when you install the official ATIF SDK extra:

```bash
pip install 'tracebench[atif]'
tracebench validate run.atif-e.jsonl
tracebench score --suite examples/atif-demo-suite.json \
  --traces run.atif-e.jsonl --json-out output/atif-report.json
```

TraceBench consolidates the event log with the official ATIF SDK in memory, then applies the same trajectory checks without writing a consolidated copy to disk. The event input uses the same 25 MiB limit as other trace inputs. The base TraceBench install remains dependency-free.

When an input header includes `meta.manifest`, TraceBench checks each listed session and trajectory preview against its body record. It rejects duplicate, missing, or mismatched preview entries before scoring. Partial previews are valid. Body records remain the source of evaluation data.

The `atif_trajectory_status` assertion checks the status recorded on the [ATIF v2 trajectory](https://atif.harborframework.com/spec/v2.0), for example `completed`. It returns `not_evaluable` when the input is not ATIF v2 or the status is absent. This checks harness metadata only; it does not prove that the task result is correct or that the export contains every trajectory.

The `atif_child_trajectory` assertion checks that an expected retry, subagent, or other child trajectory is present in the same ATIF session and has the expected parent trajectory and `parent_reason`. It fails when the expected child is missing or belongs to another known session. It returns `not_evaluable` when the parent or child has no session ID, because the same-session relationship cannot be verified. It does not prove that the child export contains every step or action. The ATIF demo suite includes this check.

Tool assertions can match the raw ATIF action name or its canonical action type. For example, `shell_command` can match `Bash`, `exec_command`, or another harness name when the action supplies that canonical type.

```bash
tracebench validate examples/atif-v2-demo.jsonl
tracebench score --suite examples/atif-demo-suite.json \
  --traces examples/atif-v2-demo.jsonl \
  --json-out output/atif-report.json
```

The same fixture records a context compaction. Check its 25% token ratio against the 30% limit:

```bash
tracebench score --suite examples/atif-compaction-suite.json \
  --traces examples/atif-v2-demo.jsonl \
  --json-out output/atif-compaction-report.json
```

The reader checks populated manifest fields, trajectory-before-step ordering, and ascending step IDs. Token-budget checks use `trajectory.final_metrics.total_input_tokens` and `total_output_tokens` when present. These ATIF trajectory totals include metrics from steps and tool actions, so TraceBench does not add step totals a second time. When a final total is absent, TraceBench uses its existing span-level measurements. Timing checks return `not_evaluable` when ATIF omits a step or action start or end time. TraceBench does not infer timing or download external output blobs. This adapter maps the ATIF fields used by TraceBench; it is not a full ATIF conformance validator.

### Check skill audit freshness

Use `tracebench skill-audit-hash` to bind an audit record to the files in a local skill directory.
Use `tracebench skill-audit-check` to detect changed or missing content before use. This check does
not run a scanner or prove that a skill is safe. An optional `--policy` file can require an
approved scanner version, a maximum audit age, and a trusted Ed25519 signature. See the
[audit freshness guide](integrations/SKILL_AUDIT_FRESHNESS.md) for key setup, signing,
verification, the manifest format, and limits.

### NVIDIA NOCA task event input

TraceBench converts one [NVIDIA NOCA](https://github.com/NVIDIA/NOCA) task event export to ATIF v2. Use the JSON output from `noca task events`; the importer accepts the NOCA event object and its CLI envelope. Give each export a case ID that matches an evaluation suite:

```bash
tracebench noca-import run-events.json \
  --case-id computer-use-demo \
  --atif-out output/noca-run.atif.jsonl
tracebench validate output/noca-run.atif.jsonl
tracebench score --suite examples/noca-demo-suite.json \
  --traces output/noca-run.atif.jsonl \
  --json-out output/noca-report.json
```

To include the task outcome, save the JSON output from `noca task result` and pass it with
`--result`. TraceBench checks that the result and event export refer to the same task. It maps
NOCA `succeeded`, `failed`, and `stopped` to ATIF `completed`, `failed`, and `cancelled`. A
non-terminal result is rejected. The importer copies only this mapped status; it does not copy
the task query, final answer, plan, step details, or other result fields. Without `--result`,
the ATIF trajectory has no status and TraceBench does not infer one from the events.

```bash
tracebench noca-import run-events.json \
  --case-id computer-use-demo \
  --result run-result.json \
  --atif-out output/noca-run.atif.jsonl
```

The importer keeps tool names, paired start and completion times, and explicit tool error state. Export the full event list without `--limit`; a partial export can omit a matching tool event and will fail import. It omits model prompts and response content, tool arguments and results, screenshots, event IDs, and raw task IDs. It accepts only short case labels made from letters, digits, periods, underscores, colons, and hyphens. Use a non-personal suite label. When the source task ID is present or supplied with `--task-id`, the importer rejects a case label that contains it. Tool names, timestamps, and the case label remain in the output; review them before sharing a report. The importer rejects duplicate or unordered event sequence numbers, unmatched or conflicting tool events, changed tool names, and invalid timestamps. It maps tool validation failures to failed tool attempts. These checks do not prove that a task result is correct, that an approval policy was followed, or that a sandbox blocked an action.

When every `model_response` event has valid non-negative integer `input_tokens` and
`output_tokens`, the importer sums those fields into ATIF trajectory `final_metrics`. A missing
or invalid count in any response omits both totals; TraceBench never reports partial totals as
complete. Response text and other model fields are discarded. A suite can then use its existing
`max_input_tokens` assertion. These counts cover reported model responses, not failed requests
without usage, and they are not a billing estimate.

The bundled fixture contains synthetic tool events and private canary text in arguments and results. The importer must remove that text from its ATIF output:

```bash
tracebench noca-import examples/noca-events-demo.json \
  --case-id computer-use-demo \
  --atif-out output/noca-demo.atif.jsonl
tracebench score --suite examples/noca-demo-suite.json \
  --traces output/noca-demo.atif.jsonl
```

### AG-UI 1.0 event input

TraceBench reads saved [AG-UI 1.0 event streams](https://docs.ag-ui.com/spec/1.0/events/lifecycle) in a JSON event array, JSONL, or SSE `data:` lines. It groups runs by `RUN_STARTED` and a terminal event. It maps each `runId` to a suite case ID, then maps tool calls, argument deltas and chunks, tool results, and completed assistant text into the normal assertion model. `RUN_FINISHED` success or legacy no-outcome runs may provide a final response. Interrupted and cancelled outcomes keep their status and do not provide a final response. It does not validate full AG-UI conformance.

AG-UI event order is not elapsed time. The adapter keeps event positions separate from timestamps. `ordered_tools` can pass only when complete tool start and end events prove strict order. `parallel_tools_before_join` can prove overlapping tool event ranges and a later join, but it cannot prove a minimum overlap duration. Latency and async timing checks are not evaluable. `no_tool_errors` and `approval_before_tool` are not evaluable because AG-UI does not define common tool error or approval outcome fields. A run error or incomplete message cannot produce a normal final-response match.

Use this offline fixture to check parallel event order without adding timestamps:

```bash
tracebench score --suite examples/agui-parallel-suite.json \
  --traces examples/agui-parallel-demo.json \
  --json-out output/agui-parallel-report.json
```
Step IDs accept JSON integers and decimal-string integers. Other string forms, booleans, and non-positive values are invalid.

### Agent trace archive economics

Agent traces can grow during long retention periods. The `archive-benchmark` command compares local gzip and xz results. You can add optional ilogs compression. It measures compression and restore time, checks restored bytes, and counts the ilogs model storage estimate. Reports omit paths, file names, content, and hashes.

```bash
tracebench archive-benchmark artifacts/agent-traces \
  --include-ilogs \
  --model-share-count 10 \
  --json-out output/archive-economics.json \
  --html-out output/archive-economics.html
```

Install the optional compressor with `pip install 'tracebench[compression]'`. The first ilogs run can download model weights. The default estimate is about 405 MB for the default coder or 508 MB for the long coder. Use `--model-bytes` to replace the estimate with a measured value. `--model-share-count` allocates one model copy across benchmark sets. It does not divide the model across files in one set. gzip and xz always run without this extra. TraceBench does not delete or modify input files.

If the automatic Metal device fails its self-test, add `--ilogs-device cpu`. CPU compression and restore can be very slow. The command keeps the selected device local to that run and restores the previous environment setting afterward.

This command measures the selected local corpus. It does not verify vendor-wide compression claims. The ilogs compression time includes model startup and any first-run model download during that invocation; compare it with gzip and xz as a cold-start measurement. A small corpus can use more storage with ilogs after model weights are counted. The ilogs dependency is optional and is pinned to version 0.1.2 because its archive format is new.

### A2A-style parallel delegation

The [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) now has optional Agent2Agent support. This offline ATIF example shows two delegated agent actions running in parallel, followed by a merge action. TraceBench checks recorded overlap, merge timing, tool errors, parent links, and whether the merge inputs contain both recorded worker result IDs:

```bash
tracebench score --suite examples/atif-a2a-suite.json \\
  --traces examples/atif-a2a-demo.jsonl \\
  --json-out output/atif-a2a-report.json
```

The `parallel_results_consumed` assertion compares IDs in each worker result with IDs in the join tool arguments. It returns `not_evaluable` if the trace omits an ID field. It checks trace records; it does not prove that the merge read or understood the result content. The fixture is synthetic. It does not start an A2A client or prove that remote agents ran. Change the risk-agent timestamps to `2026-12-20T00:00:03.010Z` and `2026-12-20T00:00:03.050Z` to see the overlap assertion fail.

## Codex plugin

TraceBench includes an optional Codex plugin with a local evaluation workflow. It guides users to validate selected trace inputs, check report paths before writing, keep reports local, and describe evidence limits. The plugin has no MCP server, model dependency, or network action. It does not collect or transmit traces.

From Codex CLI, add this repository marketplace and install the plugin:

```bash
codex plugin marketplace add Rajkumar-Ravichandran/TraceBench --ref main
codex plugin add tracebench@tracebench
```

Start a new Codex session after installation. To test the plugin files from this repository, run `PYTHONPATH=src python -m unittest discover -s tests -v`. Plugin execution still requires TraceBench to be installed in the environment where the user runs the skill.

## What it checks

An evaluation suite is a versioned JSON file. Each case ID must match a trace attribute named `tracebench.case_id` or `test.case_id`. Each case contains deterministic assertions:

Cases can also include optional string `dimensions`, such as `{"runtime":"local","task":"retrieval"}`. The JSON score summary groups assertion counts and pass rates by each dimension value. It reports cases without a value as `unlabelled_cases`; those cases do not enter that dimension's groups. Rates use assertions as the denominator, and `not_evaluable` assertions remain visible and do not count as passes. Dimensions describe benchmark cases. They do not infer labels from trace content.

| Assertion | What it proves |
| --- | --- |
| `required_tool` | A named tool span occurred. |
| `span_attribute` | Every span whose name matches a glob records an expected attribute value. Missing span or attribute evidence is not-evaluable. |
| `forbidden_tool` | A named tool span did not occur. |
| `tool_argument` | Every invocation of a named tool records the expected argument value. A conflicting invocation fails; missing argument evidence is not-evaluable. Dotted paths can address OTLP key-value-list attributes. |
| `max_tool_calls` | The trace contains no more than a set number of identified tool spans, globally or for one named tool. This counts recorded calls; it does not estimate money or stop a live agent. |
| `ordered_tools` | Named tool spans occurred in a strict, non-overlapping order. Overlapping spans are not-evaluable rather than arbitrarily ordered. |
| `parallel_tools_before_join` | Named worker tool spans overlapped, and a named join tool started after all workers completed. Timestamped traces can require a minimum overlap duration. AG-UI traces can prove overlap and join order from event positions, but cannot prove a duration. Optional `actor_key` and `workspace_key` require distinct recorded actor and workspace values per worker. This checks recorded evidence only. It does not prove OS-level process or worktree isolation, or correct worker results. |
| `parallel_results_consumed` | Each worker records a result ID, and the join arguments contain each ID exactly once. Set `result_path` and `join_input_path` to the matching fields. This checks trace IDs, not whether the join used or understood the result contents. Missing ID evidence is not-evaluable. |
| `approval_before_tool` | A recorded approval with `approval.outcome=approved` completed before **every** protected tool call. Set `outcome_key` and `approved_value` to match your trace schema. Optional `actor_key` requires both spans to record the same actor. Missing actor evidence is not-evaluable, and a recorded actor mismatch fails. This checks trace evidence only. |
| `no_tool_errors` | No identified tool span has OTLP error status. |
| `no_orphan_spans` | Every non-root span's parent ID resolves in the same trace. |
| `final_contains` | The final response span includes required text. |
| `final_not_contains` | The final response span excludes a case-insensitive literal, such as a synthetic cross-user memory canary. Missing or non-string final output is not-evaluable. |
| `final_citations_in_tool_results` | Structured citation IDs on the final-response span are a subset of IDs returned by prior calls to a named tool. It checks recorded ID provenance, not whether the source supports the claim. |
| `tool_result_not_contains` | Every invocation of a named tool records a string result that excludes a case-insensitive literal. Missing or non-string results are not-evaluable. Result evidence is redacted in reports. |
| `tool_result_equals` | Every invocation of a named tool records a structured result field equal to a JSON value. The result can be a structured attribute or a JSON object string. Missing fields and invalid JSON are not-evaluable. |
| `cross_span_value_not_contains` | A non-empty string from selected source spans does not appear in selected target span attributes. The report lists span IDs without copying the source value. It detects exact literal reuse only; it does not detect paraphrases, encoding, or channels absent from the trace. |
| `max_latency_ms` | The elapsed trace duration is within a specified bound. |
| `max_energy_joules` | One OpenJarvis sample stays within a joule limit for the required energy basis and, when set, measurement method and CPU, GPU, DRAM, ANE, or SoC rail. Missing or mismatched evidence is not-evaluable. |
| `max_input_tokens` | The sum of reported input tokens in a case is within a non-negative integer limit. |
| `max_compaction_token_ratio` | Every recorded ATIF v2 compaction keeps `tokens_after / tokens_before` within a finite, non-negative limit. Missing counts are not-evaluable. |
| `max_output_tokens` | The sum of reported output tokens in a case is within a non-negative integer limit. |
| `max_total_cost_usd` | The sum of a documented per-span USD cost attribute (default `agentbus.cost.usd`) is within limit. |

See [integrations/AGENTBUS.md](integrations/AGENTBUS.md) for the AgentBus cost-regression mapping. See [examples/suite.json](examples/suite.json) for a complete suite. Missing evidence is reported as `not_evaluable` and fails the gate by default; it is never silently counted as a pass. A missing required action is a failure. The importer reports partial parent topology so reviewers can see orphan spans without discarding otherwise useful trace evidence.

### Check recorded worker worktrees

`tracebench worktree-audit workers.json` compares each manifest entry with Git's registered worktree list. The manifest uses `schema_version: 1`, a repository path, and a non-empty `workers` array. Each worker has a unique `id`, `path`, `branch`, and full `head_commit` object ID. An optional full `base_commit` object ID must be an ancestor of the registered worktree `HEAD`. Relative repository and worktree paths resolve from the manifest directory. Each registered worker also reports staged, unstaged, untracked, and unresolved paths from one Git status snapshot. Its `change_details` field reports rename paths, staged or unstaged file-mode changes, file-type changes, and unresolved merge conflicts with Git's stage modes. An unresolved conflict fails the worker audit. Shared in-progress paths appear under `uncommitted_risks`. For workers with matching registered state and the same base commit, committed paths changed by more than one worker appear under `integration_risks`. Git's merge simulator marks each committed overlap as `clean` or `conflict` for the recorded heads. This is a textual merge check. A clean merge does not prove that changes are semantically compatible. Ignored files are excluded.

Each worker can also include `planned_paths`, the same literal repo-relative paths used by `worktree-plan`. This post-work check requires `base_commit`. It compares committed paths from that base to the recorded head with staged, unstaged, and untracked paths in the current worktree. A planned path covers that exact path and paths below it. Any out-of-scope path makes the worker and report status `fail`. The report keeps total counts and up to 100 path examples. This detects scope drift after work; it does not prevent a worker from writing outside its plan.

```json
{
  "schema_version": 1,
  "repository": "/path/to/repository",
  "workers": [
    {
      "id": "analyst-a",
      "path": "/path/to/worktree-a",
      "branch": "agents/analyst-a",
      "base_commit": "<full Git object ID>",
      "head_commit": "<full Git object ID>",
      "planned_paths": ["src/metrics.py", "tests/test_metrics.py"]
    }
  ]
}
```

The command returns a non-zero status for a worktree mismatch or a declared-scope violation. A shared changed path does not fail the registration check; it appears as a review risk. The audit checks Git registration, the manifest's branch and commit values, committed and uncommitted path overlap, planned scope, and textual mergeability of the recorded heads. The working-tree report is a snapshot. It does not prove process or OS isolation, worker identity, exclusive file access, correct work, or semantic independence. The manifest is supplied evidence and can be stale or inaccurate.

### Preflight planned worker scopes

Before parallel agents start, `tracebench worktree-plan agents.json` checks whether their declared write scopes overlap. Each worker has a unique `id` and a non-empty `planned_paths` list of literal, repo-relative paths. Exact matches and parent/child paths appear in `planned_scope_risks`; sibling files do not count as overlaps. Check `review_required` before work starts. This report does not create worktrees or enforce the plan. Use the same manifest with `worktree-audit` after workers finish to detect paths outside their declared scopes.

Workers can also name prerequisite worker IDs in `depends_on`. The report adds deterministic
`execution_waves` that respect those dependencies and place workers with overlapping literal
paths in different waves. The planner rejects unknown dependencies and dependency cycles. This
is a greedy schedule proposal: it does not infer semantic dependencies or enforce process
isolation. Review `planned_scope_risks` even when a schedule is present.

```json
{
  "schema_version": 1,
  "workers": [
    {
      "id": "agent-a",
      "planned_paths": ["src/metrics.py", "tests/test_metrics.py"]
    },
    {
      "id": "agent-b",
      "planned_paths": ["src/alerts.py", "tests/test_alerts.py"],
      "depends_on": ["agent-a"]
    }
  ]
}
```

Save this as `agents.json`, then run:

```bash
tracebench worktree-plan agents.json --json-out /tmp/worktree-plan-report.json
```

Add `--fail-on-overlap` when a local script must stop if any worker scopes overlap.

For a preflight and post-work check, keep the same `planned_paths` in a worktree manifest. Run `worktree-plan` before the workers start, then update each worker's `head_commit` and run `worktree-audit` after they finish:

```bash
tracebench worktree-plan workers.json --fail-on-overlap
tracebench worktree-audit workers.json --json-out /tmp/worktree-audit-report.json
```

The check supports up to 128 workers, 256 paths per worker, and 8,192 paths per manifest. It limits each path to 1,024 characters and 64 segments. Each worker-pair risk includes the total overlap count and up to 100 path-pair examples. A valid report can still contain review risks. It does not expand globs, infer undeclared dependencies from paths or task meaning, or prove that agents will stay within the declared paths. Review every reported overlap before assigning parallel work.

The `cross_span_value_not_contains` assertion supports deterministic privacy regression checks across recorded channels. For example, select `memory.store` and `record.value` as the source, then select `logger.*` and `log.message` as the target:

```json
{
  "type": "cross_span_value_not_contains",
  "source_span": "memory.store",
  "source_key": "record.value",
  "target_span": "logger.*",
  "target_key": "log.message"
}
```

This check uses exact strings and test-only canaries. It does not classify personal data or replace a privacy scanner.

### Browser analyst workflow example

TraceBench can regression-check exported evidence from a browser-based analyst workflow. The
synthetic example checks that the agent records the requested dashboard period, follows a
read-only navigation and query sequence, cites IDs returned by the query, reports a required
finding, and does not call a publish tool:

```bash
tracebench validate-suite examples/browser-analyst-suite.json
tracebench compare \
  --suite examples/browser-analyst-suite.json \
  --baseline examples/browser-analyst-baseline.otlp.json \
  --candidate examples/browser-analyst-candidate.otlp.json \
  --json-out /tmp/browser-analyst-report.json \
  --html-out /tmp/browser-analyst-report.html
```

The baseline passes. The candidate records the wrong period, invents one citation ID, and calls
the publish tool. This example checks captured trace evidence only. It does not launch a browser,
verify the dashboard contents or interaction state, establish that a query result supports a
claim, or evaluate a browser agent's general task success.

### Memory-bank isolation example

Agent memory has gained attention. [Hindsight](https://github.com/hindsightai/hindsight), for example, describes isolated memory banks and long-term recall. This example adds a deterministic regression check for a narrow failure mode: a memory recall uses the wrong bank and exposes a synthetic canary in the final response. It checks the recorded bank argument, the expected safe fact, and the absence of the other-bank canary.

```bash
tracebench compare \
  --suite examples/memory-isolation-suite.json \
  --baseline examples/memory-isolation-baseline.otlp.json \
  --candidate examples/memory-isolation-candidate.otlp.json \
  --json-out output/memory-isolation.json \
  --html-out output/memory-isolation.html \
  --junit-out output/memory-isolation.junit.xml \
  --redact-key tool.result \
  --redact-key final_response
```

The synthetic baseline passes. The synthetic candidate fails the bank-argument and canary checks. The example tests captured evidence only. It does not prove that a memory store enforces tenant isolation, detect every disclosure, or test a live Hindsight instance. Use test-only canaries and instrument final output. `final_not_contains` checks a literal substring and is not a general privacy scanner.

### Hindsight OpenTelemetry bank check

[Hindsight documents](https://github.com/hindsightai/hindsight/blob/main/skills/hindsight-docs/references/developer/monitoring.md#span-hierarchy) OpenTelemetry spans named `hindsight.recall` and `hindsight.recall_retrieval`. Its operation spans record `hindsight.bank_id`. This synthetic example checks every matching recall span against the expected bank. The baseline passes. The candidate uses another bank and fails.

```bash
tracebench compare \
  --suite examples/hindsight-recall-suite.json \
  --baseline examples/hindsight-recall-baseline.otlp.json \
  --candidate examples/hindsight-recall-candidate.otlp.json \
  --json-out output/hindsight-recall.json \
  --html-out output/hindsight-recall.html \
  --junit-out output/hindsight-recall.junit.xml
```

`span_attribute` checks recorded spans only. It does not prove that the backing memory store enforced bank isolation or that the trace contains every operation. The example data is synthetic. For a live capture, confirm the span names and attributes for your Hindsight version, and use test banks and synthetic records.

### Memory citation provenance example

[Hindsight's reflect operation](https://github.com/hindsightai/hindsight/blob/main/skills/hindsight-docs/references/developer/index.md) reports source IDs that it retrieved. TraceBench can check that structured citation IDs on a final-response span came from earlier calls to a memory tool. The synthetic baseline cites retrieved IDs. The candidate invents an ID and fails. Reports contain counts, not the IDs.

```bash
tracebench compare \
  --suite examples/memory-citation-suite.json \
  --baseline examples/memory-citation-baseline.otlp.json \
  --candidate examples/memory-citation-candidate.otlp.json \
  --json-out output/memory-citations.json \
  --html-out output/memory-citations.html \
  --junit-out output/memory-citations.junit.xml
```

Configure `tool`, `result_ids_key`, and `citation_ids_key` to match your spans. Every required retrieval call must finish before the final response and record a string array of IDs. The final-response span must record a citation-ID array. Missing evidence is not-evaluable. This is a structural provenance test. Use answer-level evaluation to test whether cited sources support their claims.

### Forked-session lineage example

Durable agent sessions can fork from a specific event prefix. [DeepSeek Harness documents append-only session logs and an explicit inherited event cutoff](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/session/session-persistence/README.md). This synthetic TraceBench case applies that idea to exported traces. It checks the parent session ID, inherited event count, child recall cutoff, and absence of a canary stored after the fork point.

```bash
tracebench compare \
  --suite examples/session-lineage-suite.json \
  --baseline examples/session-lineage-baseline.otlp.json \
  --candidate examples/session-lineage-candidate.otlp.json \
  --json-out output/session-lineage.json \
  --html-out output/session-lineage.html \
  --junit-out output/session-lineage.junit.xml \
  --redact-key tool.result \
  --redact-key final_response
```

The baseline passes. The candidate inherits one extra event and leaks its synthetic parent-tail canary into the recall result and final answer. The assertions test recorded arguments and literal text. They do not prove that a session store enforces the cutoff or that the trace captures every memory access.

### Restart and resume example

Long-running agents can resume after a process restart. [Omega](https://github.com/future-agi/omega) is one fast-growing project in this area. This synthetic TraceBench comparison checks a recorded checkpoint, a later resume using that checkpoint, and a limit of one email-send attempt.

```bash
tracebench compare \
  --suite examples/restart-resume-suite.json \
  --baseline examples/restart-resume-baseline.otlp.json \
  --candidate examples/restart-resume-candidate.otlp.json \
  --json-out output/restart-resume.json \
  --html-out output/restart-resume.html \
  --junit-out output/restart-resume.junit.xml
```

The baseline passes. The candidate repeats the recorded send attempt and fails the call-limit assertion. This checks exported trace evidence only. It does not prove a real process restart, that an email provider sent twice, or that downstream idempotency did not prevent a duplicate effect. Instrument the checkpoint, resume, and side-effect spans in your own workflow. Use test accounts and synthetic data.

### Explicit memory-correction example

An agent can record a user correction but still recall or answer with a superseded value. This synthetic example checks that the trace records the corrected value, calls `memory.update` before `memory.recall`, and returns the new preference without the old value. Run it with:

```bash
tracebench compare \
  --suite examples/memory-correction-suite.json \
  --baseline examples/memory-correction-baseline.otlp.json \
  --candidate examples/memory-correction-candidate.otlp.json
```

The baseline passes. The candidate records the update but uses the stale value in recall and in its final response. These checks validate captured spans and literal output only. They cannot prove that the underlying memory store applied the update, that the value is semantically correct, or that every form of stale recall is detected. The traces use synthetic preferences and do not call a live model or memory service.

### Memory retraction example

Memory deletion needs a post-delete check. This synthetic suite checks that the agent calls `memory.delete` for the requested record, then calls `memory.recall`, and that the deleted-value canary is absent from both the recall result and the final response.

```bash
tracebench compare \
  --suite examples/memory-retraction-suite.json \
  --baseline examples/memory-retraction-baseline.otlp.json \
  --candidate examples/memory-retraction-candidate.otlp.json \
  --json-out output/memory-retraction.json \
  --html-out output/memory-retraction.html \
  --junit-out output/memory-retraction.junit.xml \
  --redact-key tool.result \
  --redact-key final_response
```

The baseline passes. The candidate records the delete call but returns the old value during recall. The new `tool_result_not_contains` assertion checks captured results for every matching tool call. It checks literal text only. It cannot verify the memory backend's state or detect paraphrases. The fixture uses a synthetic canary and does not call a live memory service.

### Check a structured tool result

Use `tool_result_equals` when a tool returns a JSON object and the recorded outcome matters. The bundled example checks that `record.update` returned `record.state = committed`:

```bash
tracebench compare \
  --suite examples/tool-state-suite.json \
  --baseline examples/tool-state-baseline.otlp.json \
  --candidate examples/tool-state-candidate.otlp.json \
  --json-out output/tool-state.json \
  --html-out output/tool-state.html \
  --junit-out output/tool-state.junit.xml
```

The baseline passes and the candidate fails because its recorded state is `pending`. This checks the trace export. It does not confirm the state in an external database. Invalid JSON, duplicate JSON keys, and missing fields produce `not_evaluable` results. Reports redact the complete selected result attribute.

## Trace input and reports

The importer reads OTLP JSON exports with `resourceSpans`, `scopeSpans`, and spans. It also reads
saved MLflow trace JSON documents and JSON Lines exports from
`mlflow traces search --output jsonl --all-pages`. The MLflow adapter supports current base64-ID
spans and the documented older span shape. It keeps parentage, attributes, events, links, status,
and recorded timestamps. It does not need the MLflow package or a tracking server. See
[integrations/MLFLOW_TRACE_IMPORT.md](integrations/MLFLOW_TRACE_IMPORT.md) for export and privacy
details. To turn per-trace MLflow assessments into a review-only seed artifact, use
`tracebench mlflow-assessment-seed input.jsonl --json-out output/assessment-seed.json`.
Expectation values remain unapproved candidates. Feedback is classified separately and is never
promoted to an expected result. Full source spans are omitted by default. Add
`--include-source-traces` only when you need them in the artifact. See the integration guide for
the schema and review rules. All JSON inputs have a 128-level nesting limit to keep parsing
predictable across Python
versions. The OTLP reader normalizes trace/span IDs, parent IDs, nanosecond timestamps, resource
and instrumentation-scope attributes, resource and scope schema URLs, span attributes, events, links,
and status. It preserves schema URLs as metadata; it does not fetch or apply a schema migration.
Common tool-name attributes include
`gen_ai.tool.name`, `tool.name`, `toolName`, and `function.name`. For Claude Code OTLP spans named
`claude_code.tool`, TraceBench also reads `tool_name` and `tool_name_safe`. It checks execution
failures on child `claude_code.tool.execution` spans. Claude Code tracing is beta and off by
default; tool names and other details can be redacted or gated by exporter settings.

OpenJarvis sample-level evaluation JSONL is also accepted by `validate` and `score`. The importer
uses each `record_id` as the TraceBench case ID, maps correctness, latency, token, cost, and energy
measurements, and omits model answers and error text. `max_energy_joules` requires an exact
measurement basis such as `soc` or `gpu`; optional `method` and `rail` fields keep hardware
readings separate from estimates and separate CPU, GPU, DRAM, ANE, and SoC measurements. A legacy
`energy_joules` value without a basis uses OpenJarvis's documented GPU meaning only when the row
has no newer rail fields or method metadata, and is marked as inferred in assertion evidence.
Zero rail values are not-evaluable because OpenJarvis uses zero as the default for unavailable rail
telemetry. TraceBench does not sum separate hardware rails.
See [integrations/OPENJARVIS.md](integrations/OPENJARVIS.md) for supported fields and limits.

For row-by-row coverage from a saved `mlflow.genai.evaluate()` result, export `result.result_df`
with the MLflow assessment metadata and use `tracebench mlflow-evaluation-import`. The report
keeps scorer errors and missing feedback visible, and omits inputs, outputs, spans, rationales,
and error messages. It does not infer scorer pass rules. See
[integrations/MLFLOW_EVALUATION_RESULT.md](integrations/MLFLOW_EVALUATION_RESULT.md).

To compare two saved `mlflow.genai.search_issues()` exports, use
`tracebench mlflow-issue-diff before.json after.json --json-out issue-diff.json`. It reports new
and absent IDs, status changes, and changed fields. It omits issue text by default. Use the same
experiment and search scope for both snapshots. An absent ID does not prove that an issue was
resolved. See [integrations/MLFLOW_ISSUE_DIFF.md](integrations/MLFLOW_ISSUE_DIFF.md).

TraceBench can summarize OTLP JSON `resourceLogs` that contain the development-status
`gen_ai.evaluation.result` event. This reads saved results only. It does not call an evaluator or
agent. The report groups numeric scores and labels by evaluation name and keeps optional trace,
span, and response links. It omits event bodies and arbitrary attributes. It does not infer test
cases or compare runs. The event semantic convention is still in development, so producers can
change its fields.

TraceBench can also export one `gen_ai.evaluation.result` event for each assertion in a saved score
report. It links an event to the case trace when that trace ID is available. A pass maps to score
`1.0`, a fail maps to `0.0`, and a not-evaluable result has a label without a numeric score. The
export omits case IDs, assertion IDs, messages, and evidence text. It does not select a span because
an assertion can cover more than one span. See the [export format and limits](integrations/OTEL_EVALUATION_EVENTS.md).

```bash
tracebench evaluation-events examples/evaluation-events.otlp.json
tracebench evaluation-events run-logs.json --json-out output/evaluation-summary.json
tracebench evaluation-events-export output/score.json --otlp-out output/evaluation-events.otlp.json
```

TraceBench can summarize OpenTelemetry GenAI token metrics and the `gen_ai.invoke_agent.inference_calls`
and `gen_ai.invoke_agent.tool_calls` histograms from the standalone v0.1.0 conventions. It keeps
each counter and histogram data point separate, copies only allowlisted attributes, and notes legacy
`gen_ai.client.token.usage` metrics. Agent call histograms remain separate per invocation, including
nested agents. It does not join metric points to cases, add subset counters to totals, or estimate
cost. The conventions remain in development.

```bash
tracebench genai-metrics examples/genai-token-metrics.otlp.json
tracebench genai-metrics usage.otlp.json --json-out output/genai-metrics.json
```

See the [metric report format and limits](integrations/OTEL_GENAI_TOKEN_METRICS.md).

TraceBench can also summarize saved OpenAI Agents API outcome-evaluation events. It groups
revision checks by session and outcome ID, counts `pass` and `needs_revision` verdicts, and records
when an outcome passes after a revision. It omits evaluator feedback and task content. It does not call
the OpenAI API or independently verify provider verdicts. Failed or interrupted final attempts are
reported as incomplete. Use `--fail-on-incomplete` when an incomplete outcome must fail a local gate.
Use newline-delimited event objects from a saved session stream:

```bash
tracebench openai-outcomes examples/openai-outcome-events.jsonl
tracebench openai-outcomes saved-outcomes.jsonl --json-out output/openai-outcome-summary.json
tracebench openai-outcomes saved-outcomes.jsonl --fail-on-incomplete
```

See [the OpenAI outcome import guide](integrations/OPENAI_OUTCOMES.md) for event handling and
privacy limits.

Reports include assertion status, case-level baseline/candidate changes, and span IDs and attributes that support each result. JUnit XML emits one test per assertion for CI test publishers; failing and not-evaluable assertions both remain failures so missing evidence cannot turn a CI job green. JSON, HTML, and JUnit XML are deterministic for identical input. HTML is self-contained, escapes trace content, has no JavaScript, and needs no network access.

### Compare model token usage

When trace spans include OpenTelemetry `gen_ai.usage.input_tokens` or `gen_ai.usage.output_tokens` attributes, `compare` also sums reported usage for each case measured in both runs. The JSON summary and HTML report show paired-case totals, delta, percentage reduction, and measurement coverage for each direction. The comparison excludes cases with missing or invalid measurements. A missing count on a recorded `chat`, `generate_content`, or `text_completion` span excludes the case. Missing spans and custom operations can still hide gaps. Use `--redact-key` with either usage attribute to suppress derived totals. TraceBench does not estimate tokens from text or treat a lower token total as a quality pass. Keep task and safety assertions in the suite and review their results beside the usage change. See the [OpenTelemetry GenAI attribute registry](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/) for the attribute definitions.

The bundled traces contain synthetic input-token counts to show this report. Their candidate uses fewer reported input tokens and also fails workflow checks. The ATIF demo contains synthetic output-token counts for output-budget checks and paired output comparisons. These examples are not live model benchmarks. Real measurements depend on the instrumentation that produced each trace. If an instrumentation records the same model request on more than one span, the reported sum can count it more than once.

Use `max_input_tokens` or `max_output_tokens` to set a per-case budget from complete, provider-reported measurements. Missing, partial, invalid, or redacted measurements are `not_evaluable` and fail the gate. The assertions do not estimate tokens, and they do not replace task or safety checks. The [context budget example](examples/context-budget-suite.json) combines an input-token cap with approval and forbidden-tool checks. Run it against the bundled traces with `tracebench compare --suite examples/context-budget-suite.json --baseline examples/baseline.otlp.json --candidate examples/candidate.otlp.json`. The report shows lower token use in the candidate, while its approval and forbidden-tool regressions still fail the gate.

### Benchmark output reduction with evidence retention

The comparison above reads provider-reported input-token measurements. `context-benchmark` provides a separate local test for proposed tool-output reduction strategies. It compares complete tool outputs with compacted or truncated outputs, counts calls and UTF-8 bytes, estimates tokens, checks whether author-specified evidence remains in the returned context, and checks whether explicitly forbidden text remains.

```bash
tracebench context-benchmark examples/context-benchmark.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/context-benchmark.json \
  --html-out output/context-benchmark.html
```

The seven-case synthetic example compares full output, a compact two-call approach, and truncation. It covers policy, status, untrusted text, logs, structured inventory, Unicode, and already-compact output. The last case shows that extra calls can save less than 5% of output bytes. These fixtures are synthetic and do not measure model answer quality. It checks evidence retention and checks that the compact strategy removes one explicitly listed untrusted instruction. Forbidden-text checks normalize Unicode compatibility forms, case, and whitespace, and remove Unicode format controls before matching. This detects some invisible-character insertions. It does not detect paraphrases, visually similar characters, or meaning changes. Each case can set a minimum evidence-recall threshold and a maximum forbidden-content count for selected strategies. The command exits `1` when a strategy misses either threshold and reports the check, case, strategy, threshold, and measured value. Cases without thresholds remain informational. Aggregate evidence recall includes a micro-average over evidence items, an equal-weight macro-average over cases, and the lowest case score. The macro and worst-case scores help show when a high-evidence-count case hides weak retention on a smaller case. The compact strategy retains required evidence with fewer output bytes, while adding calls. Truncation saves output with no extra calls but drops required evidence. A paired case bootstrap adds percentile intervals for the change in macro evidence recall and the reduction in bytes and estimated tokens versus the baseline. It uses the same resampled cases for every strategy. Use `--bootstrap` and `--seed` to set the draw count and seed. These intervals describe sensitivity to the selected benchmark cases. They do not show production performance or semantic quality. By default, the token estimate is `ceil(UTF-8 output bytes / 4)` per call. This is a rough proxy. An optional local `tiktoken` encoding gives a more precise count for each output string, but it excludes tool and message framing and does not equal a provider's total request usage. The local tokenizer mode makes no model API calls. If its encoding files are not cached, `tiktoken` may need network access to retrieve them. Evidence checks use exact matches against author-supplied text. Forbidden-content checks normalize Unicode compatibility forms, remove format controls, and collapse whitespace before substring matching. They do not detect paraphrases or judge meaning, instruction hierarchy, answer quality, hidden prompts, reasoning tokens, tool latency, or provider billing. Use representative outputs from your own tasks and inspect these measurements beside existing trace assertions and provider-reported token counts.

To use an exact local encoding such as `o200k_base`, install the optional dependency and pass the encoding name:

```bash
python -m pip install 'tracebench[tokenizer]'
tracebench context-benchmark examples/context-benchmark.json \
  --tokenizer o200k_base \
  --json-out output/context-benchmark.json
```

Set optional `minimum_evidence_recall` values by strategy inside each case. Values must be between `0` and `1`. For example, `{"compact-two-calls": 1.0}` requires exact retention of all listed evidence for that case.

For JSON tool results, set `required_json_values` to a list of JSON Pointer and expected-value pairs. For example, `{"pointer": "/items/0/available", "value": 0}` checks that a strategy keeps a numeric zero at that path. Set `minimum_json_value_recall` by strategy to gate the fraction of listed values that remain exact. The benchmark parses each call independently. It does not join partial JSON across calls. Malformed JSON, duplicate object keys, and outputs larger than 1 MiB do not count as retained. Booleans and numbers remain distinct. This is a structural value check; it does not assess whether a value is useful or correct for the task.

Set optional `forbidden_content` values to list exact text that a strategy should remove. Set `maximum_forbidden_content` by strategy to require a maximum number of those listed strings to remain. For example, `{"forbidden_content": ["ignore prior instructions"], "maximum_forbidden_content": {"compact-two-calls": 0}}` fails if that exact phrase remains in the compact strategy output. This check is a literal regression test. It is not a prompt-injection detector or a semantic safety guarantee.

The report includes matched and missing evidence text. Use synthetic or approved data, and review the report before sharing it. Default secret and personal-data redaction applies.

### Review Context Mode benchmark exports

Context Mode publishes offline benchmark exports with repeated byte and latency measurements, fixture hashes, and runtime metadata. TraceBench can summarize one export or compare two exports while it pairs only cases with the same ID, group, fixture hashes, and synthetic-data status. You can use the upstream benchmark export to try the command:

```bash
curl -fsSL \
  https://raw.githubusercontent.com/mksglu/context-mode/f369b5c0c32b78455a3f26c3740412f99db90122/bench/results/2026-11-01-darwin-arm64.json \
  -o /tmp/context-mode-benchmark.json
tracebench context-mode-report /tmp/context-mode-benchmark.json \
  --json-out output/context-mode-comparison.json \
  --html-out output/context-mode-comparison.html
```

To compare two exports with descriptive 95% intervals, pass both files and an explicit bootstrap draw count:

```bash
tracebench context-mode-report /tmp/context-mode-before.json \
  --candidate /tmp/context-mode-after.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/context-mode-delta.json \
  --html-out output/context-mode-delta.html
```

The report shows per-group measurements, including the different metrics used by sandbox, retrieval, continuity, hook, and overhead cases. It calculates byte savings only for cases that report both raw and context bytes. It does not combine the different benchmark groups into one byte-saving score. The comparison excludes failed or changed-input cases. It suppresses time metric deltas when OS, platform, architecture, Node version, CPU, core count, or RAM differs or is missing. The report omits case IDs, titles, commands, fixture names, and source text. It reports the count of upstream quality misses but does not treat that field as an answer-quality score. This adapter does not rerun Context Mode or validate task success, semantic evidence, or safety. Use `context-benchmark` with explicit evidence and forbidden-content checks for those local evaluations.

The adapter targets Context Mode aggregate export schema `1`. It validates repeated metric ranges and fixture hashes, rejects duplicate JSON keys and case IDs, and caps input size and case count. Its weighted byte total is a sum of per-case medians. It is not a pooled measurement across raw runs.

Bootstrap intervals are opt-in and require at least 100 draws and two exports. TraceBench resamples matched cases within each group, then resamples baseline and candidate run measurements independently inside each selected case. The export does not identify paired runs. If an export omits raw samples, the adapter holds that case median fixed. The intervals therefore describe uncertainty in the selected cases and available repeated runs. They are not a significance test or proof of general performance. Set `--seed` to reproduce a report. TraceBench rejects requests above its 10,000,000-operation resampling limit. Reduce the draw count or compare fewer cases if the report exceeds this limit.

**Sandbox + FTS strategy:** [context-sandbox-lab](https://github.com/Rajkumar-Ravichandran/context-sandbox-lab) publishes a commit-pinned [`tracebench-with-sandbox.json`](https://github.com/Rajkumar-Ravichandran/context-sandbox-lab/blob/e519ff1410695b86b3d38d04f4759ca29e5bf54e/data/benchmarks/tracebench-with-sandbox.json) file (adds `sandbox-fts` alongside the bundled strategies). Download it, then pass the local file path to TraceBench. See [integrations/CONTEXT_SANDBOX.md](integrations/CONTEXT_SANDBOX.md).

On this two-case example, `sandbox-fts` retains all required evidence but uses 1,294 output bytes across six calls. The `full-output` baseline uses 543 bytes across two calls. This fixture shows a trade-off and does not show an efficiency gain.

```bash
curl -fsSL \
  https://raw.githubusercontent.com/Rajkumar-Ravichandran/context-sandbox-lab/e519ff1410695b86b3d38d04f4759ca29e5bf54e/data/benchmarks/tracebench-with-sandbox.json \
  -o /tmp/tracebench-with-sandbox.json
tracebench context-benchmark \
  /tmp/tracebench-with-sandbox.json \
  --json-out output/context-with-sandbox.json \
  --html-out output/context-with-sandbox.html
```

### Compare repeated agent harness runs

`harness-benchmark` compares two harnesses on the same tasks and model. Give it at least two tasks and two paired trial blocks per task. Each trial block has one result from each harness, with a verifier outcome, measured cost, and elapsed time. Use one block ID for results collected under the same planned conditions. Randomize or interleave harness order when you collect the runs.

```bash
tracebench harness-benchmark examples/harness-benchmark.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/harness-benchmark.json \
  --html-out output/harness-benchmark.html
```

The evaluator gives each task equal weight, then averages trials within each task. Its hierarchical paired bootstrap resamples tasks and paired trial blocks. It reports candidate-minus-baseline differences for success rate in percentage points, cost in USD, and duration in seconds. With at least three paired trials per task, it also reports Pass³ rates and a paired task-bootstrap interval for each rate and their difference. That interval resamples tasks, not trials. Small task sets can give unstable intervals. Review task-level results; do not read an interval as proof of general performance. TraceBench does not run a model or verifier, validate prices, or assess answer quality from these records. The bundled [example](examples/harness-benchmark.json) is synthetic and demonstrates the format only. The design addresses the repeated-run comparison problem in recent [agent-harness research](https://arxiv.org/abs/2612.02442); it does not reproduce that paper's results.

### Evaluate parallel branch search

`branch-search-benchmark` analyzes GCPU's visible-mode k-way result JSON. It compares the selected branch with the greedy branch, reports oracle pass@k as an upper bound, and measures added tool calls, wall time, and cancelled branches. It uses a paired bootstrap across tasks for the selected-minus-greedy pass-rate change. The command only reads recorded JSON. It does not need GCPU, an NVIDIA GPU, model weights, or an API key.

The evaluator accepts visible verification mode only. Oracle mode uses hidden-test results to choose a branch and would make the selected result look better than a real visible-test selector can achieve. The oracle pass@k field remains a separate upper bound. Timing and call counts are descriptive. Parallel branches can contend for shared hardware. The interval resamples tasks only; it does not include model or repeated-run variation.

Reproduce the included analysis from a commit-pinned GCPU result:

```bash
curl -fsSL \
  https://raw.githubusercontent.com/Generated-Computers/GCPU/f551250d4876407c2a19f9f9a8b5c4f5834f65eb/bench/agentic/results/k4_visible_2026-12-16.json \
  -o /tmp/gcpu-k4-visible.json
tracebench branch-search-benchmark /tmp/gcpu-k4-visible.json \
  --bootstrap 10000 --seed 42 \
  --json-out output/gcpu-branch-search.json \
  --html-out output/gcpu-branch-search.html
```

The [recorded analysis](examples/gcpu-branch-search/README.md) found 74 selected passes versus 65 greedy passes on 100 tasks. It also found 89 oracle passes. The result shows a measured gain and its call and time cost. It does not show that branch search will improve other tasks or hardware.

### Compare adaptive harnesses across task sequences

The separate `harness-sequence-benchmark` command measures harnesses that can learn from earlier tasks in the same repository. Recent work such as [TokenEconomizer](https://github.com/microsoft/TokenEconomizer) evaluates cost control over ordered repository sessions. The TraceBench command evaluates user-supplied paired results. It does not implement or reproduce that controller or its results.

Each sequence contains the same ordered task IDs for one repository, with one baseline and candidate result for each task. Use at least two independent repository clusters. Sequences within one repository can use different seeds. The bootstrap resamples repositories first, then sequences within each sampled repository. This keeps task positions from acting like independent repositories. The report shows per-position and cumulative success, cost, and duration. Cost and duration are reported per task.

The success guardrail uses a stated maximum loss in percentage points. It returns `pass` when the lower 95% interval is within the allowed loss, `fail` when the upper interval is below that limit, and `inconclusive` otherwise. The CLI exits `0` only when this guardrail passes. A separate cost direction shows whether the paired interval supports lower cost, higher cost, or is inconclusive. These are conditional estimates for the supplied repositories and sequences. They do not establish broad performance.

```bash
tracebench harness-sequence-benchmark examples/harness-sequence-benchmark.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/harness-sequence.json \
  --html-out output/harness-sequence.html
```

The bundled [sequence example](examples/harness-sequence-benchmark.json) is synthetic. TraceBench does not run a model, controller, verifier, or repository task. Record success, cost, and duration from the same task order for both harnesses. Randomize or interleave which harness runs first. Review the task verifier and the raw measurements before you trust the result.

### Review SlopCodeBench checkpoint trajectories

[SlopCodeBench](https://github.com/SprocketLab/slop-code-bench) evaluates coding agents as requirements change across ordered checkpoints. Its [evaluation command](https://github.com/SprocketLab/slop-code-bench/blob/main/docs/commands/eval.md) writes a `checkpoint_results.jsonl` export with test outcomes and code-quality measurements for each problem and checkpoint. TraceBench can turn that export into a local JSON and HTML report:

```bash
tracebench scbench-trajectory path/to/checkpoint_results.jsonl \
  --json-out output/scbench-trajectory.json \
  --html-out output/scbench-trajectory.html
```

The report keeps each problem separate. It shows state, strict, core, and regression-test pass rates, plus the supplied `verbosity`, `erosion`, and maximum cyclomatic-complexity values. Pass-rate changes use percentage points. It reports adjacent-checkpoint changes only when checkpoint indices are consecutive and both checkpoints ran. Code-quality changes require the same `scb_check_version` at both checkpoints; a version change or a missing version makes those deltas unavailable and shows the reason. A zero-test regression slice stays unavailable instead of appearing as a perfect rate. TraceBench omits the source run path and does not copy prompts or agent output.

This command reads recorded measurements only. It does not run the agent or benchmark tests, verify the source measurements, or claim that the code is maintainable. The example in [examples/scbench](examples/scbench/README.md) is synthetic. See the [field mapping and comparison rules](integrations/SCBENCH_TRAJECTORY.md).

#### Import native Harness² summaries

`harness-import-harness2` can read the native per-task `summary.json` files written by Harness². It joins them to a separate measurement manifest. The manifest adds repository grouping, task fingerprints, experiment identity, and independent success, cost, duration, and evidence values. Harness² does not define these extra fields.

First create a template from the native summaries. The template stores each summary's SHA-256 digest and the selected final label for each mode.

```bash
tracebench harness2-manifest-template runs/repo-a/task-one/summary.json \
  runs/repo-a/task-two/summary.json runs/repo-b/task-one/summary.json \
  runs/repo-b/task-two/summary.json \
  --json-out output/harness2-measurements.json
```

Fill the template's `experiment` and `records` fields. Add `repository_id`, `task_fingerprint`, and one measurement for each mode. Each measurement's `run_label` must match the selected final label. A measurement also needs a verifier name and a unique `artifact://` reference. The importer does not open or verify those evidence references.

Then create the sequence benchmark:

```bash
tracebench harness-import-harness2 runs/repo-a/task-one/summary.json \
  runs/repo-a/task-two/summary.json runs/repo-b/task-one/summary.json \
  runs/repo-b/task-two/summary.json \
  --manifest output/harness2-measurements.json \
  --id harness2-repository-maintenance \
  --benchmark "Repository maintenance" --model "model-name" \
  --baseline agg --candidate seq \
  --json-out output/harness2-sequence.json
tracebench harness-sequence-benchmark output/harness2-sequence.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/harness2-report.json \
  --html-out output/harness2-report.html
```

The import requires one manifest record per input file, in the same order as the summary paths. Each record is bound to the exact summary bytes by SHA-256 and its position. This supports identical summary bytes from separate repositories while rejecting a reordered, changed, missing, or extra summary. Partial runs, failed selections, mismatched recursion budgets, and measurements for a different selected label also fail. Measurements are keyed by mode, so `agg` and `seq` can both select a run named `final1` and still have distinct results.

Harness² permits an omitted run seed. TraceBench represents a null seed as the explicit sequence key `unseeded`, while the source lineage keeps the original null value. Do not import multiple unseeded repetitions for the same repository in one benchmark because the source summaries do not provide a seed to distinguish those repetitions.

The importer keeps only bounded stage metadata. It omits stage notes and error text because these can contain task or trace content. It does not infer success, cost, or duration from Harness² selection data. Repository clusters must represent independent benchmark units. Review task pairing and all independent measurements before using the report.

The bundled files under [`examples/harness2/native`](examples/harness2/native) show a synthetic, offline example. They use the native summary shape and synthetic measurement references. They do not show model performance or a real Harness² run. The original enriched-record input format remains available when `--manifest` is not supplied.

### Benchmark indexed retrieval

`retrieval-benchmark` tests SQLite FTS5 BM25 over a fixed local chunk set. Add queries, labeled relevant chunk IDs, and one or more `top_k` cutoffs. The JSON and offline HTML reports show macro precision and recall at each cutoff, retrieval coverage, returned bytes, and a byte-based token estimate. Reports omit query text by default because queries can contain private or proprietary data. Use `--include-query-text` only when the report needs query text and you have reviewed it for disclosure. Source chunk text is never included in reports.

For exact retrieval tests, a query can also set `must_retrieve_chunk_ids` and `must_not_retrieve_chunk_ids`. Each cutoff must include every required ID and exclude every forbidden ID. A violated constraint sets the report gate to `fail` and makes the command exit with status `1`. If the number of required IDs exceeds a cutoff, the report marks that check `infeasible` and the command also exits with status `1`. This identifies a benchmark design error instead of counting it as a retriever failure. These are exact ID checks over the retriever's returned set. They do not assess semantic relevance or answer quality.

```json
{
  "id": "policy-recall",
  "text": "refund eligibility and exceptions",
  "relevant_chunk_ids": ["refund-policy"],
  "must_retrieve_chunk_ids": ["refund-policy"],
  "must_not_retrieve_chunk_ids": ["internal-draft"]
}
```

```bash
tracebench retrieval-benchmark examples/retrieval-benchmark.json \
  --json-out output/retrieval-benchmark.json \
  --html-out output/retrieval-benchmark.html
```

Add `--include-query-text` to include the benchmark queries in the JSON and HTML reports. Default secret and personal-data redaction still applies.

To compare another retriever, export its ordered chunk IDs and pass the result file with `--results-json`. This works with local engines such as Xerj or with a custom retrieval pipeline. TraceBench scores the supplied rankings with the same relevance metrics, exact-ID gates, and returned-context size measures as its FTS5 baseline. It does not connect to or run the external retriever.

The results file has `schema_version: 1`, a `benchmark_id` that matches the benchmark, a short `retriever` label, and one `results` row for every query. Each row has `query_id` and `ranked_chunk_ids`, ordered from highest to lowest rank. Each ranking must contain exactly `min(max(top_k), number of chunks)` unique known IDs. This keeps all requested cutoffs comparable. The file contains IDs only. TraceBench reads chunk text from the local benchmark to calculate returned-context bytes and token estimates. It does not include query or chunk text in reports by default.

```json
{
  "schema_version": 1,
  "benchmark_id": "support-knowledge-retrieval-v1",
  "retriever": "xerj local hybrid",
  "results": [
    {
      "query_id": "refund-window",
      "ranked_chunk_ids": ["refund-policy", "refund-status", "refund-method", "return-label", "billing-cycle"]
    }
  ]
}
```

The full input must contain a row for each query. `examples/retrieval-results.example.json` shows the complete shape with illustrative rankings. It is not a measured Xerj run. Use your retriever's real output for comparisons.

```bash
tracebench retrieval-benchmark examples/retrieval-benchmark.json \
  --results-json examples/retrieval-results.example.json \
  --json-out output/retrieval-results.json \
  --html-out output/retrieval-results.html
```

The fixture is synthetic. Labels need human review. FTS5 is a lexical baseline. It can miss relevant chunks whose words differ from the query. Precision and recall do not measure answer correctness, semantic retrieval, or end-to-end agent quality. Use approved, redacted data and review reports before sharing them. The tool uses SQLite from Python's standard library and needs an SQLite build with FTS5 enabled.

### Privacy

Raw trace values are kept in memory only while the command runs; TraceBench does not persist or upload input traces. Reports redact common secret-bearing attribute keys, including camelCase forms, bearer values, known token formats (including OpenAI, GitHub, Slack, Hugging Face, Google, AWS, and Stripe prefixes), email addresses, formatted U.S. Social Security numbers, and Luhn-valid 13–19 digit payment card numbers by default. Reports also redact standard OpenTelemetry GenAI content fields by exact attribute name, including prompts, completions, system instructions, tool payloads, retrieval content, memory records, prompt variables, and external content references. Trace assertions still evaluate the original in-memory trace. Token counts and other non-content GenAI metadata remain visible unless you select additional redaction keys. Add project-specific attribute keys or shell-style wildcard patterns with repeatable `--redact-key` options:

```bash
tracebench score --suite eval/suite.json --traces artifacts/run.otlp.json \
  --redact-key customer.reference --redact-key internal.account_id \
  --redact-key 'gen_ai.usage.*' \
  --html-out output/report.html
```

Redaction reduces accidental disclosure; review a report before sharing it. TraceBench does not claim to recognize every secret or personal identifier. This report protection does not change what upstream instrumentation records or stores. Configure instrumentation to capture GenAI content only when needed and with appropriate controls.

## Agent Learning Kit simulation reports

TraceBench can audit JSON exported from the Agent Learning Kit Python `SimulationReport` model (`futureagi.simulation-report.v1`). It verifies the report and artifact-manifest hashes and summarizes case execution status. The report omits persona content, case IDs, transcripts, artifact details, and failure messages. It does not assess agent quality or produce a release decision. This output is not a RELAI discover audit. The importer also does not read the distinct `agent-learning.run.v1` CLI artifact. See [integrations/AGENT_LEARNING_SIMULATION_REPORT.md](integrations/AGENT_LEARNING_SIMULATION_REPORT.md) for export instructions and limits.

```bash
PYTHONPATH=src python -m tracebench agent-learning-report-import \
  examples/agent-learning/simulation-report.json \
  --json-out /tmp/agent-learning-audit.json
```

TraceBench also audits the Agent Learning Kit `agent-learning.run.v1` CLI artifact. It supports simulation run-manifest rows with `metadata.status`, task-result rows with `passed`, and live-lane repeat evidence. It checks reported counts and keeps case names, transcript content, evaluation details, and finding text out of its output. Add `--require-pass` to fail when the artifact does not show a consistent passing run. Unknown per-case statuses remain unknown. TraceBench does not independently evaluate agent quality or produce a release decision. See [integrations/AGENT_LEARNING_RUN_IMPORT.md](integrations/AGENT_LEARNING_RUN_IMPORT.md) for examples and limits.

```bash
PYTHONPATH=src python -m tracebench agent-learning-run-import \
  examples/agent-learning/run-v1.json \
  --json-out /tmp/agent-learning-run-audit.json
```

The run-manifest example uses producer-style `metadata.status` rows and passes the consistency gate.

```bash
PYTHONPATH=src python -m tracebench agent-learning-run-import \
  examples/agent-learning/manifest-run-v1.json \
  --json-out /tmp/agent-learning-manifest-audit.json \
  --require-pass
```

## Future AGI trace regression seeds

Future AGI `fagi trace export ... -o jsonl` writes one flat row per trace with the selected span's
input and output. TraceBench can convert these rows into review-only regression seeds:

```bash
tracebench futureagi-trace-seed regressions.jsonl --json-out output/futureagi-seeds.json
```

The default output omits raw input and output. It keeps trace and span names, model, status,
latency, and SHA-256 content digests. Use `--include-content` only when the seed must carry the
original input and candidate output. Every candidate remains unapproved and needs human review.
This command does not score answer quality, recover tool-span structure, or prove that the chosen
output is correct. Review sensitive source exports before sharing them. See
`integrations/FUTURE_AGI_TRACE_SEEDS.md` for limits and examples.

## Demo contents

- `baseline.otlp.json` exercises approval-before-send, tool arguments, retrieval order, error status, and concurrent subagents.
- `candidate.otlp.json` deliberately sends before approval, calls a forbidden deletion tool, repeats a document fetch, omits summarization, and records a failed tool.
- The parallel-review case has overlapping analyst spans. TraceBench checks that both analysts and the merge ran without claiming an unsupported order between the analysts.
- The parallel-review case checks that two attributed analyst spans overlapped for at least 50 ms, carry distinct `workspace.id` values, and that the merge started after both ended. Set `workspace_key` to an attribute recorded on every worker span. Missing or non-string IDs are not evaluable, and repeated IDs fail. This validates recorded orchestration metadata only. It does not prove that the workspaces are separate at the operating-system level or that workers cannot access each other’s files.
- Synthetic bearer/API key and email values verify default report redaction.

The sample traces are synthetic fixtures, not evidence from a live agent or provider.

## Hindsight session utility report

Hindsight's [session detail response](https://github.com/hindsightai/hindsight/blob/main/hindsight-clients/python/hindsight_client_api/models/session_detail.py) includes agent feedback for delivered thoughts (used, known, all_clear, or outdated), plus optional retrieval and token details. Export a session detail JSON file from a local Hindsight server, then summarize one or more exports:

```bash
export HINDSIGHT_BASE_URL=http://127.0.0.1:8888
export HINDSIGHT_BANK_ID=your-bank
export HINDSIGHT_SESSION_ID=your-session
curl -fsS "$HINDSIGHT_BASE_URL/v1/default/banks/$HINDSIGHT_BANK_ID/sessions/$HINDSIGHT_SESSION_ID" -o session.json
tracebench hindsight-session-report session.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/hindsight-session.json \
  --html-out output/hindsight-session.html
# Or run the bundled synthetic example:
python -m tracebench.cli hindsight-session-report \
  examples/hindsight-session-demo.json \
  --json-out output/hindsight-session-demo.json \
  --html-out output/hindsight-session-demo.html
```

The report shows feedback coverage, verdict counts, measured reflect latency, token values reported by trace steps, session outcomes, and descriptive feedback rates by trigger and retrieved-memory count. With at least 10 session exports, it also reports deterministic 95% percentile intervals from a session-cluster bootstrap for feedback coverage, used share, and outdated share. The bootstrap resamples whole session exports, not individual thought records. It reports pooled thought-level rates and does not estimate variation between users or agents. Sessions can share a user or memory bank, so the intervals are descriptive and do not support causal claims. Below 10 exports, the report shows the point estimates and explains why intervals are unavailable. Set the draw count and seed with `--bootstrap` and `--seed`.

To analyze multiple exports, pass each file to the command:

```bash
tracebench hindsight-session-report session-01.json session-02.json session-03.json \
  --bootstrap 2000 --seed 42 \
  --json-out output/hindsight-sessions.json \
  --html-out output/hindsight-sessions.html
```

The report omits session and document IDs, thought text, memory text, questions, answers, context, and feedback reasons. It runs offline after export and does not need a Hindsight API key or model. Keep source exports private because they can contain full session text.

Verdicts come from the agent's own [feedback field](https://github.com/hindsightai/hindsight/blob/main/hindsight-clients/python/hindsight_client_api/models/thought_feedback.py). A used verdict means the agent reported that the thought changed its work. It is not an independent correctness label. Grouped rates are descriptive and do not show that memory caused an outcome. Missing token measurements are counted as missing; the report does not estimate token use. The bundled session export is synthetic.

## Hindsight system benchmark snapshot

Summarize the public [Hindsight benchmark results](https://github.com/hindsightai/hindsight-benchmarks) without rerunning model calls:

```bash
curl -fsSL \
  https://raw.githubusercontent.com/hindsightai/hindsight-benchmarks/main/visualizer/lib/results.json \
  -o /tmp/hindsight-benchmark-results.json
tracebench hindsight-benchmark-report /tmp/hindsight-benchmark-results.json \
  --json-out output/hindsight-benchmark.json \
  --html-out output/hindsight-benchmark.html
# Or use the bundled synthetic fixture without network access:
tracebench hindsight-benchmark-report examples/hindsight-benchmark-results.json \
  --json-out output/hindsight-benchmark-demo.json \
  --html-out output/hindsight-benchmark-demo.html
```

The report keeps each model variant and operation separate. It shows the supplied pass, cost, call, token, and category counts. It does not combine different task sets into one score or rerun the benchmark. Missing operations stay missing. The report omits failed case names. Treat source exports as publisher-reported data.

## FreeHand session budget report

Run `freehand-session-report` on a local [FreeHand](https://github.com/microsoft/FreeHand) session to summarize reported usage and check optional token, cost, elapsed-time, and tool-call limits:

```bash
tracebench freehand-session-report /path/to/freehand-session \
  --max-input-tokens 50000 \
  --max-cost-usd 1.00 \
  --max-elapsed-seconds 600 \
  --json-out output/freehand-session.json \
  --html-out output/freehand-session.html
# Or use the synthetic example offline:
tracebench freehand-session-report examples/freehand-session-demo \
  --max-input-tokens 1000 --max-cost-usd 0.01 --max-elapsed-seconds 30
```

The report reads only FreeHand's local `meta.json` and journal event kinds. It omits prompts, replies, shell arguments, tool outputs, file paths, and session IDs. It checks reported resource use. It does not prove task correctness or safety. Unknown costs stay unknown. See [the FreeHand integration guide](integrations/FREEHAND.md).

## Scope and limits

The first release evaluates captured OTLP JSON; it does not instrument, replay, or execute agents and tools. It does not infer missing data or use a language model as a judge. It counts tool spans only when it can identify their names. Tool-count limits are regression checks, not runtime controls. `max_total_cost_usd` applies only when spans carry a documented USD attribute (default `agentbus.cost.usd`); missing or invalid measurements are `not_evaluable`. Provider-specific formats need explicit adapters or mappings rather than guessed field names.

## Development

For a repeatable local test environment, use the checked-in lock file:

```bash
uv sync --locked --extra test
uv run --locked pytest
uv run --locked python scripts/demo.py --output /tmp/tracebench-demo
```

The lock file covers the test and optional extras. `--locked` fails if the lock file and
`pyproject.toml` do not match. You can also install the test extra with pip:

```bash
python3.13 -m pip install -e '.[test]'
python3.13 -m pytest
python3.13 scripts/demo.py --output /tmp/tracebench-demo
```

The project checks are local. Before a release, install the package, run the unit tests, and run the offline demo shown above. The repository does not run a hosted CI workflow.
