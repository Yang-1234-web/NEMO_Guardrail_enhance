"""DNS verification helpers."""

from __future__ import annotations

import ipaddress
import socket
import time
from datetime import datetime, timezone
from typing import Any, Dict


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resolve_domain(domain: str, timeout: float = 4.0) -> Dict[str, Any]:
    """Resolve DNS records for a domain and summarize address quality."""
    domain = (domain or "").strip().lower()
    started = time.perf_counter()

    if not domain or "." not in domain:
        return {
            "source": "dns",
            "domain": domain,
            "status": "invalid_domain",
            "resolves": False,
            "addresses": [],
            "public_address_count": 0,
            "error": "invalid domain",
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": 0,
        }

    try:
        infos = socket.getaddrinfo(
            domain,
            443,
            proto=socket.IPPROTO_TCP,
        )

        addresses = sorted({info[4][0] for info in infos})
        public_addresses = []

        for address in addresses:
            try:
                ip = ipaddress.ip_address(address)
                if not (
                    ip.is_private
                    or ip.is_loopback
                    or ip.is_link_local
                    or ip.is_reserved
                ):
                    public_addresses.append(address)
            except ValueError:
                public_addresses.append(address)

        status = "resolved" if addresses else "no_data"

        return {
            "source": "dns",
            "domain": domain,
            "status": status,
            "resolves": bool(addresses),
            "addresses": addresses[:10],
            "public_address_count": len(public_addresses),
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }

    except socket.gaierror as exc:
        return {
            "source": "dns",
            "domain": domain,
            "status": "nxdomain_or_no_data",
            "resolves": False,
            "addresses": [],
            "public_address_count": 0,
            "error": str(exc),
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }

    except TimeoutError as exc:
        return {
            "source": "dns",
            "domain": domain,
            "status": "dns_timeout",
            "resolves": False,
            "addresses": [],
            "public_address_count": 0,
            "error": str(exc),
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }

    except Exception as exc:
        return {
            "source": "dns",
            "domain": domain,
            "status": "dns_error",
            "resolves": False,
            "addresses": [],
            "public_address_count": 0,
            "error": str(exc),
            "confidence": "high",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }


def check_dns(domain: str, timeout: float = 4.0) -> Dict[str, Any]:
    """Backward-compatible alias."""
    _ = timeout
    return resolve_domain(domain=domain, timeout=timeout)
