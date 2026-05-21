"""In-memory cache with TTL support."""

from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from time import monotonic
from typing import Any, Dict, Optional


@dataclass
class CacheEntry:
    value: Any
    expires_at: float


class MemoryCache:
    """Thread-safe enough for single-process pipeline usage."""

    def __init__(self, default_ttl_seconds: int = 300) -> None:
        self.default_ttl_seconds = max(1, int(default_ttl_seconds))
        self._store: Dict[str, CacheEntry] = {}
        self._lock = RLock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if monotonic() > entry.expires_at:
                self._store.pop(key, None)
                return None
            return entry.value

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        ttl = self.default_ttl_seconds if ttl_seconds is None else max(1, int(ttl_seconds))
        with self._lock:
            self._store[key] = CacheEntry(value=value, expires_at=monotonic() + float(ttl))

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        now = monotonic()
        result: Dict[str, Dict[str, Any]] = {}
        with self._lock:
            for key, entry in list(self._store.items()):
                if now > entry.expires_at:
                    self._store.pop(key, None)
                    continue
                result[key] = {
                    "value": entry.value,
                    "expires_at": entry.expires_at,
                }
        return result
