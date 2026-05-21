"""Final output construction."""

from __future__ import annotations

from typing import Any, Dict, List


def build_output(
    raw_answer: str,
    final_answer: str,
    urls: List[str],
    detection_result: Dict[str, Any],
    semantic_result: Dict[str, Any],
    score: float,
    level: str,
    decision: Dict[str, Any],
    recalibration_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Build normalized response payload for API/CLI/UI."""
    return {
        "raw_answer": raw_answer,
        "final_answer": final_answer,
        "extracted": {"urls": urls},
        "detection_result": detection_result,
        "semantic_result": semantic_result,
        "risk": {"score": score, "level": level},
        "decision": decision,
        "recalibration": recalibration_result,
    }
