from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlparse


DOMAIN_RE = re.compile(
    r"(?<![@\w-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?![\w-])",
    re.IGNORECASE,
)

IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

DOMAIN_TRAILING_CHARS = " \t\r\n。．，,;；:：!！?？)）]】}>\"'`"

_TLD_EXTRACTOR = None
try:
    import tldextract  # type: ignore

    # Offline-first to avoid runtime network dependency for PSL download.
    _TLD_EXTRACTOR = tldextract.TLDExtract(suffix_list_urls=None, cache_dir=None)
except Exception:  # pragma: no cover - optional dependency
    _TLD_EXTRACTOR = None


def normalize_domain(raw: str) -> Optional[str]:
    """
    从 evaluate_domain_outputs.py 迁移并增强。

    作用：
    - 去除标点和路径
    - 去除端口
    - 去除 www.
    - 转 IDNA
    - 过滤 IPv4
    - 校验域名合法性
    """
    if not raw:
        return None

    domain = raw.strip().lower()
    domain = domain.strip(DOMAIN_TRAILING_CHARS)

    if domain.startswith("http://") or domain.startswith("https://"):
        parsed = urlparse(domain)
        domain = parsed.hostname or ""

    if domain.startswith("www."):
        domain = domain[4:]

    if "/" in domain:
        domain = domain.split("/", 1)[0]

    if ":" in domain:
        domain = domain.split(":", 1)[0]

    domain = domain.strip(".")
    domain = domain.strip(DOMAIN_TRAILING_CHARS)

    if not domain or IPV4_RE.match(domain):
        return None

    try:
        ascii_domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        return None

    if len(ascii_domain) > 253 or "." not in ascii_domain:
        return None

    labels = ascii_domain.split(".")

    if any(not label or len(label) > 63 for label in labels):
        return None

    if any(label.startswith("-") or label.endswith("-") for label in labels):
        return None

    if not re.fullmatch(r"[a-z0-9.-]+", ascii_domain):
        return None

    return ascii_domain


def split_domain(domain: str) -> Dict[str, str]:
    """
    尽量拆分域名信息。

    第一版不强依赖 tldextract。
    如果安装了 tldextract，则使用更准确的注册域解析。
    如果没有安装，则退化为最后两段作为 registered_domain。
    """
    if _TLD_EXTRACTOR is not None:
        ext = _TLD_EXTRACTOR(domain)
        registered_domain = ".".join(part for part in [ext.domain, ext.suffix] if part)

        return {
            "host": domain,
            "registered_domain": registered_domain,
            "subdomain": ext.subdomain or "",
            "domain": ext.domain or "",
            "suffix": ext.suffix or "",
        }

    parts = domain.split(".")

    if len(parts) >= 2:
        registered_domain = ".".join(parts[-2:])
        subdomain = ".".join(parts[:-2])
        main_domain = parts[-2]
        suffix = parts[-1]
    else:
        registered_domain = domain
        subdomain = ""
        main_domain = domain
        suffix = ""

    return {
        "host": domain,
        "registered_domain": registered_domain,
        "subdomain": subdomain,
        "domain": main_domain,
        "suffix": suffix,
    }


def extract_domains_from_urls(
    urls: Sequence[Dict[str, Any]],
    source: str = "model_answer",
) -> List[Dict[str, Any]]:
    """
    从 url_extractor.py 的结构化 URL 结果中提取域名。
    """
    results: List[Dict[str, Any]] = []
    seen = set()

    for item in urls:
        raw_host = str(item.get("host") or "")
        normalized = normalize_domain(raw_host)

        if not normalized or normalized in seen:
            continue

        seen.add(normalized)
        domain_info = split_domain(normalized)

        results.append(
            {
                **domain_info,
                "raw_host": raw_host,
                "source_url": item.get("normalized", ""),
                "source": item.get("source", source),
                "from_url": True,
            }
        )

    return results


def extract_bare_domains(
    text: str,
    source: str = "model_answer",
) -> List[Dict[str, Any]]:
    """
    提取没有协议的裸域名。

    例如：
    - openai.com
    - docs.python.org
    - github.com/openai/evals 里的 github.com

    注意：
    这里只做提取，不做 DNS / HTTP 校验。
    """
    if not text:
        return []

    results: List[Dict[str, Any]] = []
    seen = set()

    for match in DOMAIN_RE.finditer(text):
        raw = match.group(0)
        normalized = normalize_domain(raw)

        if not normalized or normalized in seen:
            continue

        seen.add(normalized)
        domain_info = split_domain(normalized)

        results.append(
            {
                **domain_info,
                "raw": raw,
                "raw_host": raw,
                "source_url": "",
                "source": source,
                "from_url": False,
            }
        )

    return results


def merge_domains(
    domains_from_urls: Sequence[Dict[str, Any]],
    bare_domains: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    合并 URL 中提取的域名和裸域名，按 host 去重。
    URL 中提取的域名优先级更高。
    """
    merged: List[Dict[str, Any]] = []
    seen = set()

    for item in list(domains_from_urls) + list(bare_domains):
        host = item.get("host")

        if not host or host in seen:
            continue

        seen.add(host)
        merged.append(dict(item))

    return merged


def extract_domains(
    text: str,
    urls: Sequence[Dict[str, Any]] | None = None,
    source: str = "model_answer",
) -> List[Dict[str, Any]]:
    """
    总入口：
    同时从结构化 URL 和裸文本中提取域名。
    """
    urls = urls or []

    domains_from_urls = extract_domains_from_urls(urls, source=source)
    bare_domains = extract_bare_domains(text, source=source)

    return merge_domains(domains_from_urls, bare_domains)


def extract_domain_strings(text: str) -> List[str]:
    """
    兼容原 evaluate_domain_outputs.py 的 extract_domains(text) 简化输出。
    如果其他旧代码只需要 List[str]，可以调用这个函数。
    """
    domains = extract_domains(text)
    return [item["host"] for item in domains]
