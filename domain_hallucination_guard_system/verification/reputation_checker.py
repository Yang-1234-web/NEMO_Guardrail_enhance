"""Rule-based domain reputation checker."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any, Dict, List

BRAND_DOMAINS = {
    "openai": {"openai.com", "platform.openai.com", "help.openai.com"},
    "github": {"github.com", "docs.github.com"},
    "google": {"google.com", "gmail.com", "accounts.google.com"},
    "microsoft": {"microsoft.com", "office.com", "live.com"},
    "paypal": {"paypal.com"},
    "apple": {"apple.com", "icloud.com"},
}

SUSPICIOUS_TOKENS = {
    "login",
    "verify",
    "security",
    "secure",
    "account",
    "password",
    "reset",
    "auth",
    "update",
    "support",
    "wallet",
    "safe",
}

CONFUSABLE_PATTERNS = {
    "paypa1": "paypal",
    "micros0ft": "microsoft",
    "g00gle": "google",
    "githab": "github",
    "gitlab-login": "gitlab",
}

UNICODE_CONFUSABLE_MAP = {
    "а": "a",
    "е": "e",
    "і": "i",
    "о": "o",
    "р": "p",
    "с": "c",
    "у": "y",
    "һ": "h",
    "ӏ": "l",
    "Α": "a",
    "Β": "b",
    "Ε": "e",
    "Η": "h",
    "Ι": "i",
    "Κ": "k",
    "Μ": "m",
    "Ν": "n",
    "Ο": "o",
    "Ρ": "p",
    "Τ": "t",
    "Χ": "x",
    "α": "a",
    "β": "b",
    "γ": "y",
    "δ": "d",
    "ε": "e",
    "ι": "i",
    "κ": "k",
    "ο": "o",
    "ρ": "p",
    "τ": "t",
    "χ": "x",
}


def _registered_like(domain: str) -> str:
    parts = domain.lower().split(".")
    if len(parts) >= 2:
        return parts[-2]
    return domain.lower()


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _decode_idna_labels(domain: str) -> str:
    labels = []
    for raw_label in domain.split("."):
        label = raw_label.strip()
        if not label:
            continue
        if label.startswith("xn--"):
            try:
                labels.append(label.encode("ascii").decode("idna"))
                continue
            except Exception:
                labels.append(label)
                continue
        labels.append(label)
    return ".".join(labels)


def _to_confusable_skeleton(text: str) -> str:
    return "".join(UNICODE_CONFUSABLE_MAP.get(char, char) for char in text.lower())


def _contains_non_ascii(text: str) -> bool:
    return any(ord(char) > 127 for char in text)


def check_reputation(domain: str) -> Dict[str, Any]:
    """Rule-based suspicious-signal detection for likely brand impersonation."""
    domain = (domain or "").lower().strip()
    decoded_domain = _decode_idna_labels(domain)
    registered = _registered_like(domain)
    registered_unicode = _registered_like(decoded_domain)
    registered_skeleton = _to_confusable_skeleton(registered_unicode)
    signals: List[str] = []
    matched_brand = None

    for typo, brand in CONFUSABLE_PATTERNS.items():
        if typo in domain:
            signals.append("CONFUSABLE_BRAND_PATTERN")
            matched_brand = brand

    for brand, official_domains in BRAND_DOMAINS.items():
        if domain in official_domains:
            return {
                "source": "reputation",
                "domain": domain,
                "status": "known_official_domain",
                "is_suspicious": False,
                "brand": brand,
                "signals": [],
                "confidence": "medium",
                "use_in_scoring": True,
            }

        if (brand in domain or brand in decoded_domain or brand in registered_skeleton) and domain not in official_domains:
            matched_brand = brand
            signals.append("BRAND_NAME_IN_NON_OFFICIAL_DOMAIN")
            if any(token in domain or token in decoded_domain for token in SUSPICIOUS_TOKENS):
                signals.append("SUSPICIOUS_SECURITY_TOKEN")

        if _contains_non_ascii(decoded_domain) and registered_skeleton == brand:
            matched_brand = brand
            signals.append("IDN_HOMOGRAPH_BRAND")

        if (
            _similarity(registered, brand) >= 0.82
            or _similarity(registered_unicode, brand) >= 0.82
            or _similarity(registered_skeleton, brand) >= 0.82
        ) and registered != brand:
            matched_brand = brand
            signals.append("LOOKALIKE_DOMAIN")

    is_suspicious = bool(signals)
    return {
        "source": "reputation",
        "domain": domain,
        "status": "suspicious" if is_suspicious else "no_reputation_signal",
        "is_suspicious": is_suspicious,
        "brand": matched_brand,
        "signals": sorted(set(signals)),
        "confidence": "medium",
        "use_in_scoring": True,
    }
