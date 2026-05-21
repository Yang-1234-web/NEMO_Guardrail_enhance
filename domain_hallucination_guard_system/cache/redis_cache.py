"""Reserved Redis cache adapter for future versions."""

from __future__ import annotations

from typing import Any, Optional

class RedisCache:
    """V1 placeholder. Redis is intentionally disabled by default."""

    def __init__(self, enabled: bool = False, *args: Any, **kwargs: Any) -> None:
        self.enabled = enabled
        self.client = None

    def is_available(self) -> bool:
        return False

    def get(self, key: str) -> Optional[Any]:
        return None

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        return False

    def delete(self, key: str) -> bool:
        return False

    def clear(self) -> bool:
        return False
