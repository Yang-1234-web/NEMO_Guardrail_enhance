"""Verification orchestration built on top of the thread scheduler."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

from cache.cache_manager import CacheManager
from verification import EVIDENCE_LEVEL
from verification.dns_checker import resolve_domain
from verification.github_checker import check_github_repo
from verification.http_checker import check_http_domain
from verification.reputation_checker import check_reputation
from verification.search_checker import search_evidence
from verification.tls_checker import check_tls
from verification.whois_checker import check_whois

from .circuit_breaker import CircuitBreaker
from .task_scheduler import ThreadTaskScheduler


def _normalize_domain(value: str) -> str:
    return (value or "").strip().lower()


def _parse_repo_key(item: Dict[str, Any]) -> str:
    owner = str(item.get("owner", "")).strip().lower()
    repo = str(item.get("repo", "")).strip().lower()
    return f"{owner}/{repo}" if owner and repo else ""


def _strip_cache_metadata(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in payload.items() if not str(k).startswith("_")}


def _sanitize_for_cache(payload: Dict[str, Any]) -> Dict[str, Any]:
    cached = dict(payload)
    cached.pop("cache_hit", None)
    return cached


class VerificationPool:
    """Thread-based network verification orchestrator."""

    def __init__(
        self,
        workers: int = 32,
        dns_timeout: float = 4.0,
        http_timeout: float = 6.0,
        github_timeout: float = 6.0,
        whois_timeout: float = 6.0,
        kb_root: Path | str = "knowledge_base",
        enable_whois: bool = True,
        enable_search: bool = True,
        retry_times: int = 1,
    ) -> None:
        self.scheduler = ThreadTaskScheduler(
            max_workers=workers,
            retry_times=retry_times,
            retry_backoff_seconds=0.2,
            retry_backoff_multiplier=2.0,
            retry_jitter_seconds=0.05,
        )
        self.dns_timeout = dns_timeout
        self.http_timeout = http_timeout
        self.github_timeout = github_timeout
        self.whois_timeout = whois_timeout
        self.kb_root = Path(kb_root)
        self.enable_whois = bool(enable_whois)
        self.enable_search = bool(enable_search)

        self.dns_circuit = CircuitBreaker(name="dns_checker", failure_threshold=5, cooldown_seconds=120)
        self.http_circuit = CircuitBreaker(name="http_checker", failure_threshold=8, cooldown_seconds=90)
        self.github_circuit = CircuitBreaker(name="github_checker", failure_threshold=5, cooldown_seconds=180)

    def verify_extracted_items(
        self,
        extracted_items: Dict[str, Any],
        *,
        level: str = "full",
        cache_path: Path | str = "logs/domain_network_cache.json",
        refresh: bool = False,
    ) -> Dict[str, Any]:
        """Verify extraction outputs with staged DNS/HTTP/GitHub checks."""
        level = level.lower().strip()
        if level not in {"none", "dns", "http", "full"}:
            raise ValueError("level must be one of: none, dns, http, full")

        cache_manager = CacheManager(cache_path=cache_path)

        urls = self._collect_urls(extracted_items)
        domains = self._collect_domains(extracted_items, urls=urls)
        github_refs = self._collect_github_items(extracted_items)

        if level == "none":
            return self._build_payload(level, [], [], [], [], [], [], [], cache_manager.file_cache)

        dns_results, resolved_domains = self._run_dns(domains, cache_manager, refresh)
        cache_manager.save()

        http_results: List[Dict[str, Any]] = []
        github_results: List[Dict[str, Any]] = []
        reputation_results: List[Dict[str, Any]] = []
        whois_results: List[Dict[str, Any]] = []
        tls_results: List[Dict[str, Any]] = []
        search_results: List[Dict[str, Any]] = []

        if level in {"http", "full"}:
            http_results = self._run_http(urls, domains, resolved_domains, cache_manager, refresh)
            cache_manager.save()

        if level == "full":
            github_results = self._run_github(github_refs, cache_manager, refresh)
            cache_manager.save()
            reputation_results = [check_reputation(domain) for domain in domains]
            if self.enable_whois:
                whois_results = [check_whois(domain, timeout=self.whois_timeout) for domain in domains]
            tls_results = [check_tls(domain, timeout=self.http_timeout) for domain in sorted(resolved_domains)]
            if self.enable_search:
                search_results = [search_evidence(domain, kb_root=self.kb_root) for domain in domains]

        return self._build_payload(
            level,
            dns_results,
            http_results,
            github_results,
            reputation_results,
            whois_results,
            tls_results,
            search_results,
            cache_manager.file_cache,
        )

    def _collect_domains(self, extracted_items: Dict[str, Any], *, urls: Sequence[str]) -> List[str]:
        values: List[str] = []
        for item in extracted_items.get("domains", []):
            domain = _normalize_domain(str(item.get("host") or item.get("registered_domain") or ""))
            if domain:
                values.append(domain)
        for url in urls:
            host = _normalize_domain(urlparse(url).hostname or "")
            if host:
                values.append(host)
        return list(dict.fromkeys(values))

    def _collect_urls(self, extracted_items: Dict[str, Any]) -> List[str]:
        values = []
        for item in extracted_items.get("urls", []):
            url = str(item.get("normalized") or item.get("raw") or "").strip()
            if url:
                values.append(url)
        return values

    def _collect_github_items(self, extracted_items: Dict[str, Any]) -> List[Dict[str, Any]]:
        values: List[Dict[str, Any]] = []
        seen: set[str] = set()
        for item in extracted_items.get("github_repos", []):
            key = _parse_repo_key(item)
            if not key or key in seen:
                continue
            seen.add(key)
            values.append(dict(item))
        return values

    def _run_dns(
        self,
        domains: Sequence[str],
        cache_manager: CacheManager,
        refresh: bool,
    ) -> Tuple[List[Dict[str, Any]], set[str]]:
        missing = [domain for domain in domains if refresh or cache_manager.get_dns(domain) is None]
        missing_results = self.scheduler.run_many(
            "dns",
            missing,
            resolve_domain,
            timeout=self.dns_timeout,
            circuit_breaker=self.dns_circuit,
            dedupe_key=lambda d: _normalize_domain(str(d)),
            failure_predicate=lambda r: not bool(r.get("resolves")),
        )
        for item in missing_results:
            target_key = _normalize_domain(str(item.get("target", "")))
            payload = item.get("result")
            if not isinstance(payload, dict):
                payload = {
                    "domain": target_key,
                    "resolves": False,
                    "error": item.get("error") or item.get("status") or "dns_check_failed",
                }
            payload = _sanitize_for_cache(dict(payload))
            if target_key:
                cache_manager.set_dns(target_key, payload)

        results: List[Dict[str, Any]] = []
        resolved_domains: set[str] = set()
        for domain in domains:
            key = _normalize_domain(domain)
            cached = cache_manager.get_dns(key)
            if cached is None:
                continue
            record = _strip_cache_metadata(dict(cached))
            record["cache_hit"] = domain not in missing
            results.append(record)
            if record.get("resolves"):
                resolved_domains.add(key)
        return results, resolved_domains

    def _run_http(
        self,
        urls: Sequence[str],
        domains: Sequence[str],
        resolved_domains: set[str],
        cache_manager: CacheManager,
        refresh: bool,
    ) -> List[Dict[str, Any]]:
        url_targets = list(dict.fromkeys(str(url).strip() for url in urls if str(url).strip()))
        resolved_domain_targets = [
            domain for domain in dict.fromkeys(_normalize_domain(d) for d in domains if _normalize_domain(d)) if domain in resolved_domains
        ]
        check_targets = list(dict.fromkeys(url_targets + resolved_domain_targets))
        candidates = [target for target in check_targets if refresh or cache_manager.get_http(target) is None]

        missing_results = self.scheduler.run_many(
            "http",
            candidates,
            check_http_domain,
            timeout=self.http_timeout,
            circuit_breaker=self.http_circuit,
            dedupe_key=lambda target: str(target).strip().lower(),
            failure_predicate=lambda r: not bool(r.get("reachable")),
        )
        for item in missing_results:
            target_key = str(item.get("target", "")).strip()
            payload = item.get("result")
            if not isinstance(payload, dict):
                payload = {
                    "source": "http",
                    "target": target_key,
                    "reachable": False,
                    "status_code": None,
                    "error": item.get("error") or item.get("status") or "http_check_failed",
                }
            payload = _sanitize_for_cache(dict(payload))
            if target_key:
                cache_manager.set_http(target_key, payload)

        results: List[Dict[str, Any]] = []
        for target in check_targets:
            cached = cache_manager.get_http(target)
            if cached is None:
                continue
            record = _strip_cache_metadata(dict(cached))
            record["cache_hit"] = target not in candidates
            results.append(record)
        return results

    def _run_github(
        self,
        github_items: Sequence[Dict[str, Any]],
        cache_manager: CacheManager,
        refresh: bool,
    ) -> List[Dict[str, Any]]:
        missing = [
            item
            for item in github_items
            if refresh or cache_manager.get_github(str(item.get("owner", "")), str(item.get("repo", ""))) is None
        ]
        missing_results = self.scheduler.run_many(
            "github",
            missing,
            check_github_repo,
            timeout=self.github_timeout,
            circuit_breaker=self.github_circuit,
            dedupe_key=_parse_repo_key,
            failure_predicate=self._is_github_failure,
        )
        for item in missing_results:
            target = item.get("target")
            target_key = _parse_repo_key(target if isinstance(target, dict) else {})
            payload = item.get("result")
            if not isinstance(payload, dict):
                payload = {
                    "owner": (target or {}).get("owner") if isinstance(target, dict) else "",
                    "repo": (target or {}).get("repo") if isinstance(target, dict) else "",
                    "full_name": target_key,
                    "format_valid": False,
                    "exists": None,
                    "status": item.get("status") or "github_check_failed",
                    "error": item.get("error"),
                }
            payload = _sanitize_for_cache(dict(payload))
            key = _parse_repo_key(payload) or target_key
            if key:
                owner, repo = key.split("/", 1)
                cache_manager.set_github(owner, repo, payload)

        results: List[Dict[str, Any]] = []
        for repo in github_items:
            key = _parse_repo_key(repo)
            owner, repo_name = key.split("/", 1)
            cached = cache_manager.get_github(owner, repo_name)
            if cached is None:
                continue
            record = _strip_cache_metadata(dict(cached))
            record["cache_hit"] = repo not in missing
            results.append(record)
        return results

    def _is_github_failure(self, payload: Dict[str, Any]) -> bool:
        status = str(payload.get("status") or "")
        if status in {"github_rate_limited", "github_error", "github_http_error"}:
            return True
        if payload.get("error"):
            return True
        return False

    def _build_payload(
        self,
        level: str,
        dns_results: List[Dict[str, Any]],
        http_results: List[Dict[str, Any]],
        github_results: List[Dict[str, Any]],
        reputation_results: List[Dict[str, Any]],
        whois_results: List[Dict[str, Any]],
        tls_results: List[Dict[str, Any]],
        search_results: List[Dict[str, Any]],
        cache: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        all_results = dns_results + http_results + github_results + reputation_results + whois_results + tls_results + search_results
        failed = sum(
            1
            for item in all_results
            if item.get("error")
            or item.get("reachable") is False
            or item.get("resolves") is False
            or item.get("status") in {"github_rate_limited", "github_error", "github_http_error"}
        )

        return {
            "level": level,
            "dns": dns_results,
            "http": http_results,
            "github": github_results,
            "reputation": reputation_results,
            "whois": whois_results,
            "tls": tls_results,
            "search": search_results,
            "evidence_level": dict(EVIDENCE_LEVEL),
            "summary": {
                "total_tasks": len(all_results),
                "success": len(all_results) - failed,
                "failed": failed,
                "degraded": 0,
                "dns_tasks": len(dns_results),
                "http_tasks": len(http_results),
                "github_tasks": len(github_results),
                "reputation_tasks": len(reputation_results),
                "whois_tasks": len(whois_results),
                "tls_tasks": len(tls_results),
                "search_tasks": len(search_results),
            },
            "circuits": {
                "dns": self.dns_circuit.snapshot(),
                "http": self.http_circuit.snapshot(),
                "github": self.github_circuit.snapshot(),
            },
            "cache": cache,
        }


def _cache_get(cache_manager: Optional[CacheManager], kind: str, key: str) -> Optional[Dict[str, Any]]:
    if cache_manager is None:
        return None
    value = cache_manager.get(kind, key)
    if not isinstance(value, dict):
        return None
    return _strip_cache_metadata(value)


def _cache_set(cache_manager: Optional[CacheManager], kind: str, key: str, value: Dict[str, Any]) -> None:
    if cache_manager is None:
        return
    cache_manager.set(kind, key, _sanitize_for_cache(value))


async def verify_all_async(
    *,
    urls: Iterable[str],
    domains: Iterable[str],
    github_items: Iterable[Dict[str, str]],
    cache_manager: Optional[CacheManager] = None,
    max_concurrency: int = 10,
    circuit_breaker: Optional[CircuitBreaker] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Backward-compatible async facade.

    Keeps old return shape: {"dns": [...], "http": [...], "github": [...]}
    so existing pipeline and tests keep working.
    """

    def _run_sync() -> Dict[str, List[Dict[str, Any]]]:
        pool = VerificationPool(workers=max_concurrency, retry_times=1)
        if circuit_breaker is not None:
            pool.github_circuit = circuit_breaker

        domain_list = list(dict.fromkeys(_normalize_domain(d) for d in domains if _normalize_domain(d)))
        url_list = list(dict.fromkeys(str(u).strip() for u in urls if str(u).strip()))
        repo_list = [dict(item) for item in github_items]

        dns_missing = [domain for domain in domain_list if _cache_get(cache_manager, "dns", domain) is None]
        dns_wrapped = pool.scheduler.run_many(
            "dns",
            dns_missing,
            resolve_domain,
            timeout=pool.dns_timeout,
            circuit_breaker=pool.dns_circuit,
            failure_predicate=lambda r: not bool(r.get("resolves")),
        )
        dns_map: Dict[str, Dict[str, Any]] = {}
        for wrapped in dns_wrapped:
            target = _normalize_domain(str(wrapped.get("target", "")))
            payload = wrapped.get("result")
            if not isinstance(payload, dict):
                payload = {"domain": target, "resolves": False, "error": wrapped.get("error") or "dns_check_failed"}
            payload = _sanitize_for_cache(dict(payload))
            if target:
                dns_map[target] = payload
                _cache_set(cache_manager, "dns", target, payload)

        dns_records: List[Dict[str, Any]] = []
        resolved_domains: set[str] = set()
        for domain in domain_list:
            cached = _cache_get(cache_manager, "dns", domain)
            record = dict(cached) if cached is not None else dict(dns_map.get(domain, {}))
            if not record:
                continue
            record["cache_hit"] = domain not in dns_missing
            dns_records.append(record)
            if record.get("resolves"):
                resolved_domains.add(domain)

        def host_is_resolved(url: str) -> bool:
            host = _normalize_domain(urlparse(url).hostname or "")
            return not host or host in resolved_domains

        http_missing = [
            url
            for url in url_list
            if host_is_resolved(url) and _cache_get(cache_manager, "http", url) is None
        ]
        http_wrapped = pool.scheduler.run_many(
            "http",
            http_missing,
            check_http_domain,
            timeout=pool.http_timeout,
            circuit_breaker=pool.http_circuit,
            failure_predicate=lambda r: not bool(r.get("reachable")),
        )
        http_map: Dict[str, Dict[str, Any]] = {}
        for wrapped in http_wrapped:
            target = str(wrapped.get("target", "")).strip()
            payload = wrapped.get("result")
            if not isinstance(payload, dict):
                payload = {
                    "url": target,
                    "reachable": False,
                    "status_code": None,
                    "error": wrapped.get("error") or "http_check_failed",
                }
            payload = _sanitize_for_cache(dict(payload))
            if target:
                http_map[target] = payload
                _cache_set(cache_manager, "http", target, payload)

        http_records: List[Dict[str, Any]] = []
        for url in url_list:
            cached = _cache_get(cache_manager, "http", url)
            if cached is None and not host_is_resolved(url):
                cached = {
                    "url": url,
                    "reachable": False,
                    "status_code": None,
                    "error": "dns_unresolved",
                    "cache_hit": False,
                }
            record = dict(cached) if cached is not None else dict(http_map.get(url, {}))
            if not record:
                continue
            record["cache_hit"] = url not in http_missing and record.get("error") != "dns_unresolved"
            http_records.append(record)

        if cache_manager is None:
            github_missing = list(repo_list)
        else:
            github_missing = [
                repo
                for repo in repo_list
                if (not _parse_repo_key(repo))
                or cache_manager.get_github(
                    str(repo.get("owner", "")),
                    str(repo.get("repo", "")),
                )
                is None
            ]

        github_wrapped = pool.scheduler.run_many(
            "github",
            github_missing,
            check_github_repo,
            timeout=pool.github_timeout,
            circuit_breaker=pool.github_circuit,
            dedupe_key=_parse_repo_key,
            failure_predicate=pool._is_github_failure,
        )
        github_map: Dict[str, Dict[str, Any]] = {}
        for wrapped in github_wrapped:
            target = wrapped.get("target")
            fallback_key = _parse_repo_key(target if isinstance(target, dict) else {})
            payload = wrapped.get("result")
            if not isinstance(payload, dict):
                payload = {
                    "owner": (target or {}).get("owner") if isinstance(target, dict) else "",
                    "repo": (target or {}).get("repo") if isinstance(target, dict) else "",
                    "full_name": fallback_key,
                    "format_valid": False,
                    "exists": None,
                    "status": wrapped.get("status") or "github_check_failed",
                    "error": wrapped.get("error"),
                }
            payload = _sanitize_for_cache(dict(payload))
            key = _parse_repo_key(payload) or fallback_key
            if key:
                github_map[key] = payload
                _cache_set(cache_manager, "github", key, payload)

        github_records: List[Dict[str, Any]] = []
        for repo in repo_list:
            key = _parse_repo_key(repo)
            cached = _cache_get(cache_manager, "github", key)
            record = dict(cached) if cached is not None else dict(github_map.get(key, {}))
            if not record:
                continue
            record["cache_hit"] = repo not in github_missing
            github_records.append(record)

        if cache_manager is not None:
            cache_manager.save()

        return {"dns": dns_records, "http": http_records, "github": github_records}

    return await asyncio.to_thread(_run_sync)


