from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlparse


GITHUB_RESERVED_PATHS = {
    "features",
    "topics",
    "search",
    "marketplace",
    "pricing",
    "login",
    "signup",
    "explore",
    "collections",
    "events",
    "sponsors",
    "about",
    "enterprise",
    "customer-stories",
    "readme",
    "trending",
    "new",
    "organizations",
}


def is_github_host(host: str) -> bool:
    return host.lower() in {"github.com", "www.github.com"}


def parse_github_url(url: str, source: str = "model_answer") -> Optional[Dict[str, Any]]:
    """
    解析 GitHub 仓库链接。

    支持：
    - https://github.com/openai/evals
    - https://github.com/openai/evals/tree/main/examples
    - https://github.com/openai/evals/blob/main/README.md
    - github.com/openai/evals 需要在 url_extractor 中先被标准化
    """
    if not url:
        return None

    parsed = urlparse(url)

    if not is_github_host(parsed.hostname or ""):
        return None

    parts = [p for p in parsed.path.split("/") if p]

    if len(parts) < 2:
        return None

    owner = parts[0]
    repo = parts[1].removesuffix(".git")

    if owner.lower() in GITHUB_RESERVED_PATHS:
        return None

    link_type = "repo"
    branch = None
    inner_path = None

    if len(parts) >= 4 and parts[2] in {"tree", "blob"}:
        link_type = parts[2]
        branch = parts[3]
        inner_path = "/".join(parts[4:]) if len(parts) > 4 else None

    elif len(parts) >= 3 and parts[2] in {"issues", "pull", "releases", "wiki"}:
        link_type = parts[2]
        inner_path = "/".join(parts[3:]) if len(parts) > 3 else None

    return {
        "platform": "github",
        "url": url,
        "owner": owner,
        "repo": repo,
        "full_name": f"{owner}/{repo}",
        "branch": branch,
        "path": inner_path,
        "link_type": link_type,
        "source": source,
    }


def extract_github_repos(
    urls: Sequence[Dict[str, Any]],
    source: str = "model_answer",
) -> List[Dict[str, Any]]:
    """
    从 url_extractor.py 的 URL 结果中识别 GitHub 仓库。
    """
    results: List[Dict[str, Any]] = []
    seen = set()

    for item in urls:
        normalized_url = item.get("normalized") or ""

        parsed = parse_github_url(
            normalized_url,
            source=item.get("source", source),
        )

        if not parsed:
            continue

        key = (
            parsed["owner"].lower(),
            parsed["repo"].lower(),
            parsed["link_type"],
            parsed.get("branch") or "",
            parsed.get("path") or "",
        )
        if key in seen:
            continue

        seen.add(key)
        results.append(parsed)

    return results
