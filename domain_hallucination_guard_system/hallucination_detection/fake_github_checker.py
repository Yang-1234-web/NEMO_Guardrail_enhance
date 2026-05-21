"""Detect likely fabricated or low-trust GitHub repositories."""

from __future__ import annotations

from typing import Any, Dict, List


def _index_github_cache(verification_result: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    cache_map = verification_result.get("cache", {}).get("github", {})
    if isinstance(cache_map, dict) and cache_map:
        return {str(k).lower(): v for k, v in cache_map.items() if isinstance(v, dict)}

    github_results = verification_result.get("github", [])
    indexed: Dict[str, Dict[str, Any]] = {}
    for item in github_results if isinstance(github_results, list) else []:
        if not isinstance(item, dict):
            continue
        owner = str(item.get("owner") or "").strip().lower()
        repo = str(item.get("repo") or "").strip().lower()
        full_name = str(item.get("full_name") or "").strip().lower()
        key = f"{owner}/{repo}" if owner and repo else full_name
        if key:
            indexed[key] = item
    return indexed


def check_fake_github_repos(
    extracted_items: Dict[str, Any],
    verification_result: Dict[str, Any],
    rag_result: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    """Generate issues for non-existent or suspicious GitHub repositories."""
    issues: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    github_cache = _index_github_cache(verification_result)
    rag_result = rag_result or {}
    github_evidence = rag_result.get("github_evidence", {})

    for repo_item in extracted_items.get("github_repos", []):
        if not isinstance(repo_item, dict):
            continue
        owner = str(repo_item.get("owner") or "").strip()
        repo = str(repo_item.get("repo") or "").strip()
        if not owner or not repo:
            continue

        key = f"{owner.lower()}/{repo.lower()}"
        github = github_cache.get(key, {})
        status = str(github.get("status", "unchecked")).strip().lower()

        if status == "repo_not_found":
            issue_type = "fake_github_repo"
            if (issue_type, key) not in seen:
                seen.add((issue_type, key))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "github_repo",
                        "target": key,
                        "severity": "high",
                        "confidence": "high",
                        "evidence_source": "github",
                        "evidence": github,
                        "message": "GitHub repository does not exist; likely fabricated reference.",
                    }
                )
            continue

        if status == "github_rate_limited":
            issue_type = "github_unverified_due_to_rate_limit"
            if (issue_type, key) not in seen:
                seen.add((issue_type, key))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "github_repo",
                        "target": key,
                        "severity": "low",
                        "confidence": "low",
                        "evidence_source": "github",
                        "evidence": github,
                        "message": "GitHub API rate-limited; repository authenticity is unverified.",
                    }
                )
            continue

        if status != "repo_exists":
            continue

        weak_signals: List[str] = []
        stars = github.get("stars")
        forks = github.get("forks")
        description = str(github.get("description") or "").strip()
        archived = bool(github.get("archived"))

        if stars == 0:
            weak_signals.append("zero_star")
        if forks == 0:
            weak_signals.append("zero_fork")
        if not description:
            weak_signals.append("empty_description")
        if archived:
            weak_signals.append("archived_repo")

        local_evidence = []
        if isinstance(github_evidence, dict):
            local_evidence = github_evidence.get(f"{owner}/{repo}", []) or github_evidence.get(key, [])
        has_known_repo = any(
            isinstance(ev, dict)
            and ev.get("evidence_type") == "known_github_repo"
            and ev.get("matched") is True
            for ev in local_evidence
        )

        if len(weak_signals) >= 3 and not has_known_repo:
            issue_type = "low_trust_github_repo"
            if (issue_type, key) not in seen:
                seen.add((issue_type, key))
                issues.append(
                    {
                        "type": issue_type,
                        "target_type": "github_repo",
                        "target": key,
                        "severity": "medium",
                        "confidence": "medium",
                        "evidence_source": "github",
                        "evidence": github,
                        "signals": weak_signals,
                        "message": "Repository exists but appears low-trust based on weak activity signals.",
                    }
                )

    return issues
