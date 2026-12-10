#!/usr/bin/env python3
"""Execute deterministic queries over an evidence-bound graph JSON."""

from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def evidence_of(item: dict[str, Any]) -> dict[str, Any]:
    return {
        key: item[key]
        for key in ("source_id", "paragraph_id", "page", "block_id", "quote", "locator")
        if key in item
    }


def matches(item: dict[str, Any], filters: dict[str, Any]) -> bool:
    for key, expected in filters.items():
        actual = item.get(key)
        if isinstance(expected, list):
            if actual not in expected:
                return False
        elif isinstance(expected, str) and key in {"label", "name", "text"}:
            if expected.lower() not in str(actual or "").lower():
                return False
        elif actual != expected:
            return False
    return True


def run_query(
    query: dict[str, Any],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> dict[str, Any]:
    query_id = query.get("query_id") or query.get("id")
    kind = query.get("kind")
    base = {
        "query_id": query_id,
        "kind": kind,
        "query": query,
        **{
            key: query[key]
            for key in ("source_id", "source_ids", "page", "paragraph_id", "block_id", "locator", "quote")
            if key in query
        },
    }
    if kind == "find_nodes":
        found = [node for node in nodes if matches(node, query.get("where", {}))]
        return {
            **base,
            "status": "answered" if found else "empty",
            "nodes": found,
            "edges": [],
            "evidence": [evidence_of(node) for node in found],
        }
    if kind == "find_edges":
        found = [edge for edge in edges if matches(edge, query.get("where", {}))]
        return {
            **base,
            "status": "answered" if found else "empty",
            "nodes": [],
            "edges": found,
            "evidence": [evidence_of(edge) for edge in found],
        }
    if kind == "neighbors":
        node_id = query.get("node_id")
        node_ids = {node.get("node_id") or node.get("id") for node in nodes}
        if node_id not in node_ids:
            return {
                **base,
                "status": "unable",
                "error": "unknown_node",
                "nodes": [],
                "edges": [],
                "evidence": [],
            }
        direction = query.get("direction", "both")
        relation = query.get("relation")
        found: list[dict[str, Any]] = []
        neighbor_ids: set[str] = set()
        for edge in edges:
            if relation and edge.get("relation") != relation:
                continue
            if direction in {"out", "both"} and edge.get("source") == node_id:
                found.append(edge)
                neighbor_ids.add(str(edge.get("target")))
            if direction in {"in", "both"} and edge.get("target") == node_id:
                found.append(edge)
                neighbor_ids.add(str(edge.get("source")))
        found_nodes = [
            node
            for node in nodes
            if str(node.get("node_id") or node.get("id")) in neighbor_ids
        ]
        return {
            **base,
            "status": "answered" if found_nodes or found else "empty",
            "nodes": found_nodes,
            "edges": found,
            "evidence": [evidence_of(edge) for edge in found],
        }
    if kind == "path":
        start = query.get("from")
        goal = query.get("to")
        adjacency: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for edge in edges:
            adjacency.setdefault(str(edge.get("source")), []).append(
                (str(edge.get("target")), edge)
            )
        queue = deque([(str(start), [])])
        seen = {str(start)}
        path_edges: list[dict[str, Any]] = []
        while queue:
            current, path = queue.popleft()
            if current == str(goal):
                path_edges = path
                break
            for neighbor, edge in adjacency.get(current, []):
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append((neighbor, path + [edge]))
        return {
            **base,
            "status": "answered" if path_edges else "empty",
            "nodes": [],
            "edges": path_edges,
            "evidence": [evidence_of(edge) for edge in path_edges],
        }
    return {
        **base,
        "status": "unable",
        "error": "unsupported_query_kind",
        "nodes": [],
        "edges": [],
        "evidence": [],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--queries", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    graph = load_json(Path(args.graph))
    queries = load_json(Path(args.queries))
    if not isinstance(queries, list):
        raise SystemExit("queries must be a JSON array")
    results = [
        run_query(query, graph.get("nodes", []), graph.get("edges", []))
        for query in queries
    ]
    output = {
        "status": "success" if all(result["status"] in {"answered", "empty"} for result in results) else "partial",
        "query_count": len(results),
        "results": results,
    }
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": output["status"],
                "query_count": len(results),
                "out": str(target),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
