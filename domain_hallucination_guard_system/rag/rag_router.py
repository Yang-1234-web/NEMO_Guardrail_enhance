from __future__ import annotations

from typing import Any, Dict

from .retriever import DomainRetriever


class RagRouter:
    def __init__(self, retriever: DomainRetriever | None = None) -> None:
        self.retriever = retriever or DomainRetriever()

    def retrieve_for_extracted_items(self, extracted_items: Dict[str, Any]) -> Dict[str, Any]:
        domain_evidence: Dict[str, Any] = {}
        github_evidence: Dict[str, Any] = {}

        for item in extracted_items.get("domains", []):
            domain = item.get("host") or item.get("registered_domain")
            if not domain:
                continue
            domain_evidence[domain] = self.retriever.retrieve_domain_evidence(domain)

        for item in extracted_items.get("github_repos", []):
            owner = item.get("owner")
            repo = item.get("repo")
            if not owner or not repo:
                continue
            key = f"{owner}/{repo}"
            github_evidence[key] = self.retriever.retrieve_github_evidence(owner, repo)

        return {
            "domain_evidence": domain_evidence,
            "github_evidence": github_evidence,
        }
