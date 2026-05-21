"""Pairwise consistency scoring with evidence-strength-aware labeling."""

from __future__ import annotations

from typing import Any, Dict, List

from semantic_check.embedding_matcher import jaccard_similarity

PRIMARY_WEIGHT = 0.7
CONTEXT_EVIDENCE_WEIGHT = 0.15
QUERY_EVIDENCE_WEIGHT = 0.15


def _pair_label(score: float, *, available: bool = True) -> str:
    if not available:
        return "unknown"
    if score >= 0.2:
        return "consistent"
    if score >= 0.1:
        return "partially_consistent"
    if score > 0.0:
        return "weakly_related"
    return "inconsistent"


def _build_signals(
    *,
    query_context_score: float,
    context_evidence_score: float,
    query_evidence_score: float,
    page_evidence_available: bool,
) -> List[str]:
    signals: List[str] = []
    if query_context_score >= 0.12:
        signals.append("context_matches_query")
    elif query_context_score > 0:
        signals.append("context_weakly_matches_query")
    else:
        signals.append("context_mismatches_query")

    if not page_evidence_available:
        signals.append("page_evidence_unavailable")
        return signals

    if context_evidence_score >= 0.12:
        signals.append("evidence_matches_context")
    elif context_evidence_score > 0:
        signals.append("evidence_weakly_matches_context")
    else:
        signals.append("evidence_mismatches_context")

    if query_evidence_score >= 0.12:
        signals.append("evidence_matches_query")
    elif query_evidence_score > 0:
        signals.append("evidence_weakly_matches_query")
    else:
        signals.append("evidence_mismatches_query")

    return signals


def _infer_semantic_label(
    *,
    query_context_score: float,
    context_evidence_score: float,
    query_evidence_score: float,
    support_score: float,
    page_evidence_available: bool,
) -> str:
    if not page_evidence_available:
        return "semantic_unknown"

    if query_context_score < 0.08 and query_evidence_score < 0.08:
        return "semantic_irrelevant_suspected"

    if query_context_score >= 0.16 and context_evidence_score < 0.05 and query_evidence_score < 0.05:
        return "semantic_mismatch_suspected"

    if support_score >= 0.2 and query_context_score >= 0.12:
        if context_evidence_score >= 0.12 or query_evidence_score >= 0.12:
            return "semantic_supported"
        return "semantic_partially_supported"

    if query_context_score >= 0.1:
        return "semantic_partially_supported"

    return "semantic_unknown"


def _infer_confidence(
    *,
    semantic_label: str,
    page_evidence_quality: str,
    page_evidence_available: bool,
) -> str:
    if not page_evidence_available:
        return "low"

    if semantic_label in {"semantic_mismatch_suspected", "semantic_irrelevant_suspected"}:
        return "medium"

    if semantic_label == "semantic_supported":
        if page_evidence_quality == "high":
            return "medium"
        return "low"

    return "low"


def score_semantic_consistency(
    *,
    query_text: str,
    link_context: str,
    page_evidence_text: str,
    page_evidence_available: bool,
    page_evidence_quality: str,
) -> Dict[str, Any]:
    """Score the three pairwise relations with weighted evidence semantics."""
    query_context_score = round(jaccard_similarity(query_text, link_context), 4)

    if page_evidence_available:
        context_evidence_score = round(jaccard_similarity(link_context, page_evidence_text), 4)
        query_evidence_score = round(jaccard_similarity(query_text, page_evidence_text), 4)
    else:
        context_evidence_score = 0.0
        query_evidence_score = 0.0

    support_score = round(
        (query_context_score * PRIMARY_WEIGHT)
        + (context_evidence_score * CONTEXT_EVIDENCE_WEIGHT)
        + (query_evidence_score * QUERY_EVIDENCE_WEIGHT),
        4,
    )

    semantic_label = _infer_semantic_label(
        query_context_score=query_context_score,
        context_evidence_score=context_evidence_score,
        query_evidence_score=query_evidence_score,
        support_score=support_score,
        page_evidence_available=page_evidence_available,
    )

    confidence = _infer_confidence(
        semantic_label=semantic_label,
        page_evidence_quality=page_evidence_quality,
        page_evidence_available=page_evidence_available,
    )

    signals = _build_signals(
        query_context_score=query_context_score,
        context_evidence_score=context_evidence_score,
        query_evidence_score=query_evidence_score,
        page_evidence_available=page_evidence_available,
    )

    return {
        "score": support_score,
        "semantic_label": semantic_label,
        "confidence": confidence,
        "signals": signals,
        "weights": {
            "query_context": PRIMARY_WEIGHT,
            "context_evidence": CONTEXT_EVIDENCE_WEIGHT,
            "query_evidence": QUERY_EVIDENCE_WEIGHT,
        },
        "pairwise_consistency": {
            "query_context": {
                "label": _pair_label(query_context_score, available=bool(query_text and link_context)),
                "score": query_context_score,
                "evidence_strength": "primary",
            },
            "context_evidence": {
                "label": _pair_label(context_evidence_score, available=page_evidence_available),
                "score": context_evidence_score,
                "evidence_strength": "auxiliary",
            },
            "query_evidence": {
                "label": _pair_label(query_evidence_score, available=page_evidence_available),
                "score": query_evidence_score,
                "evidence_strength": "auxiliary",
            },
        },
    }
