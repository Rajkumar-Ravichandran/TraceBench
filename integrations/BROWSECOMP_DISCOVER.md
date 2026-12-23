# BrowseComp-Plus discover import

[BrowseComp-Plus](https://github.com/texttron/BrowseComp-Plus) evaluates deep-research agents on a **fixed ~100K-document corpus** (retriever × agent factorial design). TraceBench does **not** download Tevatron indexes or run LLM judges in CI. It imports an **offline aggregated summary** JSON and emits RELAI-shaped discover audits via `browsecomp-discover-import`.

## Portable summary (`schema_version` 1)

Produce after aggregating per-query outputs under `runs/<model>/` and running `scripts_evaluation/evaluate_run.py` locally (judge stays outside TraceBench). Required fields:

- `run_id`, `benchmark_name`, `agent_label`, **`retriever_label`** (portfolio twist: isolate retriever effects in discover cards)
- `summary.total_tasks`, `summary.failed_tasks`, optional `summary.successful_tasks`
- `task_results[]`: `task_id`, `query_id`, `success`, `status`, `retrieved_doc_count`, optional `failure_reason`, `tool_call_total`

**Extra gate:** rows with `success=true` and `retrieved_doc_count=0` emit `browsecomp-plus:false_success_no_retrieval` findings (aligned with abstain / evidence-ledgers story).

Row builder on KGA: [`eval/build_browsecomp_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/build_browsecomp_discover_summary.py) + sketch [`examples/browsecomp/query-results-sketch.json`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/examples/browsecomp/query-results-sketch.json).

## CLI

```bash
tracebench browsecomp-discover-import examples/browsecomp/summary-sketch.json \
  --json-out /tmp/browsecomp-discover.json
```

Hub compose (row builder parity): agent-evals-lab [`BROWSECOMP_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/BROWSECOMP_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/browsecomp/summary-sketch.json`](../examples/browsecomp/summary-sketch.json).

Sketch index: [`examples/portable-discover/README.md`](../examples/portable-discover/README.md).