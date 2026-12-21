"""Deterministic need-graph coverage (ProactiveInquirer-style, no LLM judge)."""

from __future__ import annotations

from typing import Any

from .errors import InputError


def load_evidence_need_graph(value: Any, *, where: str = "evidence_need_graph") -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"{where} must be an object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError(f"{where} schema_version must be 1")
    nodes_in = value.get("nodes")
    if not isinstance(nodes_in, list) or not nodes_in:
        raise InputError(f"{where} nodes must be a non-empty array")
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, node in enumerate(nodes_in, start=1):
        loc = f"{where} node {index}"
        if not isinstance(node, dict):
            raise InputError(f"{loc} must be an object")
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id.strip():
            raise InputError(f"{loc} id must be a non-empty string")
        if node_id in seen:
            raise InputError(f"duplicate need graph node id {node_id!r}")
        seen.add(node_id)
        requires = node.get("requires", [])
        if not isinstance(requires, list) or any(not isinstance(item, str) for item in requires):
            raise InputError(f"{loc} requires must be an array of strings")
        markers = node.get("markers")
        if (
            not isinstance(markers, list)
            or not markers
            or any(not isinstance(item, str) or not item.strip() for item in markers)
        ):
            raise InputError(f"{loc} markers must be a non-empty array of non-empty strings")
        nodes.append({"id": node_id, "requires": requires, "markers": markers})
    ids = {node["id"] for node in nodes}
    for node in nodes:
        for parent in node["requires"]:
            if parent not in ids:
                raise InputError(f"need graph node {node['id']!r} requires unknown parent {parent!r}")
    _assert_acyclic(nodes)
    return {"schema_version": 1, "nodes": nodes}


def _assert_acyclic(nodes: list[dict[str, Any]]) -> None:
    by_id = {node["id"]: node for node in nodes}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node_id: str) -> None:
        if node_id in visited:
            return
        if node_id in visiting:
            raise InputError(f"evidence_need_graph contains a cycle at {node_id!r}")
        visiting.add(node_id)
        for parent in by_id[node_id]["requires"]:
            visit(parent)
        visiting.remove(node_id)
        visited.add(node_id)

    for node in nodes:
        visit(node["id"])


def score_need_graph_coverage(graph: dict[str, Any], text: str) -> dict[str, Any]:
    """Score which needs are satisfied given combined strategy text."""
    validated = load_evidence_need_graph(graph)
    nodes = validated["nodes"]
    by_id = {node["id"]: node for node in nodes}
    order: list[str] = []

    def visit(node_id: str) -> None:
        if node_id in order:
            return
        for parent in by_id[node_id]["requires"]:
            visit(parent)
        order.append(node_id)

    for node in nodes:
        visit(node["id"])

    satisfied: set[str] = set()
    blocked: list[str] = []
    for node_id in order:
        node = by_id[node_id]
        if any(parent not in satisfied for parent in node["requires"]):
            blocked.append(node_id)
            continue
        if all(marker in text for marker in node["markers"]):
            satisfied.add(node_id)

    horizontal_ids = [node["id"] for node in nodes if not node["requires"]]
    vertical_ids = [node["id"] for node in nodes if node["requires"]]
    unsatisfied = [node["id"] for node in nodes if node["id"] not in satisfied]

    def _ratio(ids: list[str]) -> float | None:
        if not ids:
            return None
        return sum(1 for item in ids if item in satisfied) / len(ids)

    return {
        "need_recall": len(satisfied) / len(nodes),
        "satisfied_needs": sorted(satisfied),
        "unsatisfied_needs": sorted(unsatisfied),
        "blocked_needs": sorted(blocked),
        "horizontal_need_recall": _ratio(horizontal_ids),
        "vertical_need_recall": _ratio(vertical_ids),
        "node_count": len(nodes),
    }