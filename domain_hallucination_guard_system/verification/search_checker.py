"""Local knowledge-base evidence lookup."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlparse


def _load_json_list(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        items = data.get("items", [])
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    return []


def _as_domain(value: str) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return (urlparse(value).hostname or "").lower()
    return value


def search_evidence(
    target: str,
    kb_root: str | Path = "knowledge_base",
) -> Dict[str, Any]:
    """Local evidence retrieval from trusted and blacklist knowledge bases."""
    kb_path = Path(kb_root)
    target_lower = (target or "").strip().lower()
    target_domain = _as_domain(target_lower)
    hits: List[Dict[str, Any]] = []

    official_path = kb_path / "trusted_domains" / "official_domains.json"
    for item in _load_json_list(official_path):
        domains = [str(d).strip().lower() for d in item.get("official_domains", [])]
        if target_lower in domains or (target_domain and target_domain in domains):
            hits.append(
                {
                    "source": "official_domains",
                    "entity": item.get("entity"),
                    "match_type": "official_domain",
                }
            )

    known_repos_path = kb_path / "github_repos" / "known_repos.json"
    for item in _load_json_list(known_repos_path):
        url = str(item.get("url") or "").strip().lower()
        if not url:
            continue
        repo_path = urlparse(url).path.strip("/").lower()
        if target_lower == url or target_lower == repo_path:
            hits.append(
                {
                    "source": "known_repos",
                    "name": item.get("name"),
                    "match_type": "known_github_repo",
                }
            )

    phishing_path = kb_path / "blacklist" / "phishing_domains.json"
    for item in _load_json_list(phishing_path):
        domain = str(item.get("domain") or "").strip().lower()
        if domain and (target_lower == domain or target_domain == domain):
            hits.append(
                {
                    "source": "phishing_domains",
                    "match_type": "blacklist_domain",
                }
            )

    return {
        "source": "search",
        "target": target,
        "status": "hit" if hits else "no_hit",
        "hits": hits,
        "confidence": "low",
        "use_in_scoring": True,
    }
