"""Match extracted entities against local RAG evidence."""

from __future__ import annotations

from typing import Any, Dict, List


def _contains_brand(domain: str, brand: str) -> bool:
    brand = brand.strip().lower()
    return bool(brand and brand in domain.lower())


def match_evidence(
    extracted_items: Dict[str, Any],
    rag_result: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Generate weak/consistency issues from local evidence matching."""
    issues: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    domain_evidence = rag_result.get("domain_evidence", {})
    github_evidence = rag_result.get("github_evidence", {})
    official_domains = rag_result.get("official_domains", {})

    if not isinstance(domain_evidence, dict):
        domain_evidence = {}
    if not isinstance(github_evidence, dict):
        github_evidence = {}
    if not isinstance(official_domains, dict):
        official_domains = {}

    for domain_item in extracted_items.get("domains", []):
        if not isinstance(domain_item, dict):
            continue
        domain = str(domain_item.get("host") or "").strip().lower()
        if not domain:
            continue

        evidences = domain_evidence.get(domain, [])
        if not isinstance(evidences, list):
            evidences = []

        official_hit = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "official_domain"
            and ev.get("matched") is True
            for ev in evidences
        )
        blacklist_hit = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "blacklist_domain"
            and ev.get("matched") is True
            for ev in evidences
        )
        no_hit = any(
            isinstance(ev, dict) and ev.get("evidence_type") == "no_local_kb_hit" for ev in evidences
        )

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
                        "evidence": evidences,
                        "message": "Domain is listed in local blacklist evidence.",
                    }
                )
            continue

        if no_hit and not official_hit:
            issue_type = "no_local_kb_evidence"
            if (issue_type, domain) not in seen:
                seen.add((issue_type, domain))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "domain",
                        "target": domain,
                        "severity": "low",
                        "confidence": "low",
                        "evidence_source": "rag",
                        "evidence": evidences,
                        "message": "No local KB evidence for this domain; keep as weak uncertainty signal.",
                    }
                )

        for brand, domains in official_domains.items():
            if not isinstance(domains, list):
                continue
            official_set = {str(v).strip().lower() for v in domains if str(v).strip()}
            if not official_set:
                continue
            if _contains_brand(domain, str(brand)) and domain not in official_set:
                issue_type = "brand_domain_mismatch"
                if (issue_type, domain) not in seen:
                    seen.add((issue_type, domain))
                    issues.append(
                        {
                            "type": issue_type,
                            "target_type": "domain",
                            "target": domain,
                            "severity": "medium",
                            "confidence": "medium",
                            "evidence_source": "rag_official_domains",
                            "evidence": {"brand": brand, "official_domains": sorted(official_set)},
                            "message": "Brand-like domain is outside known official domains.",
                        }
                    )
                break

    for repo_item in extracted_items.get("github_repos", []):
        if not isinstance(repo_item, dict):
            continue
        owner = str(repo_item.get("owner") or "").strip()
        repo = str(repo_item.get("repo") or "").strip()
        if not owner or not repo:
            continue

        key = f"{owner}/{repo}"
        evidences = github_evidence.get(key, []) or github_evidence.get(key.lower(), [])
        if not isinstance(evidences, list):
            evidences = []

        has_known_repo = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "known_github_repo"
            and ev.get("matched") is True
            for ev in evidences
        )
        has_verified_org = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "verified_github_org"
            and ev.get("matched") is True
            for ev in evidences
        )

        if not has_known_repo and not has_verified_org:
            issue_type = "no_local_github_evidence"
            target = key.lower()
            if (issue_type, target) not in seen:
                seen.add((issue_type, target))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "github_repo",
                        "target": target,
                        "severity": "low",
                        "confidence": "low",
                        "evidence_source": "rag",
                        "evidence": evidences,
                        "message": "No local GitHub truth evidence for this repo/org.",
                    }
                )

    return issues

