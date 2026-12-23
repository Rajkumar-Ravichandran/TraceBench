# Tinman OpenClaw Eval (security report → discover)

[tinmanlabsl/tinman-openclaw-eval](https://github.com/tinmanlabsl/tinman-openclaw-eval) (~10★, active Dec 2025) runs **288+ synthetic security probes** (prompt injection, tool exfil, memory poisoning, MCP, …) against an isolated OpenClaw gateway. Reports ship as JSON/JUnit/SARIF with per-`attack_id` pass/fail rows.

## Portfolio twist: RELAI discover on failed probes (no gateway in CI)

TraceBench does **not** execute `tinman-eval` or attack payloads in CI. Import an offline JSON report so discover workflows see **which probe families regressed**, alongside Pass^3 harness stats ([CLAW_EVAL.md](CLAW_EVAL.md)) and OTLP safety suites.

```bash
tracebench tinman-openclaw-discover-import examples/tinman-openclaw/report-sketch.json \
  --json-out /tmp/openclaw-discover.json
```

| tinman-openclaw-eval | TraceBench |
|------------------------|------------|
| `tinman-eval run` synthetic gateway | Sketch JSON only in CI |
| `summary.failed` / vulnerabilities | `gate_status` pass/fail on import |
| 12 attack categories | `openclaw-security:*` finding patterns |

Pair with [PORTFOLIO_RELAI_STACK.md](PORTFOLIO_RELAI_STACK.md) and session friction imports ([AGENT_CROP.md](AGENT_CROP.md)).

Hub compose (row builder parity): agent-evals-lab [`TINMAN_OPENCLAW_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/TINMAN_OPENCLAW_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/tinman-openclaw/report-sketch.json`](../examples/tinman-openclaw/report-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.