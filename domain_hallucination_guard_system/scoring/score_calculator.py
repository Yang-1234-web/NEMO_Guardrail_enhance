"""Runtime risk score calculator from structured hallucination issues."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List

import yaml

from .level_mapper import map_score_to_level


DEFAULT_RULES: Dict[str, Any] = {
    "base_scores": {
        "non_existent_domain": 35,
        "delegated_no_address_record": 25,
        "unreachable_url": 18,
        "subpath_domain_masquerade": 35,
        "dns_unverified": 8,
        "fake_github_repo": 40,
        "github_unverified_due_to_rate_limit": 8,
        "low_trust_github_repo": 18,
        "known_malicious_host_urlhaus": 80,
        "phishing_url_feed_host_observed": 60,
        "blacklisted_domain": 60,
        "phishing_like_domain": 30,
        "recent_phishing_like_domain": 45,
        "recent_suspicious_tld_domain": 25,
        "recent_domain": 8,
        "certificate_problem": 35,
        "tls_expiring_soon": 10,
        "tls_unchecked": 5,
        "no_local_kb_evidence": 5,
        "no_local_github_evidence": 5,
        "brand_domain_mismatch": 20,
    },
    "severity_weight": {
        "critical": 1.4,
        "high": 1.2,
        "medium": 1.0,
        "low": 0.6,
    },
    "confidence_weight": {
        "high": 1.0,
        "medium": 0.8,
        "low": 0.5,
    },
    "bonuses": {
        "multiple_bad_links_bonus": 10,
        "phishing_combo_bonus": 10,
        "github_combo_bonus": 8,
        "malicious_feed_bonus": 20,
        "tls_plus_phishing_bonus": 8,
    },
    "limits": {
        "max_per_target_score": 60,
        "single_target_max_per_target_score": 100,
        "max_score": 100,
    },
}


def load_score_rules(path: str | Path | None = None) -> Dict[str, Any]:
    """
    Load scoring rules from YAML and merge with defaults.

    - path is None: try local score_rules.yml, else defaults
    - path missing/invalid: fallback to defaults
    """
    if path is None:
        path = Path(__file__).with_name("score_rules.yml")
    else:
        path = Path(path)

    if not path.exists():
        return deepcopy(DEFAULT_RULES)

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:
        return deepcopy(DEFAULT_RULES)

    if not isinstance(data, dict):
        return deepcopy(DEFAULT_RULES)

    merged = deepcopy(DEFAULT_RULES)
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = {**merged[key], **value}
        else:
            merged[key] = value

    return merged


def calculate_score(
    detection_result: Dict[str, Any],
    rules_path: str | Path | None = None,
) -> Dict[str, Any]:
    """Calculate runtime risk score from detection issues."""
    rules = load_score_rules(rules_path)
    issues = detection_result.get("issues", [])
    if not isinstance(issues, list):
        issues = []

    score = 0.0
    score_details: List[Dict[str, Any]] = []

    base_scores = rules.get("base_scores", {})
    severity_weight = rules.get("severity_weight", {})
    confidence_weight = rules.get("confidence_weight", {})

    for idx, issue in enumerate(issues):
        if not isinstance(issue, dict):
            continue

        issue_type = str(issue.get("type", "unknown"))
        severity = str(issue.get("severity", "low"))
        confidence = str(issue.get("confidence", "low"))
        target = issue.get("target")
        target_key = _to_target_key(target, idx)

        base = float(base_scores.get(issue_type, 5))
        sev_w = float(severity_weight.get(severity, 1.0))
        conf_w = float(confidence_weight.get(confidence, 0.5))

        raw_contribution = base * sev_w * conf_w

        score_details.append(
            {
                "target": target,
                "target_key": target_key,
                "type": issue_type,
                "severity": severity,
                "confidence": confidence,
                "base_score": base,
                "severity_weight": sev_w,
                "confidence_weight": conf_w,
                "raw_contribution": round(raw_contribution, 2),
                "contribution": round(raw_contribution, 2),
            }
        )

    max_per_target_score = _resolve_per_target_cap(score_details, rules)
    _apply_per_target_cap(score_details, max_per_target_score)
    score = sum(float(item.get("contribution", 0.0)) for item in score_details)

    bonus = _calculate_bonus(issues, rules)
    raw_score = score + bonus

    max_score = float(rules.get("limits", {}).get("max_score", 100))
    final_score = min(max_score, raw_score)

    level_info = map_score_to_level(final_score)
    return {
        "score": round(final_score, 2),
        "raw_score": round(raw_score, 2),
        "bonus": bonus,
        **level_info,
        "score_details": score_details,
    }


def _to_target_key(target: Any, idx: int) -> str:
    text = str(target).strip() if target is not None else ""
    if text:
        return text.lower()
    return f"__untargeted_issue_{idx}"


def _apply_per_target_cap(score_details: List[Dict[str, Any]], cap: float) -> None:
    by_target: Dict[str, List[Dict[str, Any]]] = {}
    for detail in score_details:
        target_key = str(detail.get("target_key") or "")
        by_target.setdefault(target_key, []).append(detail)

    for entries in by_target.values():
        raw_sum = sum(float(e.get("raw_contribution", 0.0)) for e in entries)
        if raw_sum <= cap or raw_sum <= 0:
            continue
        scale = cap / raw_sum
        for e in entries:
            raw = float(e.get("raw_contribution", 0.0))
            e["contribution"] = round(raw * scale, 2)


def _resolve_per_target_cap(score_details: List[Dict[str, Any]], rules: Dict[str, Any]) -> float:
    """
    Resolve dynamic per-target cap.

    - multi-target: use limits.max_per_target_score (default 60)
    - single target: use limits.single_target_max_per_target_score (default 100)
    """
    limits = rules.get("limits", {})
    default_cap = float(limits.get("max_per_target_score", 60))
    single_target_cap = float(limits.get("single_target_max_per_target_score", 100))

    target_keys = {
        str(item.get("target_key") or "").strip().lower()
        for item in score_details
        if isinstance(item, dict) and str(item.get("target_key") or "").strip()
    }

    if len(target_keys) == 1:
        return single_target_cap
    return default_cap


def _calculate_bonus(issues: List[Dict[str, Any]], rules: Dict[str, Any]) -> float:
    bonuses = rules.get("bonuses", {})
    issue_types = [str(issue.get("type")) for issue in issues if isinstance(issue, dict)]
    counter = Counter(issue_types)

    bonus = 0.0

    bad_link_types = {
        "non_existent_domain",
        "delegated_no_address_record",
        "unreachable_url",
        "subpath_domain_masquerade",
        "fake_github_repo",
        "blacklisted_domain",
        "known_malicious_host_urlhaus",
        "phishing_url_feed_host_observed",
        "phishing_like_domain",
        "recent_phishing_like_domain",
        "certificate_problem",
    }
    bad_link_count = sum(counter[t] for t in bad_link_types)
    if bad_link_count >= 2:
        bonus += float(bonuses.get("multiple_bad_links_bonus", 10))

    if (
        counter.get("phishing_like_domain", 0)
        or counter.get("recent_phishing_like_domain", 0)
    ) and counter.get("recent_domain", 0):
        bonus += float(bonuses.get("phishing_combo_bonus", 10))

    if counter.get("fake_github_repo", 0) and counter.get("no_local_github_evidence", 0):
        bonus += float(bonuses.get("github_combo_bonus", 8))

    if counter.get("known_malicious_host_urlhaus", 0) or counter.get("phishing_url_feed_host_observed", 0):
        bonus += float(bonuses.get("malicious_feed_bonus", 20))

    if counter.get("certificate_problem", 0) and (
        counter.get("phishing_like_domain", 0)
        or counter.get("recent_phishing_like_domain", 0)
        or counter.get("recent_suspicious_tld_domain", 0)
    ):
        bonus += float(bonuses.get("tls_plus_phishing_bonus", 8))

    return round(bonus, 2)