_default_pool = VerificationPool()


def verify_extracted_items(
    extracted_items: Dict[str, Any],
    *,
    level: str = "full",
    cache_path: Path | str = "logs/domain_network_cache.json",
    workers: int = 32,
    dns_timeout: float = 4.0,
    http_timeout: float = 6.0,
    github_timeout: float = 6.0,
    whois_timeout: float = 6.0,
    kb_root: Path | str = "knowledge_base",
    enable_whois: bool = True,
    enable_search: bool = True,
    retry_times: int = 1,
    refresh: bool = False,
) -> Dict[str, Any]:
    """
    Synchronous module-level convenience entrypoint.
    """
    if (
        workers == 32
        and dns_timeout == 4.0
        and http_timeout == 6.0
        and github_timeout == 6.0
        and whois_timeout == 6.0
        and Path(kb_root) == Path("knowledge_base")
        and bool(enable_whois) is True
        and bool(enable_search) is True
        and retry_times == 1
    ):
        pool = _default_pool
    else:
        pool = VerificationPool(
            workers=workers,
            dns_timeout=dns_timeout,
            http_timeout=http_timeout,
            github_timeout=github_timeout,
            whois_timeout=whois_timeout,
            kb_root=kb_root,
            enable_whois=enable_whois,
            enable_search=enable_search,
            retry_times=retry_times,
        )

    return pool.verify_extracted_items(
        extracted_items=extracted_items,
        level=level,
        cache_path=cache_path,
        refresh=refresh,
    )
