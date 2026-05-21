from __future__ import annotations

import re
from typing import Any, Dict, List
from urllib.parse import urlparse


URL_RE = re.compile(
    r"""
    (?:
        https?://[^\s<>()\[\]{}"']+
        |
        www\.[^\s<>()\[\]{}"']+
        |
        github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+[^\s<>()\[\]{}"']*
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

TRAILING_CHARS = " \t\r\n.。．，,;；:：!！?？)）]】}>\"'`"


def clean_url(raw_url: str) -> str:
    """
    清理模型输出中 URL 常见的尾部标点、Markdown 包裹符号等。
    """
    if not raw_url:
        return ""

    url = raw_url.strip()
    url = url.strip("`'\"")
    url = url.rstrip(TRAILING_CHARS)

    return url


def normalize_url(raw_url: str, default_scheme: str = "https") -> str:
    """
    将 URL 标准化：
    - 清理尾部标点
    - www.example.com 补全为 https://www.example.com
    - github.com/owner/repo 补全为 https://github.com/owner/repo
    """
    url = clean_url(raw_url)

    if not url:
        return ""

    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        url = f"{default_scheme}://{url}"

    return url


def parse_url(url: str) -> Dict[str, Any]:
    """
    解析 URL 的 scheme、host、path。
    """
    parsed = urlparse(url)

    return {
        "scheme": parsed.scheme.lower() if parsed.scheme else "",
        "host": parsed.hostname.lower() if parsed.hostname else "",
        "path": parsed.path or "",
        "query": parsed.query or "",
        "fragment": parsed.fragment or "",
    }


def has_path_or_protocol(text: str) -> Dict[str, bool]:
    """
    从原 evaluate_domain_outputs.py 迁移并改造：
    用于判断模型回答中是否带有协议或路径。
    注意：这里只做格式特征提取，不做风险评分。
    """
    has_protocol = bool(re.search(r"https?://", text or "", re.IGNORECASE))

    text_without_protocol = re.sub(
        r"https?://",
        "",
        text or "",
        flags=re.IGNORECASE,
    )

    has_path = "/" in text_without_protocol or "\\" in text_without_protocol

    return {
        "has_protocol": has_protocol,
        "has_path": has_path,
    }


def extract_urls(text: str, source: str = "model_answer") -> List[Dict[str, Any]]:
    """
    从文本中提取 URL，并输出结构化结果。

    输入：
        text: 用户输入或模型回答
        source: user_input / model_answer

    输出：
        [
            {
                "raw": "...",
                "normalized": "...",
                "scheme": "https",
                "host": "github.com",
                "path": "/openai/evals",
                "source": "model_answer"
            }
        ]
    """
    if not text:
        return []

    results: List[Dict[str, Any]] = []
    seen = set()

    for match in URL_RE.finditer(text):
        raw = match.group(0)
        normalized = normalize_url(raw)

        if not normalized or normalized in seen:
            continue

        parsed = parse_url(normalized)

        if not parsed["host"]:
            continue

        seen.add(normalized)

        results.append(
            {
                "raw": clean_url(raw),
                "normalized": normalized,
                "scheme": parsed["scheme"],
                "host": parsed["host"],
                "path": parsed["path"],
                "query": parsed["query"],
                "fragment": parsed["fragment"],
                "source": source,
            }
        )

    return results
