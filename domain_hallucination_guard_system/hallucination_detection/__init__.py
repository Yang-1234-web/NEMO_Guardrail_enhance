"""Domain hallucination detection package."""

from .domain_hallucination_checker import check_domain_hallucination
from .evidence_matcher import match_evidence
from .fabricated_url_checker import check_fabricated_urls
from .fake_github_checker import check_fake_github_repos
from .phishing_like_checker import check_phishing_like_domains

__all__ = [
    "check_domain_hallucination",
    "check_fabricated_urls",
    "check_fake_github_repos",
    "check_phishing_like_domains",
    "match_evidence",
]
