"""Extract lightweight link context from model answer text."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


def _normalize_text(text: str) -> str:
    return " ".join((text or "").split())


def _slice_around(text: str, idx: int, anchor_len: int, window: int = 180) -> str:
    start = max(0, idx - window)
    end = min(len(text), idx + anchor_len + window)
    return text[start:end].strip()


def _find_anchor(answer_text: str, anchors: List[str]) -> Optional[Dict[str, Any]]:
    answer_lower = answer_text.lower()
    best: Optional[Dict[str, Any]] = None

    for anchor in anchors:
        candidate = str(anchor or "").strip()
        if not candidate:
            continue
        pos = answer_lower.find(candidate.lower())
        if pos < 0:
            continue
        score = len(candidate)
        if best is None or score > int(best["score"]):
            best = {"anchor": candidate, "index": pos, "score": score}

    return best


def extract_link_context(
    *,
    answer_text: str,
    url: str = "",
    github_item: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Extract the context where the model introduces a link.

    This is the primary semantic evidence proxy for what the model claims about the link.
    """
    normalized_answer = _normalize_text(answer_text)
    if not normalized_answer:
        return {
            "text": "",
            "quality": "none",
            "reason": "empty_answer",
            "source": "answer_text",
        }

    anchors: List[str] = []
    raw_url = str(url or "").strip()
    if raw_url:
        anchors.append(raw_url)
        parsed = urlparse(raw_url)
        if parsed.netloc:
            anchors.append(parsed.netloc)
        if parsed.path:
            anchors.append(parsed.path.strip("/"))

    github_item = github_item or {}
    owner = str(github_item.get("owner") or "").strip()
    repo = str(github_item.get("repo") or "").strip()
    full_name = str(github_item.get("full_name") or "").strip()
    if owner and repo:
        anchors.append(f"{owner}/{repo}")
        anchors.append(owner)
        anchors.append(repo)
    if full_name:
        anchors.append(full_name)

    best = _find_anchor(normalized_answer, anchors)
    if best is None:
        return {
            "text": normalized_answer[:240],
            "quality": "low",
            "reason": "fallback_answer_excerpt",
            "source": "answer_text",
        }

    excerpt = _slice_around(
        normalized_answer,
        int(best["index"]),
        len(str(best["anchor"])),
        window=180,
    )
    quality = "medium" if len(excerpt) >= 40 else "low"
    return {
        "text": excerpt,
        "quality": quality,
        "reason": "anchor_window",
        "source": "answer_text",
        "anchor": best["anchor"],
    }
