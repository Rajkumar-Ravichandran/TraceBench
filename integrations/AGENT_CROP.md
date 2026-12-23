# agent-crop (trend note)

[oriliz/agent-crop](https://github.com/oriliz/agent-crop) (~100★, fast-rising) records **local** coding-agent friction: time accounting, `probe_report` blocked categories (`no-evidence`, `tool-misuse`, …), and deterministic `tool_churn` signals. Data stays in `~/.agentcrop/data/events.jsonl`; no cloud.

## Portfolio twist: friction → discover audit (not scores)

Agent Crop does not replace **agent-strace** (session validation) or **TraceBench** (evidence retention). This bridge turns redacted friction rows into the same RELAI-shaped discover JSON as AutoFA import — useful when drafting new context-benchmark cases after a blocked session.

```bash
tracebench agent-crop-discover-import examples/agent-crop/events-sketch.jsonl \
  --export-id agent-crop-sketch-v1 \
  --json-out /tmp/crop-relai-audit.json
```

| Agent Crop | TraceBench / portfolio |
|------------|-------------------------|
| `probe_report` `phase=blocked` + `category` | Discover finding `pattern` |
| `tool_churn` | High-confidence friction card (no LLM) |
| Local JSONL only | No upload; CI uses sketch fixtures |

Hub compose (row builder parity): agent-evals-lab [`AGENT_CROP_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENT_CROP_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/agent-crop/events-sketch.jsonl`](../examples/agent-crop/events-sketch.jsonl).

Compose with [`AGENT_TRACE.md`](AGENT_TRACE.md) (session) + `context-pr-evidence` (regression). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.

**Deferred:** Crop panel UI, npm plugin install, and skill sediments — document-only unless you adopt the host plugin locally.