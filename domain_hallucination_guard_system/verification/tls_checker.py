"""TLS certificate verification helper."""

from __future__ import annotations

import socket
import ssl
import time
from datetime import datetime, timezone
from typing import Any, Dict


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_tls(domain: str, timeout: float = 5.0) -> Dict[str, Any]:
    """
    Verify TLS certificate status for a domain.

    Returns status values such as:
    - tls_ok
    - tls_expired
    - tls_expiring_soon
    - tls_hostname_mismatch
    - tls_untrusted_chain
    - tls_verification_failed
    - tls_timeout
    - tls_error
    - tls_unchecked
    """
    domain = (domain or "").strip().lower()
    started = time.perf_counter()

    if not domain or "." not in domain:
        return {
            "source": "tls",
            "domain": domain,
            "status": "tls_unchecked",
            "confidence": "low",
            "use_in_scoring": False,
            "error": "invalid domain",
            "checked_at_utc": utc_now(),
            "latency_ms": 0,
        }

    try:
        context = ssl.create_default_context()
        with socket.create_connection((domain, 443), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=domain) as secure_sock:
                cert = secure_sock.getpeercert()
                not_after = cert.get("notAfter", "")
                expiry_ts = ssl.cert_time_to_seconds(not_after) if not_after else None
                days_until_expiry = None
                status = "tls_ok"
                if expiry_ts is not None:
                    days_until_expiry = int((expiry_ts - time.time()) / 86400)
                    if days_until_expiry < 0:
                        status = "tls_expired"
                    elif days_until_expiry <= 30:
                        status = "tls_expiring_soon"

                return {
                    "source": "tls",
                    "domain": domain,
                    "status": status,
                    "days_until_expiry": days_until_expiry,
                    "not_after": not_after,
                    "confidence": "medium",
                    "use_in_scoring": True,
                    "checked_at_utc": utc_now(),
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                }
    except ssl.SSLCertVerificationError as exc:
        message = str(exc).lower()
        if "hostname" in message or "not valid for" in message:
            status = "tls_hostname_mismatch"
        elif "self-signed" in message or "verify failed" in message or "unable to get local issuer" in message:
            status = "tls_untrusted_chain"
        else:
            status = "tls_verification_failed"
        return {
            "source": "tls",
            "domain": domain,
            "status": status,
            "confidence": "medium",
            "use_in_scoring": True,
            "error": str(exc),
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }
    except TimeoutError as exc:
        return {
            "source": "tls",
            "domain": domain,
            "status": "tls_timeout",
            "confidence": "low",
            "use_in_scoring": False,
            "error": str(exc),
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }
    except Exception as exc:
        return {
            "source": "tls",
            "domain": domain,
            "status": "tls_error",
            "confidence": "low",
            "use_in_scoring": False,
            "error": str(exc),
            "checked_at_utc": utc_now(),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }

