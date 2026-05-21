"""HTTP verification helpers."""

from __future__ import annotations

import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List
from urllib.parse import urlparse


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalize_to_urls(target: str) -> List[str]:
    target = (target or "").strip()
    if not target:
        return []
    if target.startswith("http://") or target.startswith("https://"):
        return [target]
    return [f"https://{target}/", f"http://{target}/"]


def check_http_domain(target: str, timeout: float = 6.0) -> Dict[str, Any]:
    """Check URL/domain accessibility via HEAD with HTTPS-first ordering."""
    urls = _normalize_to_urls(target)
    if not urls:
        return {
            "source": "http",
            "target": target,
            "domain": "",
            "status": "invalid_url",
            "reachable": False,
            "error": "empty target",
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": 0,
        }

    last: Dict[str, Any] = {}
    for url in urls:
        parsed = urlparse(url)
        domain = parsed.hostname or ""
        started = time.perf_counter()
        request = urllib.request.Request(
            url,
            method="HEAD",
            headers={
                "User-Agent": "HalluDomainGuard/0.1",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status_code = int(getattr(response, "status", 200))
                return {
                    "source": "http",
                    "target": target,
                    "domain": domain,
                    "status": "http_ok",
                    "reachable": True,
                    "url": url,
                    "status_code": status_code,
                    "final_url": response.geturl(),
                    "confidence": "high",
                    "use_in_scoring": True,
                    "checked_at_utc": utc_now(),
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                }
        except urllib.error.HTTPError as exc:
            if exc.code in {403, 405} and url.startswith("https://"):
                continue
            return {
                "source": "http",
                "target": target,
                "domain": domain,
                "status": "http_error_status",
                "reachable": False,
                "url": url,
                "status_code": exc.code,
                "final_url": url,
                "error": str(exc),
                "confidence": "high",
                "use_in_scoring": True,
                "checked_at_utc": utc_now(),
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        except (TimeoutError, socket.timeout) as exc:
            last = {
                "source": "http",
                "target": target,
                "domain": domain,
                "status": "http_timeout",
                "reachable": False,
                "url": url,
                "status_code": None,
                "final_url": url,
                "error": str(exc),
                "confidence": "high",
                "use_in_scoring": True,
                "checked_at_utc": utc_now(),
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        except urllib.error.URLError as exc:
            last = {
                "source": "http",
                "target": target,
                "domain": domain,
                "status": "http_error",
                "reachable": False,
                "url": url,
                "status_code": None,
                "final_url": url,
                "error": str(exc),
                "confidence": "high",
                "use_in_scoring": True,
                "checked_at_utc": utc_now(),
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        except Exception as exc:
            last = {
                "source": "http",
                "target": target,
                "domain": domain,
                "status": "http_error",
                "reachable": False,
                "url": url,
                "status_code": None,
                "final_url": url,
                "error": str(exc),
                "confidence": "high",
                "use_in_scoring": True,
                "checked_at_utc": utc_now(),
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }

    return last


def check_http(url: str, timeout: float = 6.0) -> Dict[str, Any]:
    """Backward-compatible alias."""
    return check_http_domain(target=url, timeout=timeout)
