# Hindsight trend (memory bank OTLP + session feedback)

[hindsightai/hindsight](https://github.com/hindsightai/hindsight) (~rising agent-memory stack, Dec 2025) isolates memory banks, exposes recall over HTTP, and documents OpenTelemetry spans (`hindsight.recall`, `hindsight.bank_id`) plus session APIs with agent-reported thought feedback (used / known / outdated).

## Portfolio twist: deterministic recall regression without the server in CI

TraceBench does **not** run Hindsight containers in CI. It ships **synthetic OTLP** and **session detail JSON** fixtures so regressions catch narrow, high-impact faults before you wire a live memory service.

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

| Hindsight | TraceBench |
|-----------|------------|
| Live banks + recall API | Synthetic OTLP + session JSON only |
| OTEL span hierarchy docs | `evaluate` + `hindsight-session-report` gates |
| Product memory UX | Complements `context-benchmark` evidence gates and [EVIDENCE_LEDGERS.md](EVIDENCE_LEDGERS.md) abstain checks |

Pair memory recall checks with warehouse context exports ([KGA_TOOL_OUTPUT.md](KGA_TOOL_OUTPUT.md)) when agents mix SQL tool output and long-term memory.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.