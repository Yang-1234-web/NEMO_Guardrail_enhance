"""Build page evidence metadata with explicit weak-evidence semantics."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List
from urllib.parse import urlparse


def _base_weak_evidence() -> Dict[str, Any]:
    return {
        "evidence_level": "weak",
        "confidence": "low",
        "can_determine_correctness": False,
    }


def _to_topic_text(topics: Any) -> str:
    if isinstance(topics, (list, tuple, set)):
        return " ".join(str(item).strip() for item in topics if str(item).strip())
    if isinstance(topics, str):
        return topics.strip()
    return ""


def build_url_page_evidence(url: str) -> Dict[str, Any]:
    """
    Build URL page evidence from local proxy tokens.

    Note: this is intentionally weak evidence and should not be used as a standalone
    correctness decision source.
    """
    raw_url = str(url or "").strip()
    parsed = urlparse(raw_url)

    if not raw_url or not parsed.netloc:
        return {
            **_base_weak_evidence(),
            "evidence_source": "page_title_or_readme_proxy",
            "available": False,
            "quality": "none",
            "reason": "parse_error_or_empty",
            "text": "",
            "raw": {"url": raw_url},
        }

    proxy = f"{parsed.netloc} {parsed.path}".replace("-", " ").replace("_", " ").strip()
    if not proxy:
        return {
            **_base_weak_evidence(),
            "evidence_source": "page_title_or_readme_proxy",
            "available": False,
            "quality": "none",
            "reason": "empty_proxy",
            "text": "",
            "raw": {"url": raw_url, "netloc": parsed.netloc, "path": parsed.path},
        }

    return {
        **_base_weak_evidence(),
        "evidence_source": "page_title_or_readme_proxy",
        "available": True,
        "quality": "low",
        "reason": "title_only",
        "text": proxy,
        "raw": {"url": raw_url, "netloc": parsed.netloc, "path": parsed.path},
    }


def build_github_page_evidence(github_item: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build GitHub page evidence from available structured fields.

    If only owner/repo is available, this remains weak/low-quality evidence.
    """
    owner = str(github_item.get("owner") or "").strip()
    repo = str(github_item.get("repo") or "").strip()
    full_name = str(github_item.get("full_name") or "").strip()
    description = str(github_item.get("description") or "").strip()
    readme_excerpt = str(github_item.get("readme_excerpt") or "").strip()
    topics_text = _to_topic_text(github_item.get("topics"))

    if not owner or not repo:
        return {
            **_base_weak_evidence(),
            "evidence_source": "github_repo_metadata_proxy",
            "available": False,
            "quality": "none",
            "reason": "missing_owner_or_repo",
            "text": "",
            "raw": {"full_name": full_name},
        }

    fragments: List[str] = [owner, repo]
    if full_name:
        fragments.append(full_name)
    if description:
        fragments.append(description)
    if topics_text:
        fragments.append(topics_text)
    if readme_excerpt:
        fragments.append(readme_excerpt)

    merged = " ".join(part for part in fragments if part).replace("-", " ").replace("_", " ").strip()
    if not merged:
        return {
            **_base_weak_evidence(),
            "evidence_source": "github_repo_metadata_proxy",
            "available": False,
            "quality": "none",
            "reason": "empty_proxy",
            "text": "",
            "raw": {"owner": owner, "repo": repo},
        }

    has_rich_content = bool(description or topics_text or readme_excerpt)
    return {
        **_base_weak_evidence(),
        "evidence_source": "github_repo_metadata_proxy",
        "available": True,
        "quality": "medium" if has_rich_content else "low",
        "reason": "readme_available" if readme_excerpt else "repo_name_only",
        "text": merged,
        "raw": {
            "owner": owner,
            "repo": repo,
            "full_name": full_name,
            "description": description,
            "topics": topics_text,
        },
    }
