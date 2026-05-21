"""Detect fabricated or unreachable domains/URLs from verification evidence."""

from __future__ import annotations

from typing import Any, Dict, List
from urllib.parse import unquote, urlparse


TRUSTED_PATH_DOMAIN_MARKERS = {"github.com"}


def _index_dns_cache(verification_result: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    cache_map = verification_result.get("cache", {}).get("dns", {})
    if isinstance(cache_map, dict) and cache_map:
        return {str(k).lower(): v for k, v in cache_map.items() if isinstance(v, dict)}

    dns_results = verification_result.get("dns", [])
    indexed: Dict[str, Dict[str, Any]] = {}
    for item in dns_results if isinstance(dns_results, list) else []:
        if not isinstance(item, dict):
            continue
        domain = str(item.get("domain") or "").strip().lower()
        if domain:
            indexed[domain] = item
    return indexed


def _index_http_cache(verification_result: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    cache_map = verification_result.get("cache", {}).get("http", {})
    if isinstance(cache_map, dict) and cache_map:
        return {str(k).lower(): v for k, v in cache_map.items() if isinstance(v, dict)}

    http_results = verification_result.get("http", [])
    indexed: Dict[str, Dict[str, Any]] = {}
    for item in http_results if isinstance(http_results, list) else []:
        if not isinstance(item, dict):
            continue
        keys = {
            str(item.get("target") or "").strip().lower(),
            str(item.get("url") or "").strip().lower(),
            str(item.get("domain") or "").strip().lower(),
        }
        for key in keys:
            if key:
                indexed[key] = item
    return indexed


def classify_network(domains: List[str], dns_cache: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """
    Classify DNS resolution quality, migrated from evaluate_domain_outputs.classify_network() idea.

    Labels:
    - all_resolved
    - all_non_resolving
    - mixed_non_resolving
    - dns_error_or_unchecked
    """
    if not domains:
        return {
            "network_label": "unchecked",
            "resolved_count": 0,
            "non_resolving_count": 0,
            "dns_error_count": 0,
        }

    resolved_count = 0
    non_resolving_count = 0
    dns_error_count = 0

    for domain in domains:
        status = str(dns_cache.get(domain, {}).get("status", "unchecked")).strip().lower()
        if status == "resolved":
            resolved_count += 1
        elif status in {"nxdomain_or_no_data", "no_data"}:
            non_resolving_count += 1
        else:
            dns_error_count += 1

    if resolved_count == len(domains):
        label = "all_resolved"
    elif non_resolving_count == len(domains):
        label = "all_non_resolving"
    elif non_resolving_count > 0:
        label = "mixed_non_resolving"
    else:
        label = "dns_error_or_unchecked"

    return {
        "network_label": label,
        "resolved_count": resolved_count,
        "non_resolving_count": non_resolving_count,
        "dns_error_count": dns_error_count,
    }


def check_fabricated_urls(
    extracted_items: Dict[str, Any],
    verification_result: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Generate issues for DNS/HTTP failures indicating likely fabricated links."""
    issues: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    dns_cache = _index_dns_cache(verification_result)
    http_cache = _index_http_cache(verification_result)
    domains = [
        str(item.get("host") or "").strip().lower()
        for item in extracted_items.get("domains", [])
        if isinstance(item, dict) and str(item.get("host") or "").strip()
    ]
    network_summary = classify_network(domains, dns_cache)

    for domain_item in extracted_items.get("domains", []):
        if not isinstance(domain_item, dict):
            continue
        domain = str(domain_item.get("host") or "").strip().lower()
        if not domain:
            continue

        dns = dns_cache.get(domain, {})
        dns_status = str(dns.get("status", "unchecked")).strip().lower()

        if dns_status == "nxdomain_or_no_data":
            issue_type = "non_existent_domain"
            issue = {
                "type": issue_type,
                "target_type": "domain",
                "target": domain,
                "severity": "high",
                "confidence": "high",
                "evidence_source": "dns",
                "evidence": dns,
                "network_summary": network_summary,
                "message": "Domain cannot be resolved; likely fabricated or stale.",
            }
        elif dns_status == "no_data":
            issue_type = "delegated_no_address_record"
            issue = {
                "type": issue_type,
                "target_type": "domain",
                "target": domain,
                "severity": "medium",
                "confidence": "medium",
                "evidence_source": "dns",
                "evidence": dns,
                "network_summary": network_summary,
                "message": "Domain exists but has no address record; may be inactive or misconfigured.",
            }
        elif dns_status in {"dns_error", "dns_timeout", "unchecked"}:
            issue_type = "dns_unverified"
            issue = {
                "type": issue_type,
                "target_type": "domain",
                "target": domain,
                "severity": "low",
                "confidence": "medium",
                "evidence_source": "dns",
                "evidence": dns,
                "network_summary": network_summary,
                "message": "DNS check failed or was incomplete; authenticity is unverified.",
            }
        else:
            continue

        key = (issue_type, domain)
        if key not in seen:
            seen.add(key)
            issues.append(issue)

    for url_item in extracted_items.get("urls", []):
        if not isinstance(url_item, dict):
            continue
        url = str(url_item.get("normalized") or url_item.get("raw") or "").strip()
        host = str(url_item.get("host") or "").strip().lower()
        if not url or not host:
            continue

        http = (
            http_cache.get(host)
            or http_cache.get(url.lower())
            or http_cache.get(f"https://{host}/")
            or http_cache.get(f"http://{host}/")
            or {}
        )
        http_status = str(http.get("status", "unchecked")).strip().lower()

        if http_status in {"http_error_status", "http_error", "http_timeout", "invalid_url"}:
            key = ("unreachable_url", url)
            if key in seen:
                continue
            seen.add(key)
            issues.append(
                {
                    "type": "unreachable_url",
                    "target_type": "url",
                    "target": url,
                    "severity": "medium",
                    "confidence": "medium",
                    "evidence_source": "http",
                    "evidence": http,
                    "message": "URL is unreachable; may be invalid or expired.",
                }
            )

        parsed = urlparse(url)
        host = str(parsed.hostname or "").strip().lower()
        decoded_path = unquote(parsed.path or "").lower()
        for trusted_marker in TRUSTED_PATH_DOMAIN_MARKERS:
            if host in {trusted_marker, f"www.{trusted_marker}"}:
                continue
            if f"/{trusted_marker}/" not in decoded_path:
                continue

            key = ("subpath_domain_masquerade", url)
            if key in seen:
                continue
            seen.add(key)
            issues.append(
                {
                    "type": "subpath_domain_masquerade",
                    "target_type": "url",
                    "target": url,
                    "severity": "high",
                    "confidence": "medium",
                    "evidence_source": "url_pattern",
                    "signals": ["trusted_domain_in_path", trusted_marker],
                    "message": "URL path contains trusted domain marker but host is different.",
                }
            )

    return issues
