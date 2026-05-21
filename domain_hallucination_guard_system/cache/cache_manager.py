"""Composite cache manager for memory + JSON file cache."""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, Optional

from .memory_cache import MemoryCache
from .redis_cache import RedisCache

DEFAULT_TTL: Dict[str, int] = {
    "dns_resolved": 3600,
    "dns_failed": 600,
    "http_ok": 1800,
    "http_not_found": 600,
    "http_failed": 300,
    "github_exists": 3600,
    "github_not_found": 600,
    "github_rate_limited": 300,
    "default": 600,
}


class CacheManager:
    """Unified cache entrypoint for DNS/HTTP/GitHub verification."""

    def __init__(
        self,
        cache_path: str | Path = "logs/domain_network_cache.json",
        *,
        enable_file_cache: bool = True,
        memory_cache: Optional[MemoryCache] = None,
        redis_cache: Optional[RedisCache] = None,
        default_ttl_seconds: int = DEFAULT_TTL["default"],
    ) -> None:
        self.cache_path = Path(cache_path)
        self.enable_file_cache = enable_file_cache
        self.default_ttl_seconds = max(1, int(default_ttl_seconds))
        self.memory_cache = memory_cache or MemoryCache(default_ttl_seconds=self.default_ttl_seconds)
        self.redis_cache = redis_cache or RedisCache(enabled=False)
        self.file_cache: Dict[str, Dict[str, Any]] = self._empty_cache()
        if self.enable_file_cache:
            self.load()

    @staticmethod
    def _empty_cache() -> Dict[str, Dict[str, Any]]:
        return {"dns": {}, "http": {}, "github": {}}

    @staticmethod
    def _load_json(path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    @staticmethod
    def _dump_json(path: Path, payload: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=str(path.parent)) as tmp:
            json.dump(payload, tmp, ensure_ascii=False, indent=2)
            tmp_path = Path(tmp.name)
        tmp_path.replace(path)

    @staticmethod
    def _clone(value: Any) -> Any:
        return copy.deepcopy(value)

    @staticmethod
    def _without_internal_metadata(value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        return {k: v for k, v in value.items() if not str(k).startswith("_")}

    def load(self) -> Dict[str, Dict[str, Any]]:
        payload = self._load_json(self.cache_path)
        normalized = self._empty_cache()
        for namespace in normalized:
            section = payload.get(namespace)
            if isinstance(section, dict):
                normalized[namespace] = section
        self.file_cache = normalized
        return self.file_cache

    def load_cache(self) -> Dict[str, Dict[str, Any]]:
        """Compatibility alias for migration from old load_cache()."""
        return self.load()

    def save(self) -> None:
        if not self.enable_file_cache:
            return
        self._dump_json(self.cache_path, self.file_cache)

    @staticmethod
    def build_key(kind: str, identifier: str) -> str:
        return f"{kind}:{identifier}"

    def make_key(self, kind: str, identifier: str) -> str:
        namespace = (kind or "").strip().lower()
        target = self._normalize_identifier(namespace, identifier)
        return self.build_key(namespace, target)

    def get(self, kind: str, identifier: str) -> Optional[Any]:
        namespace = (kind or "").strip().lower()
        target = self._normalize_identifier(namespace, identifier)
        key = self.build_key(namespace, target)

        memory_value = self.memory_cache.get(key)
        if memory_value is not None:
            return self._without_internal_metadata(self._clone(memory_value))

        if self.enable_file_cache:
            section = self.file_cache.setdefault(namespace, {})
            value = section.get(target)
            if value is None:
                return None
            if self._is_expired(value):
                section.pop(target, None)
                return None
            self.memory_cache.set(key, self._clone(value), ttl_seconds=self._remaining_ttl(value))
            return self._without_internal_metadata(self._clone(value))

        redis_value = self.redis_cache.get(key)
        if redis_value is not None:
            self.memory_cache.set(key, self._clone(redis_value), ttl_seconds=self.default_ttl_seconds)
            return self._without_internal_metadata(self._clone(redis_value))

        return None

    def set(
        self,
        kind: str,
        identifier: str,
        value: Any,
        ttl_seconds: Optional[int] = None,
    ) -> None:
        namespace = (kind or "").strip().lower()
        target = self._normalize_identifier(namespace, identifier)
        key = self.build_key(namespace, target)
        ttl = self._ttl_for_result(namespace, value, ttl_seconds)
        entry = self._decorate_value(value, ttl)

        self.memory_cache.set(key, self._clone(entry), ttl_seconds=ttl)
        if self.enable_file_cache:
            section = self.file_cache.setdefault(namespace, {})
            section[target] = self._clone(entry)
        self.redis_cache.set(key, self._clone(entry), ttl_seconds=ttl)

    def delete(self, kind: str, identifier: str) -> None:
        namespace = (kind or "").strip().lower()
        target = self._normalize_identifier(namespace, identifier)
        key = self.build_key(namespace, target)
        self.memory_cache.delete(key)
        if self.enable_file_cache:
            self.file_cache.setdefault(namespace, {}).pop(target, None)
        self.redis_cache.delete(key)

    def clear(self) -> None:
        self.memory_cache.clear()
        if self.enable_file_cache:
            self.file_cache = self._empty_cache()
        self.redis_cache.clear()

    def get_dns(self, domain: str) -> Optional[Any]:
        return self.get("dns", domain)

    def set_dns(self, domain: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        self.set("dns", domain, value, ttl_seconds=ttl_seconds)

    def get_http(self, url_or_domain: str) -> Optional[Any]:
        return self.get("http", url_or_domain)

    def set_http(self, url_or_domain: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        self.set("http", url_or_domain, value, ttl_seconds=ttl_seconds)

    def get_github(self, owner: str, repo: Optional[str] = None) -> Optional[Any]:
        target = owner if repo is None else f"{owner}/{repo}"
        return self.get("github", target)

    def set_github(
        self,
        owner: str,
        repo: Optional[str],
        value: Any,
        ttl_seconds: Optional[int] = None,
    ) -> None:
        target = owner if repo is None else f"{owner}/{repo}"
        self.set("github", target, value, ttl_seconds=ttl_seconds)

    @staticmethod
    def _normalize_identifier(namespace: str, identifier: str) -> str:
        _ = namespace
        return str(identifier or "").strip().lower()

    @staticmethod
    def _is_expired(value: Any) -> bool:
        if not isinstance(value, dict):
            return False
        cached_at = value.get("_cached_at")
        ttl = value.get("_ttl_seconds")
        if cached_at is None or ttl is None:
            return False
        try:
            return time.time() > float(cached_at) + float(ttl)
        except (TypeError, ValueError):
            return False

    def _remaining_ttl(self, value: Any) -> int:
        if not isinstance(value, dict):
            return self.default_ttl_seconds
        cached_at = value.get("_cached_at")
        ttl = value.get("_ttl_seconds")
        if cached_at is None or ttl is None:
            return self.default_ttl_seconds
        try:
            remaining = int(float(cached_at) + float(ttl) - time.time())
        except (TypeError, ValueError):
            return self.default_ttl_seconds
        return max(1, remaining)

    @staticmethod
    def _decorate_value(value: Any, ttl_seconds: int) -> Any:
        if not isinstance(value, dict):
            return value
        payload = dict(value)
        payload["_cached_at"] = time.time()
        payload["_ttl_seconds"] = int(ttl_seconds)
        return payload

    def _ttl_for_result(self, namespace: str, value: Any, explicit_ttl: Optional[int] = None) -> int:
        if explicit_ttl is not None:
            return max(1, int(explicit_ttl))
        if not isinstance(value, dict):
            return self.default_ttl_seconds

        if namespace == "dns":
            return DEFAULT_TTL["dns_resolved"] if bool(value.get("resolves")) else DEFAULT_TTL["dns_failed"]

        if namespace == "http":
            status_code = value.get("status_code")
            if bool(value.get("reachable")) and status_code in {200, 301, 302}:
                return DEFAULT_TTL["http_ok"]
            if status_code in {404, 410}:
                return DEFAULT_TTL["http_not_found"]
            return DEFAULT_TTL["http_failed"]

        if namespace == "github":
            status = str(value.get("status", "")).lower()
            if status == "repo_exists":
                return DEFAULT_TTL["github_exists"]
            if status == "repo_not_found":
                return DEFAULT_TTL["github_not_found"]
            if status == "github_rate_limited" or "rate" in status:
                return DEFAULT_TTL["github_rate_limited"]
            return self.default_ttl_seconds

        return self.default_ttl_seconds
