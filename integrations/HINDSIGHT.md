# Hindsight memory and benchmark exports

[hindsightai/hindsight](https://github.com/hindsightai/hindsight) is an open-source agent memory system. It exposes recall operations, documents OpenTelemetry spans (`hindsight.recall`, `hindsight.bank_id`), and provides session feedback exports. Its benchmark project publishes operation-level results for model and decision-model variants.

## Portfolio twist: deterministic recall regression without the server in CI

TraceBench does **not** run Hindsight or call a model provider. It ships **synthetic OTLP**, **session detail JSON**, and **benchmark-results JSON** fixtures for deterministic offline checks.

### Bank isolation (OTLP)

Wrong-bank recall leaks a synthetic canary into the final answer. Compare baseline vs candidate traces:

```bash
tracebench evaluate \
  --suite examples/hindsight-recall-suite.json \
  --baseline examples/hindsight-recall-baseline.otlp.json \
  --candidate examples/hindsight-recall-candidate.otlp.json
```

Checks: recall span `hindsight.bank_id`, expected safe fact present, foreign-bank canary absent.

### Citation IDs from retrieval (OTLP)

Suite cases can require that structured citation IDs on the response trace back to IDs returned by an earlier memory tool call (invented IDs fail).

### Session feedback aggregates (offline export)

Summarize one or more Hindsight `session detail` JSON exports (feedback is **agent-reported**, not an independent correctness label):

```bash
tracebench hindsight-session-report examples/hindsight-session-demo.json \
  --json-out /tmp/hindsight-session.json
```

Reports group verdict rates and count missing token fields; they do not claim memory caused an outcome.

### Published system benchmark results

Read the public Hindsight benchmark snapshot and write a local JSON or HTML report:

```bash
curl -fsSL \
  https://raw.githubusercontent.com/hindsightai/hindsight-benchmarks/main/visualizer/lib/results.json \
  -o /tmp/hindsight-benchmark-results.json
tracebench hindsight-benchmark-report /tmp/hindsight-benchmark-results.json \
  --json-out output/hindsight-benchmark.json \
  --html-out output/hindsight-benchmark.html
```

The report keeps model variants and operations separate. It shows the reported pass count, cost, call count, token counts, and category totals. Missing operations remain missing. The report does not combine unlike task sets into one score or reproduce the model runs. It omits failed case names. Cost and token values remain publisher-reported values.

For deterministic offline checks, use the synthetic snapshot:

```bash
tracebench hindsight-benchmark-report examples/hindsight-benchmark-results.json \
  --json-out output/hindsight-benchmark-demo.json \
  --html-out output/hindsight-benchmark-demo.html
```

| Hindsight | TraceBench |
|-----------|------------|
| Live banks + recall API | Synthetic OTLP + session JSON only |
| OTEL spans, session exports, and benchmark snapshots | `evaluate`, `hindsight-session-report`, `hindsight-benchmark-report`, and [`hindsight-session-discover-import`](HINDSIGHT_SESSION_DISCOVER.md) |
| Product memory UX | Complements `context-benchmark` evidence gates and [EVIDENCE_LEDGERS.md](EVIDENCE_LEDGERS.md) abstain checks |

Pair memory recall checks with warehouse context exports ([KGA_TOOL_OUTPUT.md](KGA_TOOL_OUTPUT.md)) when agents mix SQL tool output and long-term memory.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.
