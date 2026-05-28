"""Small utilities shared by built-in plugins."""

from __future__ import annotations


def strip(query: str, *words: str) -> str:
    """Remove each `word` (case-insensitive) from `query` and return the rest stripped."""
    out = query.lower()
    for w in words:
        out = out.replace(w, "")
    return out.strip()
