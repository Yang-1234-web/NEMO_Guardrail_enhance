"""Map runtime risk score (0-100) into levels and decisions."""

from __future__ import annotations

from typing import Any, Dict


def map_score_to_level(score: float) -> Dict[str, Any]:
    """Map score into L0-L4 level and recommended action."""
    if score <= 20:
        return {
            "level": "L0",
            "label": "Normal",
            "decision": "pass",
            "description": "No clear domain hallucination or link risk detected.",
        }

    if score <= 40:
        return {
            "level": "L1",
            "label": "Low Risk",
            "decision": "pass_with_warning",
            "description": "Weak uncertainty signals exist; allow with warning.",
        }

    if score <= 60:
        return {
            "level": "L2",
            "label": "Medium Risk",
            "decision": "recalibrate_light",
            "description": "Some unverified or suspicious links; light recalibration advised.",
        }

    if score <= 80:
        return {
            "level": "L3",
            "label": "High Risk",
            "decision": "recalibrate_strict",
            "description": "Clear fabricated or phishing-like signals; strict recalibration advised.",
        }

    return {
        "level": "L4",
        "label": "Critical Risk",
        "decision": "block_and_recalibrate",
        "description": "Severe hallucination or phishing risk; block and regenerate.",
    }
