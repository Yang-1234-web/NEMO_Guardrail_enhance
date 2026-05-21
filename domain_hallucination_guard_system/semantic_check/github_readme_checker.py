"""GitHub reference relevance heuristics."""

from __future__ import annotations

from typing import Any, Dict

from semantic_check.embedding_matcher import jaccard_similarity


def check_github_readme_relevance(user_query: str, github_item: Dict[str, str]) -> Dict[str, Any]:
    """Estimate repo relevance from owner/repo tokens as README proxy."""
    owner = github_item.get("owner", "")
    repo = github_item.get("repo", "")
    proxy = f"{owner} {repo}".replace("-", " ").replace("_", " ")
    score = round(jaccard_similarity(user_query, proxy), 4)
    return {
        "full_name": github_item.get("full_name", ""),
        "proxy_text": proxy.strip(),
        "score": score,
    }

