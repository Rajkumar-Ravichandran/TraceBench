"""Import portable Agent Context Graph rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_acg_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("acg portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("acg portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("acg portable summary run_id must be a non-empty string")
    graph_label = value.get("graph_label")
    if not isinstance(graph_label, str) or not graph_label.strip():
        raise InputError("acg portable summary graph_label must be a non-empty string")
    acg_verified = value.get("acg_verified")
    if type(acg_verified) is not bool:
        raise InputError("acg portable summary acg_verified must be a boolean")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("acg portable summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"acg portable summary summary.{key} must be a non-negative int")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("acg portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError(
            "acg portable summary task_results length must match summary.total_tasks"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    failed_rows = 0
    for index, row in enumerate(task_results, start=1):
        where = f"acg portable summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_name = row.get("task_name")
        success = row.get("success")
        category_id = row.get("category_id", "agent-context-graph")
        if not isinstance(task_name, str) or not task_name.strip():
            raise InputError(f"{where} task_name must be a non-empty string")
        if task_name in seen:
            raise InputError(f"duplicate task_name {task_name!r}")
        seen.add(task_name)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if not isinstance(category_id, str) or not category_id.strip():
            raise InputError(f"{where} category_id must be a non-empty string")
        if not success:
            failed_rows += 1
        normalized.append({
            "task_name": task_name,
            "success": success,
            "category_id": category_id,
        })
    if failed_rows != summary["failed_tasks"]:
        raise InputError(
            "acg portable summary summary.failed_tasks must equal success=false rows"
        )
    need_graph = value.get("need_graph")
    need_block: dict[str, Any] | None = None
    if need_graph is not None:
        if not isinstance(need_graph, dict):
            raise InputError("acg portable summary need_graph must be an object when provided")
        case_id = need_graph.get("case_id")
        required = need_graph.get("required_evidence")
        node_ids = need_graph.get("node_ids")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError("acg need_graph.case_id must be a non-empty string")
        if not isinstance(required, list) or not required:
            raise InputError("acg need_graph.required_evidence must be a non-empty array")
        if not isinstance(node_ids, list) or not node_ids:
            raise InputError("acg need_graph.node_ids must be a non-empty array")
        id_set = set()
        for nid in node_ids:
            if not isinstance(nid, str) or not nid.strip():
                raise InputError("acg need_graph.node_ids entries must be non-empty strings")
            id_set.add(nid)
        need_block = {
            "case_id": case_id,
            "required_evidence": required,
            "node_ids": sorted(id_set),
        }
    return {
        "run_id": run_id,
        "graph_label": graph_label,
        "acg_verified": acg_verified,
        "summary": summary,
        "task_results": normalized,
        "need_graph": need_block,
    }


def relai_audit_from_acg_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_acg_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["success"]:
            continue
        findings.append({
            "id": row["task_name"][:80],
            "kind": "risk",
            "pattern": f"acg:{row['category_id']}",
            "confidence": "high",
            "mechanism": (
                "Portable ACG sketch benchmark summary (offline); "
                "no live MCP graph server in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"task={row['task_name']}; success=false",
            }],
            "source": "tracebench.acg-discover-import",
        })
    need = validated.get("need_graph")
    if need:
        missing = [e for e in need["required_evidence"] if e not in set(need["node_ids"])]
        if missing:
            findings.append({
                "id": "need_graph_coverage",
                "kind": "risk",
                "pattern": f"acg:need_graph:{need['case_id']}",
                "confidence": "high",
                "mechanism": "Required evidence IDs must appear in exported need_graph node_ids.",
                "excerpts": [{
                    "role": "failure_evidence",
                    "redacted_text": f"missing={','.join(missing[:6])}",
                }],
                "source": "tracebench.acg-discover-import",
            })
    if not validated["acg_verified"]:
        findings.append({
            "id": "acg_verified_false",
            "kind": "risk",
            "pattern": "acg:verified",
            "confidence": "medium",
            "mechanism": "Producer marked acg_verified=false.",
            "excerpts": [{"role": "failure_evidence", "redacted_text": "acg_verified=false"}],
            "source": "tracebench.acg-discover-import",
        })
    gate_status = "pass" if not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.acg-discover-import",
        "benchmark_id": f"{validated['graph_label']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with agent-context-graph acg bench and need-graph export; "
            "graph memory recall is structural, not embedding marketing."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }