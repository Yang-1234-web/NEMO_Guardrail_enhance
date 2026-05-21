# Cache Module (V1)

## Goal

V1 cache architecture is:

- `ThreadPoolExecutor + MemoryCache + JSON file cache`
- Redis is **not enabled** in V1 (placeholder only).

Main value:

- avoid repeated DNS / HTTP / GitHub requests
- reduce network overhead and GitHub API rate-limit risk
- improve rerun stability and reduce evaluation time

## Files

- `memory_cache.py`
  - in-process TTL cache
  - supports `get/set/delete/clear/snapshot`
- `cache_manager.py`
  - unified cache interface
  - manages memory cache + JSON file cache
  - handles key normalization, TTL, load/save, and namespace APIs
- `redis_cache.py`
  - V1 placeholder (`enabled=False`)
- `__init__.py`
  - exports `MemoryCache`, `RedisCache`, `CacheManager`

## Cache Namespaces

- `dns`
- `http`
- `github`

JSON file default path:

- `logs/domain_network_cache.json`

If cache file is missing, invalid, or broken, manager falls back to:

```json
{
  "dns": {},
  "http": {},
  "github": {}
}
```

## TTL Strategy

- DNS resolved: `3600s`
- DNS failed/NXDOMAIN: `600s`
- HTTP 200/301/302: `1800s`
- HTTP 404/410: `600s`
- HTTP timeout/error: `300s`
- GitHub repo exists: `3600s`
- GitHub repo not found: `600s`
- GitHub rate-limited: `300s`
- default: `600s`

Each cached dict value is decorated with:

- `_cached_at`
- `_ttl_seconds`

These are used for expiration checks across process restarts.

## Usage

```python
from cache.cache_manager import CacheManager

cache = CacheManager(cache_path="logs/domain_network_cache.json")

dns = cache.get_dns("openai.com")
if dns is None:
    result = {"domain": "openai.com", "resolves": True, "error": None}
    cache.set_dns("openai.com", result)

cache.save()
```

## Integration Notes

`verification_pool.py` uses cache in V1 style:

- missing check: `cache_manager.get_*() is None`
- write-back: `cache_manager.set_*()`
- persistence: stage-level `cache_manager.save()`

No scoring/evaluation logic is moved into this module.
