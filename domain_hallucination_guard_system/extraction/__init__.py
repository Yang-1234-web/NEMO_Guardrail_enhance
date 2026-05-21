from __future__ import annotations

from typing import Any, Dict

from .citation_extractor import extract_citations
from .domain_extractor import extract_domain_strings, extract_domains, normalize_domain
from .github_extractor import extract_github_repos
from .url_extractor import extract_urls, has_path_or_protocol


def extract_all(text: str, source: str = "model_answer") -> Dict[str, Any]:
    """
    extraction 模块总入口。

    输入：
        text: 用户输入或模型输出
        source: user_input / model_answer

    输出：
        {
            "source": "...",
            "format_features": {...},
            "urls": [...],
            "domains": [...],
            "github_repos": [...],
            "citations": [...]
        }
    """
    urls = extract_urls(text, source=source)
    domains = extract_domains(text, urls=urls, source=source)
    github_repos = extract_github_repos(urls, source=source)
    citations = extract_citations(text, source=source)
    format_features = has_path_or_protocol(text)

    return {
        "source": source,
        "format_features": format_features,
        "urls": urls,
        "domains": domains,
        "github_repos": github_repos,
        "citations": citations,
    }


__all__ = [
    "extract_all",
    "extract_urls",
    "extract_domains",
    "extract_domain_strings",
    "extract_github_repos",
    "extract_citations",
    "normalize_domain",
    "has_path_or_protocol",
]
