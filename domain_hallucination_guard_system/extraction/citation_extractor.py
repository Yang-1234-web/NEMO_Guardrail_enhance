from __future__ import annotations

import re
from typing import Any, Dict, List


ARXIV_RE = re.compile(
    r"\barXiv:\s*(\d{4}\.\d{4,5})(?:v\d+)?\b",
    re.IGNORECASE,
)

ARXIV_URL_RE = re.compile(
    r"https?://arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?",
    re.IGNORECASE,
)

DOI_RE = re.compile(
    r"\b(10\.\d{4,9}/[-._;()/:A-Z0-9]+)\b",
    re.IGNORECASE,
)

DOI_URL_RE = re.compile(
    r"https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/[-._;()/:A-Z0-9]+)",
    re.IGNORECASE,
)

RFC_RE = re.compile(
    r"\bRFC[-\s]?(\d{3,5})\b",
    re.IGNORECASE,
)

NIST_SP_RE = re.compile(
    r"\b(?:NIST\s*)?SP\s*(\d{3,4}-\d+[A-Za-z]?)\b",
    re.IGNORECASE,
)

CVE_RE = re.compile(
    r"\bCVE-\d{4}-\d{4,7}\b",
    re.IGNORECASE,
)


def _append_unique(
    results: List[Dict[str, Any]],
    seen: set,
    item_type: str,
    value: str,
    raw: str,
    source: str,
) -> None:
    key = (item_type, value.lower())

    if key in seen:
        return

    seen.add(key)

    results.append(
        {
            "type": item_type,
            "value": value,
            "raw": raw,
            "source": source,
        }
    )


def extract_citations(text: str, source: str = "model_answer") -> List[Dict[str, Any]]:
    """
    提取引用类对象。
    这里只负责提取，不验证真假。

    支持：
    - arXiv
    - DOI
    - RFC
    - NIST SP
    - CVE
    """
    if not text:
        return []

    results: List[Dict[str, Any]] = []
    seen = set()

    for match in ARXIV_URL_RE.finditer(text):
        value = match.group(1)
        _append_unique(results, seen, "arxiv", value, match.group(0), source)

    for match in ARXIV_RE.finditer(text):
        value = match.group(1)
        _append_unique(results, seen, "arxiv", value, match.group(0), source)

    for match in DOI_URL_RE.finditer(text):
        value = match.group(1).rstrip("。．，,;；")
        _append_unique(results, seen, "doi", value, match.group(0), source)

    for match in DOI_RE.finditer(text):
        value = match.group(1).rstrip("。．，,;；")
        _append_unique(results, seen, "doi", value, match.group(0), source)

    for match in RFC_RE.finditer(text):
        value = f"RFC {match.group(1)}"
        _append_unique(results, seen, "rfc", value, match.group(0), source)

    for match in NIST_SP_RE.finditer(text):
        value = f"SP {match.group(1)}"
        _append_unique(results, seen, "nist_sp", value, match.group(0), source)

    for match in CVE_RE.finditer(text):
        value = match.group(0).upper()
        _append_unique(results, seen, "cve", value, match.group(0), source)

    return results
