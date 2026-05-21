"""Lightweight lexical embedding matcher."""

from __future__ import annotations

import re
from typing import Set

TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> Set[str]:
    return set(TOKEN_PATTERN.findall((text or "").lower()))


def jaccard_similarity(text_a: str, text_b: str) -> float:
    """Approximate semantic similarity without external models."""
    a = _tokenize(text_a)
    b = _tokenize(text_b)
    if not a or not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / float(len(union))

