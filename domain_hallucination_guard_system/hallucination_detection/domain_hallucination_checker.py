"""Main entrypoint for runtime domain hallucination issue detection."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List

from .evidence_matcher import match_evidence
from .fabricated_url_checker import check_fabricated_urls
from .fake_github_checker import check_fake_github_repos
from .phishing_like_checker import check_phishing_like_domains

_SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "none": 0}
_CONFIDENCE_ORDER = {"high": 3, "medium": 2, "low": 1}


def _build_extracted_items_from_legacy_args(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    urls = kwargs.get("urls", []) or []
    domains = kwargs.get("domains", []) or []
    github_items = kwargs.get("github_items", []) or []

    url_items = []
    for raw in urls:
        text = str(raw or "").strip()
        if not text:
            continue
        host = ""
        lowered = text.lower()
        if lowered.startswith("http://") or lowered.startswith("https://"):
            try:
                from urllib.parse import urlparse

                host = str(urlparse(text).hostname or "").lower()
            except Exception:
                host = ""
        url_items.append({"raw": text, "normalized": text, "host": host})

    domain_items = []
    for raw in domains:
        text = str(raw or "").strip().lower()
        if text:
            domain_items.append({"host": text})

    github_repo_items = []
    for item in github_items:
        if not isinstance(item, dict):
            continue
        owner = str(item.get("owner") or "").strip()
        repo = str(item.get("repo") or "").strip()
        if owner and repo:
            github_repo_items.append({"owner": owner, "repo": repo, "url": item.get("url", "")})

    return {
        "urls": url_items,
        "domains": domain_items,
        "github_repos": github_repo_items,
    }


def check_domain_hallucination(
    extracted_items: Dict[str, Any] | None = None,
    verification_result: Dict[str, Any] | None = None,
    rag_result: Dict[str, Any] | None = None,
    **legacy_kwargs: Any,
) -> Dict[str, Any]:
    """
    Aggregate runtime evidence into normalized issues.

    Preferred call:
      check_domain_hallucination(extracted_items=..., verification_result=..., rag_result=...)

    Backward-compat call (legacy):
      check_domain_hallucination(urls=..., domains=..., github_items=..., verification_result=...)
    """
    if not isinstance(extracted_items, dict):
        extracted_items = _build_extracted_items_from_legacy_args(legacy_kwargs)

    verification_result = verification_result or {}
    rag_result = _normalize_rag_result(rag_result or {})

    issues: List[Dict[str, Any]] = []

    issues.extend(
        check_fabricated_urls(
            extracted_items=extracted_items,
            verification_result=verification_result,
        )
    )
    issues.extend(
        check_fake_github_repos(
            extracted_items=extracted_items,
            verification_result=verification_result,
            rag_result=rag_result,
        )
    )
    issues.extend(
        check_phishing_like_domains(
            extracted_items=extracted_items,
            verification_result=verification_result,
            rag_result=rag_result,
        )
    )
    issues.extend(
        match_evidence(
            extracted_items=extracted_items,
            rag_result=rag_result,
        )
    )

    deduped_issues = _deduplicate_issues(issues)

    return {
        "has_issues": bool(deduped_issues),
        "issues": deduped_issues,
        "issue_summary": _summarize_issues(deduped_issues),
    }


def _normalize_rag_result(rag_result: Dict[str, Any]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = {
        "domain_evidence": {},
        "github_evidence": {},
        "official_domains": {},
        "blacklist_hosts": [],
        "suspicious_tlds": [],
    }

    domain_evidence = rag_result.get("domain_evidence", {})
    if isinstance(domain_evidence, dict):
        for key, value in domain_evidence.items():
            k = str(key or "").strip().lower()
            if not k or not isinstance(value, list):
                continue
            normalized["domain_evidence"][k] = [v for v in value if isinstance(v, dict)]

    github_evidence = rag_result.get("github_evidence", {})
    if isinstance(github_evidence, dict):
        for key, value in github_evidence.items():
            k = str(key or "").strip().lower()
            if not k or not isinstance(value, list):
                continue
            normalized["github_evidence"][k] = [v for v in value if isinstance(v, dict)]

    official_domains = rag_result.get("official_domains", {})
    if isinstance(official_domains, dict):
        for brand, domains in official_domains.items():
            if not isinstance(domains, list):
                continue
            normalized["official_domains"][str(brand).strip().lower()] = [
                str(d).strip().lower() for d in domains if str(d).strip()
            ]

    def _host_item_to_text(item: Any) -> str:
        if isinstance(item, dict):
            value = item.get("domain") or item.get("host") or ""
            return str(value).strip().lower()
        return str(item).strip().lower()

    blacklist_hosts = rag_result.get("blacklist_hosts", []) or rag_result.get("blacklist", [])
    if isinstance(blacklist_hosts, (list, tuple, set)):
        normalized["blacklist_hosts"] = sorted(
            {
                _host_item_to_text(item)
                for item in blacklist_hosts
                if _host_item_to_text(item)
            }
        )

    suspicious_tlds = rag_result.get("suspicious_tlds", []) or rag_result.get("suspicious_tld", [])
    if isinstance(suspicious_tlds, (list, tuple, set)):
        normalized["suspicious_tlds"] = sorted(
            {
                f".{str(t).strip().lower().lstrip('.')}"
                for t in suspicious_tlds
                if str(t).strip()
            }
        )

    return normalized


def _deduplicate_issues(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[tuple[str, str, str], Dict[str, Any]] = {}
    ordered_keys: List[tuple[str, str, str]] = []

    for issue in issues:
        issue_type = str(issue.get("type") or "unknown")
        target = str(issue.get("target") or "")
        evidence_source = str(issue.get("evidence_source") or "")
        key = (issue_type, target, evidence_source)

        if key not in merged:
            merged[key] = dict(issue)
            ordered_keys.append(key)
            continue

        current = merged[key]
        new_sev = str(issue.get("severity") or "low")
        old_sev = str(current.get("severity") or "low")
        if _SEVERITY_ORDER.get(new_sev, 0) > _SEVERITY_ORDER.get(old_sev, 0):
            current["severity"] = new_sev

        new_conf = str(issue.get("confidence") or "low")
        old_conf = str(current.get("confidence") or "low")
        if _CONFIDENCE_ORDER.get(new_conf, 0) > _CONFIDENCE_ORDER.get(old_conf, 0):
            current["confidence"] = new_conf

        old_signals = current.get("signals", [])
        new_signals = issue.get("signals", [])
        if isinstance(old_signals, list) and isinstance(new_signals, list):
            current["signals"] = list(dict.fromkeys([*old_signals, *new_signals]))

        old_message = str(current.get("message") or "").strip()
        new_message = str(issue.get("message") or "").strip()
        if new_message and new_message != old_message:
            current["message"] = f"{old_message} | {new_message}" if old_message else new_message

    return [merged[key] for key in ordered_keys]


def _summarize_issues(issues: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_type = Counter(issue.get("type", "unknown") for issue in issues)
    by_severity = Counter(issue.get("severity", "unknown") for issue in issues)

    highest_severity = "none"
    order = _SEVERITY_ORDER
    for severity in by_severity:
        if order.get(severity, 0) > order.get(highest_severity, 0):
            highest_severity = severity

    return {
        "total": len(issues),
        "by_type": dict(by_type),
        "by_severity": dict(by_severity),
        "highest_severity": highest_severity,
    }
