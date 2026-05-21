"""Aggregate semantic relevance scoring."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from semantic_check.semantic_consistency_checker import (
    check_github_semantic_consistency,
    check_url_semantic_consistency,
)


def _average(values: List[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / float(len(values))


def score_semantic_relevance(
    *,
    user_query: str,
    answer_text: str,
    urls: Iterable[str],
    github_items: Iterable[Dict[str, str]],
    low_relevance_threshold: float = 0.12,
) -> Dict[str, Any]:
    """Compute semantic signals with evidence-strength-aware consistency labels."""
    url_checks = [
        check_url_semantic_consistency(
            user_query=user_query,
            answer_text=answer_text,
            url=url,
        )
        for url in urls
    ]
    github_checks = [
        check_github_semantic_consistency(
            user_query=user_query,
            answer_text=answer_text,
            github_item=item,
        )
        for item in github_items
    ]

    url_scores = [item["score"] for item in url_checks]
    github_scores = [item["score"] for item in github_checks]
    url_average = _average(url_scores)
    github_average = _average(github_scores)

    # Keep legacy overall_relevance semantics while preserving URL/GitHub balance.
    overall = round((url_average * 0.7 + github_average * 0.3), 4)

    all_checks: List[Dict[str, Any]] = [*url_checks, *github_checks]
    primary_scores = [
        float(item.get("pairwise_consistency", {}).get("query_context", {}).get("score", 0.0))
        for item in all_checks
    ]
    auxiliary_scores: List[float] = []
    for item in all_checks:
        pairwise = item.get("pairwise_consistency", {})
        auxiliary_scores.append(float(pairwise.get("context_evidence", {}).get("score", 0.0)))
        auxiliary_scores.append(float(pairwise.get("query_evidence", {}).get("score", 0.0)))
    primary_average = _average(primary_scores)
    auxiliary_average = _average(auxiliary_scores)

    low_relevance_urls = [
        item["url"]
        for item in url_checks
        if (
            item.get("score", 0.0) < low_relevance_threshold
            or item.get("semantic_label") in {"semantic_mismatch_suspected", "semantic_irrelevant_suspected"}
        )
    ]

    label_counter: Dict[str, int] = {}
    for item in all_checks:
        label = str(item.get("semantic_label") or "semantic_unknown")
        label_counter[label] = label_counter.get(label, 0) + 1

    suspected_count = sum(
        label_counter.get(label, 0)
        for label in ("semantic_mismatch_suspected", "semantic_irrelevant_suspected")
    )
    unknown_count = label_counter.get("semantic_unknown", 0)
    supported_count = label_counter.get("semantic_supported", 0)
    partial_count = label_counter.get("semantic_partially_supported", 0)

    final_semantic_label = "semantic_unknown"
    if all_checks:
        if suspected_count > 0:
            final_semantic_label = "semantic_mismatch_suspected"
        elif supported_count == len(all_checks):
            final_semantic_label = "semantic_supported"
        elif supported_count + partial_count > 0:
            final_semantic_label = "semantic_partially_supported"
        elif unknown_count == len(all_checks):
            final_semantic_label = "semantic_unknown"

    return {
        "summary": {
            "overall_relevance": overall,
            "url_relevance_average": round(url_average, 4),
            "github_relevance_average": round(github_average, 4),
            "primary_relevance_average": round(primary_average, 4),
            "auxiliary_relevance_average": round(auxiliary_average, 4),
            "low_relevance_threshold": low_relevance_threshold,
            "low_relevance_urls": low_relevance_urls,
            "semantic_label": final_semantic_label,
            "semantic_label_counts": label_counter,
        },
        "url_checks": url_checks,
        "github_checks": github_checks,
    }
