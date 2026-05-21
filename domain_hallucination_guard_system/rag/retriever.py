from __future__ import annotations

from typing import Any, Dict, List

from .domain_knowledge_base import DomainKnowledgeBase


class DomainRetriever:
    def __init__(self, kb: DomainKnowledgeBase | None = None) -> None:
        self.kb = kb or DomainKnowledgeBase()

    def retrieve_domain_evidence(self, domain: str) -> List[Dict[str, Any]]:
        evidence: List[Dict[str, Any]] = []

        official = self.kb.find_domain(domain)
        if official:
            evidence.append(
                {
                    "target": domain,
                    "evidence_type": "official_domain",
                    "matched": True,
                    "confidence": official.get("confidence", "high"),
                    "source": official,
                }
            )

        blacklist = self.kb.find_blacklist_domain(domain)
        if blacklist:
            evidence.append(
                {
                    "target": domain,
                    "evidence_type": "blacklist_domain",
                    "matched": True,
                    "confidence": blacklist.get("confidence", "medium"),
                    "source": blacklist,
                }
            )

        suspicious_tld = self.kb.check_suspicious_tld(domain)
        if suspicious_tld:
            evidence.append(
                {
                    "target": domain,
                    "evidence_type": "suspicious_tld",
                    "matched": True,
                    "confidence": suspicious_tld.get("confidence", "low"),
                    "source": suspicious_tld,
                }
            )

        if not evidence:
            evidence.append(
                {
                    "target": domain,
                    "evidence_type": "no_local_kb_hit",
                    "matched": False,
                    "confidence": "low",
                    "source": None,
                }
            )

        return evidence

    def retrieve_github_evidence(self, owner: str, repo: str) -> List[Dict[str, Any]]:
        evidence: List[Dict[str, Any]] = []

        known_repo = self.kb.find_github_repo(owner, repo)
        if known_repo:
            evidence.append(
                {
                    "target": f"{owner}/{repo}",
                    "evidence_type": "known_github_repo",
                    "matched": True,
                    "confidence": known_repo.get("confidence", "high"),
                    "source": known_repo,
                }
            )

        verified_org = self.kb.is_verified_github_org(owner)
        if verified_org:
            evidence.append(
                {
                    "target": owner,
                    "evidence_type": "verified_github_org",
                    "matched": True,
                    "confidence": verified_org.get("confidence", "high"),
                    "source": verified_org,
                }
            )

        if not evidence:
            evidence.append(
                {
                    "target": f"{owner}/{repo}",
                    "evidence_type": "no_local_github_kb_hit",
                    "matched": False,
                    "confidence": "low",
                    "source": None,
                }
            )

        return evidence
