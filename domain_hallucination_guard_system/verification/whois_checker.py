"""WHOIS checker with graceful degradation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_date(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, list) and value:
        return _parse_date(value[0])
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value))
    except Exception:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def check_whois(domain: str, timeout: float = 6.0) -> Dict[str, Any]:
    """Check basic WHOIS metadata and flag very recent registrations."""
    _ = timeout
    domain = (domain or "").strip().lower()
    if not domain:
        return {
            "source": "whois",
            "domain": domain,
            "status": "invalid_domain",
            "enabled": False,
            "error": "invalid domain",
            "confidence": "low",
            "use_in_scoring": False,
            "checked_at_utc": utc_now(),
        }

    try:
        import whois  # type: ignore[import-not-found]

        data = whois.whois(domain)
        created = _parse_date(getattr(data, "creation_date", None))
        expires = _parse_date(getattr(data, "expiration_date", None))

        age_days = None
        is_recent = None
        if created is not None:
            age_days = (datetime.now(timezone.utc) - created).days
            is_recent = age_days < 30

        return {
            "source": "whois",
            "domain": domain,
            "status": "ok",
            "enabled": True,
            "registrar": getattr(data, "registrar", None),
            "created_at": created.isoformat() if created else None,
            "expires_at": expires.isoformat() if expires else None,
            "age_days": age_days,
            "is_recent_domain": is_recent,
            "risk_hint": "recent_domain" if is_recent else None,
            "confidence": "low",
            "use_in_scoring": True,
            "checked_at_utc": utc_now(),
        }
    except Exception as exc:
        return {
            "source": "whois",
            "domain": domain,
            "status": "whois_error",
            "enabled": False,
            "error": str(exc),
            "confidence": "low",
            "use_in_scoring": False,
            "checked_at_utc": utc_now(),
        }
