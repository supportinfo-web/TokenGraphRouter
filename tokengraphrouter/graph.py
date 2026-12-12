"""Graph data model for TokenGraphRouter.

The graph is deliberately plain JSON: nodes, edges, and a little metadata.
That keeps it easy to inspect, diff, and feed to any AI tool.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def estimate_tokens(text: str) -> int:
    """Rough token estimate (about 4 characters per token for code/English)."""
    if not text:
        return 0
    return max(1, round(len(text) / 4))


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9_./:@-]+", "-", value)
    return value.strip("-") or "node"


@dataclass
class Node:
    id: str
    type: str
    name: str
    path: str = ""
    line: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    def label(self) -> str:
        where = f" ({self.path}:{self.line})" if self.path and self.line else (
            f" ({self.path})" if self.path else ""
        )
        return f"{self.type} {self.name}{where}"


@dataclass
class Edge:
    source: str
    target: str
    type: str
    meta: dict[str, Any] = field(default_factory=dict)

    def key(self) -> tuple[str, str, str]:
        return (self.source, self.target, self.type)


@dataclass
class Graph:
    root: str = ""
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)
    _edge_keys: set[tuple[str, str, str]] = field(default_factory=set, repr=False)
    files_scanned: int = 0
    total_source_chars: int = 0

    def add_node(
        self,
        node_type: str,
        name: str,
        path: str = "",
        line: int = 0,
        node_id: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> Node:
        if node_id is None:
            base = f"{node_type}:{path}:{name}" if path else f"{node_type}:{name}"
            node_id = slugify(base)
        existing = self.nodes.get(node_id)
        if existing is not None:
            if meta:
                existing.meta.update(meta)
            return existing
        node = Node(
            id=node_id,
            type=node_type,
            name=name,
            path=path,
            line=line,
            meta=dict(meta or {}),
        )
        self.nodes[node_id] = node
        return node

    def add_edge(
        self,
        source: str,
        target: str,
        edge_type: str,
        meta: dict[str, Any] | None = None,
    ) -> None:
        if source == target:
            return
        edge = Edge(source=source, target=target, type=edge_type, meta=dict(meta or {}))
        if edge.key() in self._edge_keys:
            return
        self._edge_keys.add(edge.key())
        self.edges.append(edge)

    def neighbors(self, node_id: str) -> Iterable[str]:
        for edge in self.edges:
            if edge.source == node_id:
                yield edge.target
            elif edge.target == node_id:
                yield edge.source

    def context_lines(self, node_ids: Iterable[str] | None = None) -> list[str]:
        """Compact human/AI-readable lines for all or selected nodes."""
        selected = None if node_ids is None else set(node_ids)
        lines: list[str] = []
        for node in sorted(self.nodes.values(), key=lambda n: (n.path, n.line, n.type, n.name)):
            if selected is not None and node.id not in selected:
                continue
            lines.append(f"- {node.label()}")
        for edge in self.edges:
            if selected is not None and not (edge.source in selected and edge.target in selected):
                continue
            source = self.nodes.get(edge.source)
            target = self.nodes.get(edge.target)
            if source is None or target is None:
                continue
            lines.append(f"- {source.name} -[{edge.type}]-> {target.name}")
        return lines

    def stats(self) -> dict[str, Any]:
        by_type: dict[str, int] = {}
        for node in self.nodes.values():
            by_type[node.type] = by_type.get(node.type, 0) + 1
        edge_types: dict[str, int] = {}
        for edge in self.edges:
            edge_types[edge.type] = edge_types.get(edge.type, 0) + 1
        full_tokens = estimate_tokens("x" * self.total_source_chars)
        graph_tokens = estimate_tokens("\n".join(self.context_lines()))
        saving = 0.0
        if full_tokens:
            saving = round(100.0 * (1 - graph_tokens / full_tokens), 1)
        return {
            "files_scanned": self.files_scanned,
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "node_types": dict(sorted(by_type.items())),
            "edge_types": dict(sorted(edge_types.items())),
            "total_source_chars": self.total_source_chars,
            "estimated_full_tokens": full_tokens,
            "estimated_graph_tokens": graph_tokens,
            "estimated_saving_percent": saving,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "meta": {
                "tool": "tokengraphrouter",
                "version": "0.1.0",
                "root": self.root,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                **self.stats(),
            },
            "nodes": [asdict(n) for n in sorted(self.nodes.values(), key=lambda n: n.id)],
            "edges": [asdict(e) for e in self.edges],
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Graph":
        data = json.loads(path.read_text(encoding="utf-8"))
        graph = cls(root=data.get("meta", {}).get("root", ""))
        meta = data.get("meta", {})
        graph.files_scanned = int(meta.get("files_scanned", 0))
        graph.total_source_chars = int(meta.get("total_source_chars", 0))
        for raw in data.get("nodes", []):
            node = Node(**raw)
            graph.nodes[node.id] = node
        for raw in data.get("edges", []):
            graph.add_edge(raw["source"], raw["target"], raw["type"], raw.get("meta"))
        return graph

    def report_markdown(self) -> str:
        stats = self.stats()
        lines = [
            "# TokenGraphRouter report",
            "",
            f"Project: `{self.root}`",
            "",
            "## Summary",
            "",
            f"- Files scanned: **{stats['files_scanned']}**",
            f"- Nodes: **{stats['nodes']}**",
            f"- Edges: **{stats['edges']}**",
            f"- Estimated tokens to read every scanned file: **{stats['estimated_full_tokens']:,}**",
            f"- Estimated tokens for this graph map: **{stats['estimated_graph_tokens']:,}**",
            f"- Estimated saving vs reading everything: **{stats['estimated_saving_percent']}%**",
            "",
            "> Token numbers are rough estimates (about 4 characters per token). "
            "On very small projects the map can be similar in size to the code; "
            "the saving grows as the project grows.",
            "",
            "## Node types",
            "",
        ]
        for kind, count in stats["node_types"].items():
            lines.append(f"- {kind}: {count}")
        lines += ["", "## Edge types", ""]
        for kind, count in stats["edge_types"].items():
            lines.append(f"- {kind}: {count}")

        files = [n for n in self.nodes.values() if n.type == "file"]
        lines += ["", "## Files", ""]
        for node in sorted(files, key=lambda n: n.path):
            lines.append(f"- `{node.path}`")

        endpoints = [n for n in self.nodes.values() if n.type in {"endpoint", "route"}]
        if endpoints:
            lines += ["", "## Routes and endpoints", ""]
            for node in sorted(endpoints, key=lambda n: n.name):
                lines.append(f"- {node.name} ({node.path}:{node.line})")

        lines += [
            "",
            "## How to use this map",
            "",
            "Ask a focused question instead of pasting the whole project:",
            "",
            "```bash",
            'tokengraphrouter query . "where is login handled?"',
            "```",
            "",
            "TokenGraphRouter prints only the relevant slice of the graph, so an AI model "
            "can understand the area without reading every file.",
            "",
        ]
        return "\n".join(lines)
