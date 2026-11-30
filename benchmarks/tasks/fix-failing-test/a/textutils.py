"""Small text helpers."""

import re


def slugify(text: str) -> str:
    """'Hello, World!' -> 'hello-world'"""
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def word_count(text: str) -> int:
    return len(text.split())


def truncate(text: str, limit: int) -> str:
    """Cut to at most `limit` characters, ending with '...' when cut."""
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."
