# agent-trace (trend note)

[Siddhant-K-code/agent-trace](https://github.com/Siddhant-K-code/agent-trace) (`agent-strace`) is a fast-rising tool for **local session evidence** before merging agent-written PRs. It grades rationale, scope, validation, stewardship, and capture health — without an LLM.

## Fit for this portfolio

| Layer | Tool | What it proves |
|-------|------|----------------|
| Session | `agent-strace review` | Tests/checks the agent **ran in the session** and files match prompts |
| Regression | **TraceBench** `context-benchmark` | Tool-output **retention** under compression (exact evidence + forbidden gates) |

Upstream marketing often collapses “validation” into vibes. This portfolio keeps them separate: session replay for *process*, TraceBench for *measurable context retention*.

## PR workflow (twist)

1. Enable hooks: `agent-strace setup --cli cursor` (Grok Build / Cursor).
2. Run your context regression locally:

```bash
tracebench context-pr-evidence examples/kga-sql-context-smoke.json
```

3. Paste the printed markdown into the PR description **below** the `agent-strace review` comment (or attach via your template).
4. Before you merge, run the local checks and include their results in the review:

```yaml
- name: TraceBench context gate
  run: |
    python -m pip install -e .
    tracebench context-pr-evidence examples/kga-sql-context-smoke.json
```

The command exits `0` when the evidence benchmark passes and `1` when it fails. It runs on your machine and does not need GitHub Actions.

## Pair with KGA exports

Export a warehouse SQL case from [knowledge-graph-data-agent](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent) (`eval/export_tracebench_context.py`), then run `context-pr-evidence` on the JSON. See [`KGA_TOOL_OUTPUT.md`](KGA_TOOL_OUTPUT.md).

## Twist vs upstream

`agent-strace` cannot know whether compressed logs still contain required metrics. TraceBench cannot know whether the agent actually executed `pytest` in the session. Together they answer: **did we run checks, and did compression keep the facts those checks depend on?**

Optional third layer: local [agent-crop](AGENT_CROP.md) JSONL (`no-evidence` blocked reports) → `tracebench agent-crop-discover-import` for discover-shaped audits when drafting new benchmark cases.

Discover import: [AGENTSTRACE_DISCOVER.md](AGENTSTRACE_DISCOVER.md) (`agentstrace-discover-import` on portable session-review rollup).

Ledger: portfolio `TREND_LEDGER.jsonl` entry for `Siddhant-K-code/agent-trace`.
