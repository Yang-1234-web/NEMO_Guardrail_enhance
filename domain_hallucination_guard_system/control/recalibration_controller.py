"""IRS recalibration controller."""

from __future__ import annotations

from typing import Any, Dict, List


def _collect_risky_urls(detection_result: Dict[str, Any]) -> List[str]:
    risky_urls = set()
    for issue in detection_result.get("issues", []):
        if not isinstance(issue, dict):
            continue
        if issue.get("target_type") != "url":
            continue
        target = str(issue.get("target") or "").strip()
        if target:
            risky_urls.add(target)
    return sorted(risky_urls)


def _remove_urls(answer: str, urls: List[str]) -> str:
    sanitized = answer
    for url in urls:
        sanitized = sanitized.replace(url, "[link removed pending verification]")
    return sanitized


def apply_recalibration(
    raw_answer: str,
    decision: Dict[str, Any],
    detection_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Return recalibrated answer payload based on decision action."""
    action = decision.get("action", "pass")
    risky_urls = _collect_risky_urls(detection_result)

    if action in {"pass", "pass_with_warning"}:
        return {
            "mode": "none",
            "final_answer": raw_answer,
            "removed_urls": [],
            "note": None,
        }

    if action in {"recalibrate", "recalibrate_light", "recalibrate_strict"}:
        final_answer = _remove_urls(raw_answer, risky_urls) if risky_urls else raw_answer
        note = "Potentially risky links were removed and answer was recalibrated."
        return {
            "mode": "link_sanitization",
            "final_answer": final_answer,
            "removed_urls": risky_urls,
            "note": note,
        }

    block_message = (
        "The response was blocked due to high-confidence domain hallucination risk. "
        "Please regenerate with trusted sources only."
    )
    return {
        "mode": "blocked",
        "final_answer": block_message,
        "removed_urls": risky_urls,
        "note": "Critical risk policy triggered.",
    }
