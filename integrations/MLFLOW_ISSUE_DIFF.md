# MLflow issue snapshot diff

MLflow 3.19 added programmatic issue detection. TraceBench compares two saved
`mlflow.genai.search_issues()` snapshots locally. It needs no MLflow package, tracking server, or
model key after export.

## Export a complete snapshot

Use the same experiment and unfiltered search scope for both snapshots. Follow every page token.
The `scope` label must match in both files. The label documents the query; TraceBench cannot prove
that the export contains every page or that the query was unfiltered.

```python
from datetime import datetime, timezone
import json
import mlflow

experiment_id = "0"
issues = []
page_token = None
while True:
    page = mlflow.genai.search_issues(
        experiment_id=experiment_id,
        max_results=100,
        page_token=page_token,
        include_total_count=True,
        view="full",
    )
    issues.extend(issue.to_dictionary() for issue in page)
    page_token = page.token
    if not page_token:
        break

snapshot = {
    "schema_version": 1,
    "experiment_id": experiment_id,
    "scope": "all-issues",
    "captured_at": datetime.now(timezone.utc).isoformat(),
    "issues": issues,
}
with open("issues.json", "w", encoding="utf-8") as stream:
    json.dump(snapshot, stream, ensure_ascii=False, indent=2)
```

Keep each export local if issue descriptions or metadata contain private text. Use the same
`scope` value only when the search filters match. `view="full"` preserves issue details for the
opt-in text comparison. Snapshot files have a 25 MiB limit and a 100,000-issue limit.

## Compare snapshots

```bash
tracebench mlflow-issue-diff before.json after.json --json-out issue-diff.json
```

The report lists new issue IDs, IDs absent from the candidate snapshot, status transitions, and
which other fields changed. It does not include names, descriptions, root causes, or category
values by default. Add `--include-text` to include changed names and narrative fields. Treat that
report as sensitive.

An ID absent from the candidate snapshot does not prove that MLflow resolved or deleted the issue.
It can also mean the export is incomplete or uses a different query. A `resolved` MLflow status
does not prove that the underlying application defect is fixed. This report compares issue
records; it does not score traces or create regression assertions.

The sample files under `examples/mlflow-issue-diff/` use synthetic issue text and IDs.
