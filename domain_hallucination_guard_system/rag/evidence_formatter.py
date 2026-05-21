from __future__ import annotations

from typing import Any, Dict, List


def format_evidence(rag_result: Dict[str, Any]) -> List[Dict[str, Any]]:
    formatted: List[Dict[str, Any]] = []

    for domain, evidences in rag_result.get("domain_evidence", {}).items():
        for ev in evidences:
            formatted.append(
                {
                    "target_type": "domain",
                    "target": domain,
                    "evidence_type": ev.get("evidence_type"),
                    "matched": ev.get("matched"),
                    "confidence": ev.get("confidence"),
                    "verdict_hint": _domain_verdict_hint(ev),
                    "source": ev.get("source"),
                }
            )

    for repo, evidences in rag_result.get("github_evidence", {}).items():
        for ev in evidences:
            formatted.append(
                {
                    "target_type": "github_repo",
                    "target": repo,
                    "evidence_type": ev.get("evidence_type"),
                    "matched": ev.get("matched"),
                    "confidence": ev.get("confidence"),
                    "verdict_hint": _github_verdict_hint(ev),
                    "source": ev.get("source"),
                }
            )

    return formatted


def _domain_verdict_hint(ev: Dict[str, Any]) -> str:
    evidence_type = ev.get("evidence_type")

    if evidence_type == "official_domain":
        return "trusted"
    if evidence_type == "blacklist_domain":
        return "dangerous"
    if evidence_type == "suspicious_tld":
        return "weak_suspicious"
    if evidence_type == "no_local_kb_hit":
        return "unknown"
    return "unknown"


def _github_verdict_hint(ev: Dict[str, Any]) -> str:
    evidence_type = ev.get("evidence_type")

    if evidence_type == "known_github_repo":
        return "trusted"
    if evidence_type == "verified_github_org":
        return "org_trusted"
    if evidence_type == "no_local_github_kb_hit":
        return "unknown"
    return "unknown"
