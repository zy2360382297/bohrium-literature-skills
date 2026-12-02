#!/usr/bin/env python3
"""Render an evidence-bound graph to a real editable SVG preview."""

from __future__ import annotations

import argparse
import html
import json
import math
from pathlib import Path
from typing import Any


def color_for(kind: str) -> str:
    palette = {
        "paper": "#2f6fed",
        "method": "#008b8b",
        "material": "#c06a00",
        "dataset": "#7a4bc2",
        "task": "#276749",
        "metric": "#b83280",
        "finding": "#9b2c2c",
    }
    return palette.get(kind.lower(), "#4a5568")


def text(value: Any, limit: int = 28) -> str:
    clean = " ".join(str(value or "").split())
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--width", type=int, default=1400)
    parser.add_argument("--height", type=int, default=900)
    args = parser.parse_args()

    graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))
    nodes = [row for row in graph.get("nodes", []) if isinstance(row, dict)]
    edges = [row for row in graph.get("edges", []) if isinstance(row, dict)]
    node_by_id = {
        str(row.get("node_id") or row.get("id")): row
        for row in nodes
        if row.get("node_id") or row.get("id")
    }
    ordered_ids = list(node_by_id)
    radius_x = args.width * 0.38
    radius_y = args.height * 0.36
    positions: dict[str, tuple[float, float]] = {}
    for index, node_id in enumerate(ordered_ids):
        angle = -math.pi / 2 + 2 * math.pi * index / max(1, len(ordered_ids))
        x = args.width / 2 + radius_x * math.cos(angle)
        y = args.height / 2 + radius_y * math.sin(angle)
        positions[node_id] = (x, y)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{args.width}" '
        f'height="{args.height}" viewBox="0 0 {args.width} {args.height}">',
        "<defs><marker id=\"arrow\" markerWidth=\"10\" markerHeight=\"7\" "
        "refX=\"9\" refY=\"3.5\" orient=\"auto\"><polygon points=\"0 0, 10 3.5, 0 7\" "
        "fill=\"#718096\"/></marker></defs>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="28" y="42" font-family="Arial, sans-serif" font-size="22" '
        'font-weight="700" fill="#1a202c">Evidence-bound literature graph</text>',
        f'<text x="28" y="68" font-family="Arial, sans-serif" font-size="13" '
        f'fill="#4a5568">{len(nodes)} nodes | {len(edges)} directed edges | '
        'generated from graph JSON</text>',
    ]
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source not in positions or target not in positions:
            continue
        x1, y1 = positions[source]
        x2, y2 = positions[target]
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            'stroke="#a0aec0" stroke-width="2" marker-end="url(#arrow)"/>'
        )
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        parts.append(
            f'<text x="{mx:.1f}" y="{my:.1f}" font-family="Arial, sans-serif" '
            f'font-size="11" fill="#4a5568" text-anchor="middle">'
            f'{html.escape(text(edge.get("relation") or edge.get("label"), 24))}</text>'
        )
    for node_id in ordered_ids:
        node = node_by_id[node_id]
        x, y = positions[node_id]
        kind = str(node.get("type") or node.get("kind") or "entity")
        label = text(node.get("label") or node.get("name") or node_id, 34)
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="34" '
            f'fill="{color_for(kind)}" stroke="#ffffff" stroke-width="3"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y + 58:.1f}" font-family="Arial, sans-serif" '
            f'font-size="12" font-weight="600" fill="#1a202c" text-anchor="middle">'
            f'{html.escape(label)}</text>'
        )
    parts.append("</svg>")

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "success",
                "preview": str(output),
                "nodes": len(nodes),
                "edges": len(edges),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
