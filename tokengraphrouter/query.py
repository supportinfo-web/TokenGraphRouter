"""Focused questions over the graph: return only the relevant slice."""

from __future__ import annotations

import re
from pathlib import Path

from .graph import Graph, estimate_tokens
from .scanner import scan_project

STOPWORDS = {
    "the", "a", "an", "is", "are", "where", "what", "how", "why", "when",
    "which", "who", "does", "do", "in", "on", "of", "to", "for", "and",
    "or", "this", "that", "it", "me", "show", "find", "explain",
}


def load_or_build_graph(path: str | Path) -> Graph:
    root = Path(path)
    for candidate in (root / "tokengraphrouter-out" / "graph.json", root / "graph.json",
                      Path.cwd() / "tokengraphrouter-out" / "graph.json"):
        if candidate.is_file():
            return Graph.load(candidate)
    return scan_project(root)


def query_graph(graph: Graph, question: str, limit: int = 30) -> tuple[str, dict]:
    terms = [t for t in re.findall(r"[a-z0-9_]+", question.lower()) if t not in STOPWORDS]
    scored: list[tuple[int, str]] = []
    for node in graph.nodes.values():
        haystack_name = node.name.lower()
        haystack_path = node.path.lower()
        haystack_meta = " ".join(str(v) for v in node.meta.values()).lower()
        score = 0
        for term in terms:
            if term in haystack_name:
                score += 5
            if term in haystack_path:
                score += 2
            if term in haystack_meta:
                score += 1
            if term == node.type:
                score += 1
        if score:
            scored.append((score, node.id))

    scored.sort(reverse=True)
    selected: list[str] = [node_id for _, node_id in scored[:limit]]
    # Expand one hop so the answer shows how the pieces connect.
    expanded = list(selected)
    for node_id in selected:
        for neighbour in graph.neighbors(node_id):
            if neighbour not in expanded and len(expanded) < limit * 2:
                expanded.append(neighbour)

    if not expanded:
        expanded = [n.id for n in graph.nodes.values() if n.type == "file"][:limit]

    lines = graph.context_lines(expanded)
    context = "\n".join(lines)
    full_tokens = estimate_tokens("x" * graph.total_source_chars)
    context_tokens = estimate_tokens(context)
    info = {
        "matched_nodes": len(selected),
        "context_nodes": len(expanded),
        "context_tokens": context_tokens,
        "full_tokens": full_tokens,
        "saving_percent": round(100.0 * (1 - context_tokens / full_tokens), 1)
        if full_tokens else 0.0,
    }
    header = (
        f"# TokenGraphRouter context for: {question}\n"
        f"# {info['context_nodes']} nodes, ~{context_tokens} tokens "
        f"(vs ~{full_tokens} to read everything, ~{info['saving_percent']}% less)\n"
    )
    return header + context + "\n", info
