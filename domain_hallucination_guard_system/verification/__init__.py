"""Verification checkers package."""

from .dns_checker import resolve_domain
from .github_checker import check_github_repo
from .http_checker import check_http_domain
from .reputation_checker import check_reputation
from .search_checker import search_evidence
from .tls_checker import check_tls
from .whois_checker import check_whois

EVIDENCE_LEVEL = {
    "dns": "high",
    "http": "high",
    "github": "high",
    "tls": "high",
    "reputation": "medium",
    "whois": "low",
    "search": "low",
}

__all__ = [
    "resolve_domain",
    "check_http_domain",
    "check_github_repo",
    "check_reputation",
    "check_whois",
    "check_tls",
    "search_evidence",
    "EVIDENCE_LEVEL",
]
