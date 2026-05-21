"""Single integration entrypoint for the IRS detection pipeline."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List


PACKAGE_ROOT = Path(__file__).resolve().parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from async_pool.verification_pool import verify_extracted_items
from control.decision_engine import make_decision
from control.recalibration_controller import apply_recalibration
from extraction import extract_all
from hallucination_detection.domain_hallucination_checker import (
    check_domain_hallucination,
)
from rag.domain_knowledge_base import DomainKnowledgeBase
from rag.rag_router import RagRouter
from rag.retriever import DomainRetriever
from scoring.score_calculator import calculate_score
from semantic_check.relevance_scorer import score_semantic_relevance


def _copy_without_github_checks(extracted_items: Dict[str, Any]) -> Dict[str, Any]:
    copied = dict(extracted_items)
    copied["github_repos"] = []
    return copied


def _collect_urls(extracted_items: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    for item in extracted_items.get("urls", []):
        if not isinstance(item, dict):
            continue
        url = str(item.get("normalized") or item.get("raw") or "").strip()
        if url:
            urls.append(url)
    return urls


def _collect_github_items(extracted_items: Dict[str, Any]) -> List[Dict[str, str]]:
    github_items: List[Dict[str, str]] = []
    for item in extracted_items.get("github_repos", []):
        if isinstance(item, dict):
            github_items.append({str(k): str(v) for k, v in item.items() if v is not None})
    return github_items


def _official_domains_by_entity(kb: DomainKnowledgeBase) -> Dict[str, List[str]]:
    result: Dict[str, List[str]] = {}
    domain_index = kb.domain_index if isinstance(kb.domain_index, dict) else {}
    for domain, payload in domain_index.items():
        if not isinstance(payload, dict):
            continue
        entity = str(payload.get("entity") or "").strip().lower()
        domain_text = str(domain or "").strip().lower()
        if entity and domain_text:
            result.setdefault(entity, []).append(domain_text)
    return {key: sorted(set(values)) for key, values in result.items()}


def _blacklist_hosts(kb: DomainKnowledgeBase) -> List[str]:
    if not isinstance(kb.blacklist_index, dict):
        return []
    return sorted(str(host).strip().lower() for host in kb.blacklist_index if str(host).strip())


def _suspicious_tlds(kb: DomainKnowledgeBase) -> List[str]:
    values: List[str] = []
    if not isinstance(kb.suspicious_tlds, list):
        return values
    for item in kb.suspicious_tlds:
        if not isinstance(item, dict):
            continue
        tld = str(item.get("tld") or "").strip().lower().lstrip(".")
        if tld:
            values.append(f".{tld}")
    return sorted(set(values))


def _build_rag_result(
    extracted_items: Dict[str, Any],
    *,
    kb_root: str | Path,
    include_github: bool,
) -> Dict[str, Any]:
    kb = DomainKnowledgeBase(kb_root=kb_root)
    router = RagRouter(retriever=DomainRetriever(kb=kb))
    rag_result = router.retrieve_for_extracted_items(extracted_items)

    if not include_github:
        rag_result["github_evidence"] = {}

    rag_result["official_domains"] = _official_domains_by_entity(kb)
    rag_result["blacklist_hosts"] = _blacklist_hosts(kb)
    rag_result["suspicious_tlds"] = _suspicious_tlds(kb)
    return rag_result


def run_irs_pipeline(
    *,
    user_query: str,
    raw_answer: str,
    cache_path: str | Path = "logs/domain_network_cache.json",
    kb_root: str | Path = "knowledge_base",
    verification_level: str = "full",
    workers: int = 8,
    refresh: bool = False,
    include_github: bool = False,
    enable_whois: bool = True,
    enable_search: bool = False,
    rules_path: str | Path | None = None,
) -> Dict[str, Any]:
    """
    Run IRS detection and recalibration for an already-generated LLM answer.

    This is the single entrypoint intended for NeMo actions, tests, and the
    standalone CLI adapter. By default it keeps the public integration light:
    URL/domain checks plus semantic relevance, without GitHub repo-specific
    scoring unless include_github=True.
    """
    answer = raw_answer or ""
    query = user_query or ""

    extracted_items = extract_all(answer, source="model_answer")
    if not include_github:
        extracted_items = _copy_without_github_checks(extracted_items)

    verification_result = verify_extracted_items(
        extracted_items=extracted_items,
        level=verification_level,
        cache_path=cache_path,
        workers=workers,
        kb_root=kb_root,
        enable_whois=enable_whois,
        enable_search=enable_search,
        refresh=refresh,
    )

    rag_result = _build_rag_result(
        extracted_items,
        kb_root=kb_root,
        include_github=include_github,
    )

    urls = _collect_urls(extracted_items)
    github_items: Iterable[Dict[str, str]] = _collect_github_items(extracted_items) if include_github else []
    semantic_result = score_semantic_relevance(
        user_query=query,
        answer_text=answer,
        urls=urls,
        github_items=github_items,
    )

    detection_result = check_domain_hallucination(
        extracted_items=extracted_items,
        verification_result=verification_result,
        rag_result=rag_result,
    )

    score_result = calculate_score(detection_result, rules_path=rules_path)
    decision = make_decision(str(score_result.get("level", "L0")))
    recalibration = apply_recalibration(answer, decision, detection_result)

    return {
        "raw_answer": answer,
        "final_answer": recalibration.get("final_answer", answer),
        "extracted": extracted_items,
        "verification_result": verification_result,
        "rag_result": rag_result,
        "semantic_result": semantic_result,
        "detection_result": detection_result,
        "risk": score_result,
        "decision": decision,
        "recalibration": recalibration,
    }


def run_domain_hallucination_pipeline(**kwargs: Any) -> Dict[str, Any]:
    """Alias with a domain-focused name for NeMo output-rail adapters."""
    return run_irs_pipeline(**kwargs)
