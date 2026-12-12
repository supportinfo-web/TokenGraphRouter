"""Context compression: send fewer tokens for the same understanding.

- duplicate lines are removed (graph slices often repeat relationships);
- blank-line runs collapse;
- with a token budget, the middle is trimmed first, keeping the head
  (most relevant nodes are listed first) and the tail (the task itself).
"""

from __future__ import annotations

from .graph import estimate_tokens


def compress_context(text: str, budget_tokens: int | None = None) -> str:
    seen: set[str] = set()
    lines: list[str] = []
    for line in text.splitlines():
        key = line.strip()
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        if not key and lines and not lines[-1].strip():
            continue
        lines.append(line)
    compressed = "\n".join(lines).strip() + "\n"
    if budget_tokens and estimate_tokens(compressed) > budget_tokens:
        # Roughly 4 characters per token; keep 70% head, 30% tail.
        limit_chars = budget_tokens * 4
        if limit_chars >= len(compressed):
            return compressed
        head = compressed[: int(limit_chars * 0.7)]
        tail = compressed[-int(limit_chars * 0.3):]
        compressed = head + "\n... [trimmed to token budget] ...\n" + tail
    return compressed
