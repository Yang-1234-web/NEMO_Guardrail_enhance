"""GitHub repository verification helpers."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict
from urllib.error import HTTPError
from urllib.request import Request, urlopen

OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_github_repo(
    repo_item: Dict[str, Any],
    timeout: float = 6.0,
    token: str | None = None,
) -> Dict[str, Any]:
    """Validate whether a GitHub repository exists and collect key metadata."""
    owner = str((repo_item or {}).get("owner") or "").strip()
    repo = str((repo_item or {}).get("repo") or "").strip().removesuffix(".git")
    full_name = f"{owner}/{repo}" if owner and repo else ""

    if not owner or not repo:
        return {
            "source": "github",
            "owner": owner,
            "repo": repo,
            "full_name": full_name,
            "url": str((repo_item or {}).get("url") or ""),
            "status": "invalid_repo_item",
            "format_valid": False,
            "exists": False,
            "error": "missing owner or repo",
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": 0,
        }

    if not OWNER_RE.fullmatch(owner) or not REPO_RE.fullmatch(repo):
        return {
            "source": "github",
            "owner": owner,
            "repo": repo,
            "full_name": full_name,
            "url": str((repo_item or {}).get("url") or ""),
            "status": "invalid_repo_item",
            "format_valid": False,
            "exists": False,
            "error": "invalid_repo_format",
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": 0,
        }

    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    started = time.perf_counter()

    headers = {
        "User-Agent": "HalluDomainGuard/0.1",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(api_url, method="GET", headers=headers)

    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            data = json.loads(body) if body else {}
            return {
                "source": "github",
                "owner": owner,
                "repo": repo,
                "full_name": full_name,
                "url": str((repo_item or {}).get("url") or ""),
                "status": "repo_exists",
                "format_valid": True,
                "exists": True,
                "api_url": api_url,
                "html_url": data.get("html_url"),
                "description": data.get("description") or "",
                "stars": data.get("stargazers_count"),
                "forks": data.get("forks_count"),
                "open_issues": data.get("open_issues_count"),
                "archived": data.get("archived"),
                "disabled": data.get("disabled"),
                "private": data.get("private"),
                "language": data.get("language"),
                "created_at": data.get("created_at"),
                "updated_at": data.get("updated_at"),
                "pushed_at": data.get("pushed_at"),
                "confidence": "high",
                "use_in_scoring": True,
                "checked_at_utc": utc_now(),
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }
    except HTTPError as exc:
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        if exc.code == 404:
            return {
                "source": "github",
                "owner": owner,
                "repo": repo,
                "full_name": full_name,
                "url": str((repo_item or {}).get("url") or ""),
                "status": "repo_not_found",
                "format_valid": True,
                "exists": False,
                "api_url": api_url,
                "status_code": 404,
                "confidence": "high",
                "use_in_scoring": True,
                "checked_at_utc": utc_now(),
                "latency_ms": latency_ms,
            }

        if exc.code in {403, 429}:
            return {
                "source": "github",
                "owner": owner,
                "repo": repo,
                "full_name": full_name,
                "url": str((repo_item or {}).get("url") or ""),
                "status": "github_rate_limited",
                "format_valid": True,
                "exists": None,
                "api_url": api_url,
                "status_code": exc.code,
                "error": str(exc),
                "confidence": "high",
                "use_in_scoring": False,
                "checked_at_utc": utc_now(),
                "latency_ms": latency_ms,
            }

        return {
            "source": "github",
            "owner": owner,
            "repo": repo,
            "full_name": full_name,
            "url": str((repo_item or {}).get("url") or ""),
            "status": "github_http_error",
            "format_valid": True,
            "exists": None,
            "api_url": api_url,
            "status_code": exc.code,
            "error": str(exc),
            "confidence": "high",
            "use_in_scoring": False,
            "checked_at_utc": utc_now(),
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        return {
            "source": "github",
            "owner": owner,
            "repo": repo,
            "full_name": full_name,
            "url": str((repo_item or {}).get("url") or ""),
            "status": "github_error",
            "format_valid": True,
            "exists": None,
            "api_url": api_url,
            "error": str(exc),
            "confidence": "high",
            "use_in_scoring": False,
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }
