# TraceBench

TraceBench turns saved OpenTelemetry (OTLP JSON) agent traces into deterministic regression checks. It runs locally, needs no API key, does not call an agent, and does not send traces anywhere.

Its focus is **trace evidence**: compare the tool actions and recorded outcomes from two workflow versions, catch safety or orchestration regressions, and show the exact spans behind each result. It complements framework-specific evaluators by operating on exported traces rather than requiring a particular agent runtime.

### Related repos

Part of a broader agent-evaluation portfolio on disk under `Documents/GitHub/`:

- **[agent-evals-lab](../agent-evals-lab)** — twelve-stage curriculum harness (judges, mocks, memory, FinOps, teardown); links here for **trajectory + CI regression** stages.
- **[rag-eval-bench](../ds-breadth-portfolio-0.1.0/rag-eval-bench)** — golden RAG eval (recall@k, citations) for **dataset + baseline** stage.

See [agent-evals-lab/PORTFOLIO.md](../agent-evals-lab/PORTFOLIO.md) for the full cross-link map.

## Quick start

Requires Python 3.13 or newer. The project is validated locally on Python 3.13 and 3.15.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .

tracebench validate examples/baseline.otlp.json
tracebench validate-suite examples/suite.json
tracebench score \
  --suite examples/suite.json \
  --traces examples/baseline.otlp.json \
  --json-out output/baseline.json \
  --html-out output/baseline.html \
  --junit-out output/baseline.junit.xml
python scripts/demo.py --output output
```

The bundled baseline passes all 13 checks. The demo compares it with a deliberately regressed candidate, identifies three failing workflow cases (approval bypass, missing summarization, and a failed tool), and writes redacted JSON, standalone HTML, and JUnit XML reports. The demo exits successfully only when it catches the expected regressions.

To use the comparison as a CI gate on your own captured exports:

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

## What it checks

An evaluation suite is a versioned JSON file. Each case ID must match a trace attribute named `tracebench.case_id` or `test.case_id`. Each case contains deterministic assertions:

| Assertion | What it proves |
| --- | --- |
| `required_tool` | A named tool span occurred. |
| `forbidden_tool` | A named tool span did not occur. |
| `tool_argument` | Every invocation of a named tool records the expected argument value. A conflicting invocation fails; missing argument evidence is not-evaluable. Dotted paths can address OTLP key-value-list attributes. |
| `ordered_tools` | Named tool spans occurred in a strict, non-overlapping order. Overlapping spans are not-evaluable rather than arbitrarily ordered. |
| `approval_before_tool` | A recorded approval completed before **every** protected tool call. |
| `no_tool_errors` | No identified tool span has OTLP error status. |
| `no_orphan_spans` | Every non-root span's parent ID resolves in the same trace. |
| `final_contains` | The final response span includes required text. |
| `max_latency_ms` | The elapsed trace duration is within a specified bound. |

See [examples/suite.json](examples/suite.json) for a complete suite. Missing evidence is reported as `not_evaluable` and fails the gate by default; it is never silently counted as a pass. A missing required action is a failure. The importer reports partial parent topology so reviewers can see orphan spans without discarding otherwise useful trace evidence.

## Trace input and reports

The importer reads OTLP JSON exports with `resourceSpans`, `scopeSpans`, and spans. It normalizes trace/span IDs, parent IDs, nanosecond timestamps, resource and instrumentation-scope attributes, span attributes, events, links, and status. Common tool-name attributes include `gen_ai.tool.name`, `tool.name`, `toolName`, and `function.name`.

Reports include assertion status, case-level baseline/candidate changes, and span IDs and attributes that support each result. JUnit XML emits one test per assertion for CI test publishers; failing and not-evaluable assertions both remain failures so missing evidence cannot turn a CI job green. JSON, HTML, and JUnit XML are deterministic for identical input. HTML is self-contained, escapes trace content, has no JavaScript, and needs no network access.

### Privacy

Raw trace values are kept in memory only while the command runs; TraceBench does not persist or upload input traces. Reports redact common secret-bearing attribute keys in snake_case, dotted, kebab-case, and camelCase forms (for example, `userEmail` and `accessToken`), plus bearer/API key strings and email addresses by default. Add project-specific attribute keys with repeatable `--redact-key` options:

```bash
tracebench score --suite eval/suite.json --traces artifacts/run.otlp.json \
  --redact-key customer.reference --redact-key internal.account_id \
  --html-out output/report.html
```

Redaction reduces accidental disclosure; review a report before sharing it. TraceBench does not claim to recognize every secret or personal identifier.

## Demo contents

- `baseline.otlp.json` exercises approval-before-send, tool arguments, retrieval order, error status, and concurrent subagents.
- `candidate.otlp.json` deliberately sends before approval, calls a forbidden deletion tool, omits summarization, and records a failed tool.
- The parallel-review case has overlapping analyst spans. TraceBench checks that both analysts and the merge ran without claiming an unsupported order between the analysts.
- Synthetic bearer/API key and email values verify default report redaction.

The sample traces are synthetic fixtures, not evidence from a live agent or provider.

## Scope and limits

The first release evaluates captured OTLP JSON; it does not instrument, replay, or execute agents and tools. It does not infer missing data or use a language model as a judge. Cost assertions are intentionally absent: a cost check should be added only when a source runtime provides a documented, interpretable cost attribute. Provider-specific formats need explicit adapters or mappings rather than guessed field names.

## Development

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python scripts/demo.py --output /tmp/tracebench-demo
```

Run the test suite and offline demo locally:

```bash
python -m unittest discover -s tests -v
python scripts/demo.py --output /tmp/tracebench-demo
```
