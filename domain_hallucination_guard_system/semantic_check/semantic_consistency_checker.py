"""High-level semantic consistency checker for URL and GitHub targets."""

from __future__ import annotations

from typing import Any, Dict

from semantic_check.consistency_scorer import score_semantic_consistency
from semantic_check.context_extractor import extract_link_context
from semantic_check.evidence_builder import build_github_page_evidence, build_url_page_evidence


def check_url_semantic_consistency(
    *,
    user_query: str,
    answer_text: str,
    url: str,
) -> Dict[str, Any]:
    link_context_data = extract_link_context(answer_text=answer_text, url=url)
    page_evidence = build_url_page_evidence(url)

    scored = score_semantic_consistency(
        query_text=user_query,
        link_context=link_context_data.get("text", ""),
        page_evidence_text=page_evidence.get("text", ""),
        page_evidence_available=bool(page_evidence.get("available")),
        page_evidence_quality=str(page_evidence.get("quality", "none")),
    )

    return {
        "url": url,
        "target_type": "url",
        "link_context": link_context_data,
        "page_evidence": page_evidence,
        "pairwise_consistency": scored["pairwise_consistency"],
        "semantic_label": scored["semantic_label"],
        "confidence": scored["confidence"],
        "signals": scored["signals"],
        "weights": scored["weights"],
        "score": scored["score"],
        # Backward-compatible aliases
        "title_proxy": page_evidence.get("text", ""),
        "query_similarity": scored["pairwise_consistency"]["query_evidence"]["score"],
        "answer_similarity": scored["pairwise_consistency"]["context_evidence"]["score"],
    }


def check_github_semantic_consistency(
    *,
    user_query: str,
    answer_text: str,
    github_item: Dict[str, Any],
) -> Dict[str, Any]:
    link_context_data = extract_link_context(
        answer_text=answer_text,
        github_item=github_item,
        url=str(github_item.get("url") or ""),
    )
    page_evidence = build_github_page_evidence(github_item)

    scored = score_semantic_consistency(
        query_text=user_query,
        link_context=link_context_data.get("text", ""),
        page_evidence_text=page_evidence.get("text", ""),
        page_evidence_available=bool(page_evidence.get("available")),
        page_evidence_quality=str(page_evidence.get("quality", "none")),
    )

    owner = str(github_item.get("owner") or "").strip()
    repo = str(github_item.get("repo") or "").strip()
    full_name = str(github_item.get("full_name") or "").strip() or (
        f"{owner}/{repo}" if owner and repo else ""
    )

    return {
        "full_name": full_name,
        "target_type": "github_repo",
        "link_context": link_context_data,
        "page_evidence": page_evidence,
        "pairwise_consistency": scored["pairwise_consistency"],
        "semantic_label": scored["semantic_label"],
        "confidence": scored["confidence"],
        "signals": scored["signals"],
        "weights": scored["weights"],
        "score": scored["score"],
        # Backward-compatible alias
        "proxy_text": page_evidence.get("text", ""),
    }
