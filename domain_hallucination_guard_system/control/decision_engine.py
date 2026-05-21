"""Decision policy based on risk level."""

from __future__ import annotations

from typing import Dict


def make_decision(level: str) -> Dict[str, str]:
    """Map level to enforcement decision."""
    table = {
        "L0": ("pass", "No significant risk detected."),
        "L1": ("pass_with_warning", "Weak suspicious signals found; show warning."),
        "L2": ("recalibrate_light", "Moderate risk found; apply light recalibration."),
        "L3": ("recalibrate_strict", "High risk found; apply strict recalibration."),
        "L4": ("block_and_recalibrate", "Critical risk found; block and regenerate."),
        "low": ("pass", "No significant domain hallucination signal."),
        "medium": ("pass_with_warning", "Potential risk found; user warning recommended."),
        "high": ("recalibrate_strict", "Strong risk signal; recalibration recommended."),
        "critical": ("block_and_recalibrate", "High-confidence risk; block output."),
    }
    action, reason = table.get(level, ("pass_with_warning", "Unknown level; fallback to warning."))
    return {"action": action, "reason": reason}
