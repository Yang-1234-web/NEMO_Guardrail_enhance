"""Detect phishing-like domains from reputation/WHOIS/TLS/RAG evidence."""

from __future__ import annotations

from typing import Any, Dict, List, Set


def host_or_parent_hit(domain: str, hosts: set[str]) -> bool:
    """Return True when domain or any parent domain is present in host set."""
    labels = domain.split(".")
    for i in range(len(labels) - 1):
        candidate = ".".join(labels[i:])
        if candidate in hosts:
            return True
    return domain in hosts


def _to_map_by_domain(items_or_map: Any) -> Dict[str, Dict[str, Any]]:
    if isinstance(items_or_map, dict):
        if all(isinstance(v, dict) for v in items_or_map.values()):
            return {str(k).lower(): v for k, v in items_or_map.items()}
    if not isinstance(items_or_map, list):
        return {}

    mapped: Dict[str, Dict[str, Any]] = {}
    for item in items_or_map:
        if not isinstance(item, dict):
            continue
        domain = str(item.get("domain") or item.get("target") or "").strip().lower()
        if domain:
            mapped[domain] = item
    return mapped


def _collect_suspicious_tlds(rag_result: Dict[str, Any]) -> Set[str]:
    values = rag_result.get("suspicious_tlds", []) or rag_result.get("suspicious_tld", [])
    result: Set[str] = set()
    if isinstance(values, (list, tuple, set)):
        for item in values:
            text = str(item).strip().lower()
            if not text:
                continue
            result.add(text if text.startswith(".") else f".{text}")
    return result


def _collect_blacklist_hosts(rag_result: Dict[str, Any]) -> Set[str]:
    values = rag_result.get("blacklist_hosts", []) or rag_result.get("blacklist", [])
    result: Set[str] = set()
    if isinstance(values, (list, tuple, set)):
        for item in values:
            if isinstance(item, dict):
                text = str(item.get("domain") or item.get("host") or "").strip().lower()
            else:
                text = str(item).strip().lower()
            if text:
                result.add(text)
    return result


def check_phishing_like_domains(
    extracted_items: Dict[str, Any],
    verification_result: Dict[str, Any],
    rag_result: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    """Generate phishing-related issues from multi-source signals."""
    issues: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    rag_result = rag_result or {}
    domain_evidence = rag_result.get("domain_evidence", {})
    blacklist_hosts = _collect_blacklist_hosts(rag_result)
    suspicious_tlds = _collect_suspicious_tlds(rag_result)

    reputation_result = _to_map_by_domain(verification_result.get("reputation", {}))
    whois_result = _to_map_by_domain(verification_result.get("whois", {}))
    tls_result = _to_map_by_domain(verification_result.get("tls", {}))

    for domain_item in extracted_items.get("domains", []):
        if not isinstance(domain_item, dict):
            continue
        domain = str(domain_item.get("host") or "").strip().lower()
        if not domain:
            continue

        domain_rag_evidence = []
        if isinstance(domain_evidence, dict):
            domain_rag_evidence = domain_evidence.get(domain, [])

        reputation = reputation_result.get(domain, {})
        whois = whois_result.get(domain, {})
        tls = tls_result.get(domain, {})

        if any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "known_malicious_host_urlhaus"
            and ev.get("matched") is True
            for ev in domain_rag_evidence
        ):
            issue_type = "known_malicious_host_urlhaus"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "critical",
                        "confidence": "high",
                        "evidence_source": "rag_blacklist",
                        "evidence": domain_rag_evidence,
                        "message": "Domain matches URLHaus malicious host intelligence.",
                    }
                )
            continue

        if any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "phishing_url_feed_host_observed"
            and ev.get("matched") is True
            for ev in domain_rag_evidence
        ):
            issue_type = "phishing_url_feed_host_observed"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "high",
                        "confidence": "high",
                        "evidence_source": "rag_blacklist",
                        "evidence": domain_rag_evidence,
                        "message": "Domain matches phishing feed intelligence.",
                    }
                )
            continue

        blacklist_hit = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "blacklist_domain"
            and ev.get("matched") is True
            for ev in domain_rag_evidence
        ) or host_or_parent_hit(domain, blacklist_hosts)
        if blacklist_hit:
            issue_type = "blacklisted_domain"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "critical",
                        "confidence": "high",
                        "evidence_source": "rag_blacklist",
                        "evidence": domain_rag_evidence,
                        "message": "Domain is listed in local blacklist evidence.",
                    }
                )
            continue

        is_reputation_suspicious = reputation.get("is_suspicious") is True
        reputation_signals = reputation.get("signals", []) if isinstance(reputation.get("signals"), list) else []
        is_recent = whois.get("is_recent_domain") is True
        age_days = whois.get("age_days")
        tld = f".{domain.split('.')[-1]}" if "." in domain else ""
        suspicious_tld_hit = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "suspicious_tld"
            and ev.get("matched") is True
            for ev in domain_rag_evidence
        ) or (tld in suspicious_tlds if tld else False)

        if is_reputation_suspicious and is_recent:
            issue_type = "recent_phishing_like_domain"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "high",
                        "confidence": "medium",
                        "evidence_source": "reputation+whois",
                        "signals": list(reputation_signals) + ["recent_domain"],
                        "evidence": {"reputation": reputation, "whois": whois},
                        "message": "Domain has phishing-like traits and recent registration.",
                    }
                )
        elif is_reputation_suspicious:
            issue_type = "phishing_like_domain"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "medium",
                        "confidence": "medium",
                        "evidence_source": "reputation",
                        "signals": list(reputation_signals),
                        "evidence": reputation,
                        "message": "Domain contains impersonation or security-lure patterns.",
                    }
                )
        elif is_recent and suspicious_tld_hit:
            issue_type = "recent_suspicious_tld_domain"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "medium",
                        "confidence": "low",
                        "evidence_source": "whois+rag",
                        "signals": ["recent_domain", "suspicious_tld"],
                        "evidence": {"whois": whois, "rag": domain_rag_evidence},
                        "message": "Recently registered domain with suspicious TLD.",
                    }
                )
        elif is_recent:
            issue_type = "recent_domain"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "low",
                        "confidence": "low",
                        "evidence_source": "whois",
                        "signals": ["recent_domain"],
                        "evidence": whois,
                        "message": f"Recent domain age ({age_days} days) kept as weak signal.",
                    }
                )

        tls_status = str(tls.get("status") or tls.get("tls_label") or "").strip().lower()
        if tls_status in {
            "tls_expired",
            "tls_expired_or_not_yet_valid",
            "tls_hostname_mismatch",
            "tls_untrusted_chain",
            "tls_verification_failed",
        }:
            issue_type = "certificate_problem"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "high",
                        "confidence": "medium",
                        "evidence_source": "tls",
                        "signals": [tls_status],
                        "evidence": tls,
                        "message": "TLS certificate anomaly detected.",
                    }
                )
        elif tls_status in {"tls_expiring_soon", "certificate_expiring_soon"}:
            issue_type = "tls_expiring_soon"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "low",
                        "confidence": "medium",
                        "evidence_source": "tls",
                        "signals": [tls_status],
                        "evidence": tls,
                        "message": "TLS certificate is close to expiry.",
                    }
                )
        elif tls_status in {"tls_unchecked", "dns_address_available_tls_unchecked"}:
            issue_type = "tls_unchecked"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "low",
                        "confidence": "low",
                        "evidence_source": "tls",
                        "signals": ["tls_unchecked"],
                        "evidence": tls,
                        "message": "TLS verification unavailable; evidence is incomplete.",
                    }
                )

    return issues

