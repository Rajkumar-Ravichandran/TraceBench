# DataAgentBench (DAB) discover import

[ucbepic/DataAgentBench](https://github.com/ucbepic/DataAgentBench) (~226★+, Dec 2025) scores enterprise data agents on multi-database SQL and unstructured joins. Leaderboard submissions store answers only; per-query **`validate.py`** outcomes are the portable signal.

TraceBench does **not** download DAB datasets or replay agents in CI. It imports a **portable validation summary** JSON (per-query `success`, optional `pass_rate_runs` over five runs, optional `failure_reason` from validators) and emits RELAI-shaped discover audits via `dab-discover-import`.

## Export shape (schema_version 1)

Produce this offline after aggregating validation results (see DAB README *Validate a Single Run* / `avg_accuracy`). KGA ships a row builder: [`eval/build_dab_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/build_dab_discover_summary.py) + [`examples/dab/query-results-sketch.json`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/examples/dab/query-results-sketch.json).

Fields:

- `run_id`, `benchmark_name` (typically `DataAgentBench`), `agent_label`
- optional `hints_used` (whether `db_description_withhint.txt` was allowed)
- `summary`: `total_tasks`, `failed_tasks`, optional `successful_tasks`
- `task_results[]`: `task_id` (`{dataset}/query{N}`), `dataset`, `query_id`, `success`, optional `pass_rate_runs` ∈ [0,1], optional `failure_reason`

Sketch: [`examples/dab/summary-sketch.json`](../examples/dab/summary-sketch.json).

## CLI

```bash
tracebench dab-discover-import examples/dab/summary-sketch.json \
  --json-out /tmp/dab-discover.json
```

Hub compose (row builder parity): agent-evals-lab [`DAB_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DAB_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/dab/summary-sketch.json`](../examples/dab/summary-sketch.json).

## Portfolio pairing

| Layer | Repo / doc |
|-------|------------|
| Warehouse tool-output gates | [knowledge-graph-data-agent](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent) [`TRACE_BENCH_CONTEXT.md`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/docs/integrations/TRACE_BENCH_CONTEXT.md) |
| Abstain compose | ds-decision [`TRACE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/docs/integrations/TRACE_DISCOVER_COMPOSE.md) |
| Terminal / coding harness failures | [`TERMINAL_BENCH_COMPOSE.md`](TERMINAL_BENCH_COMPOSE.md) (Harbor family — orthogonal to DAB) |