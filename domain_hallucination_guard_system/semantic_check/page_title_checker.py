"""URL-level relevance heuristics."""

from __future__ import annotations

from typing import Any, Dict
from urllib.parse import urlparse

from semantic_check.embedding_matcher import jaccard_similarity


def check_page_title_relevance(user_query: str, answer_text: str, url: str) -> Dict[str, Any]:
    """Estimate relevance using URL host/path tokens as a title proxy."""
    parsed = urlparse(url)
    title_proxy = f"{parsed.netloc} {parsed.path}".replace("-", " ").replace("_", " ")
    query_sim = jaccard_similarity(user_query, title_proxy)
    answer_sim = jaccard_similarity(answer_text, title_proxy)
    score = round((query_sim * 0.7 + answer_sim * 0.3), 4)
    return {
        "url": url,
        "title_proxy": title_proxy.strip(),
        "score": score,
        "query_similarity": round(query_sim, 4),
        "answer_similarity": round(answer_sim, 4),
    }

