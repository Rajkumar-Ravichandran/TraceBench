# Headroom trend integration (evidence-first twist)

[Headroom](https://github.com/headroomlabs-ai/headroom) compresses agent tool output before it reaches the model. It trended in late 2025 as a **context compression layer** for coding agents.

TraceBench does not copy vendor token-savings claims. Our twist:

1. **`log-dedupe` strategy** — deterministic line dedupe + phrase collapse, then split calls with **required evidence first**.
2. **Gates unchanged** — `required_evidence`, `minimum_evidence_recall`, and `forbidden_content` still decide pass/fail.
3. **Optional vendor path** — `try_headroom_calls()` in `tracebench.evidence_aware_compress` when `headroom-ai` is installed (not required for CI).

## Generate an augmented benchmark

```bash
tracebench context-augment-log-dedupe \
  examples/context-benchmark.json \
  output/context-with-log-dedupe.json

tracebench context-benchmark output/context-with-log-dedupe.json \
  --json-out output/context-with-log-dedupe.report.json
```

Compare `log-dedupe` byte totals against `full-output` and `truncate-output` in the HTML report. A strategy that saves bytes but fails evidence recall is a regression, not a win.

## When to use Headroom itself

Install `headroom-ai` locally and experiment with `HEADROOM_OFFLINE=1` if you want vendor compression on real message shapes. Export compressed tool text into benchmark `calls` manually until we add a materialize command. Always re-run `context-benchmark` before shipping a strategy change.

## Portfolio link

Tracked in [`github-portfolio/TREND_LEDGER.jsonl`](../../github-portfolio/TREND_LEDGER.jsonl).