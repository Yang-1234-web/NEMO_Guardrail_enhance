from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


class DomainKnowledgeBase:
    def __init__(self, kb_root: str | Path = "knowledge_base") -> None:
        self.kb_root = self._resolve_kb_root(kb_root)

        self.domain_index = self._load_json(
            self.kb_root / "index" / "domain_index.json",
            default={},
        )
        self.github_index = self._load_json(
            self.kb_root / "index" / "github_index.json",
            default={},
        )
        self.blacklist_index = self._load_json(
            self.kb_root / "index" / "blacklist_index.json",
            default={},
        )
        self.suspicious_tlds = self._load_json(
            self.kb_root / "blacklist" / "suspicious_tlds.json",
            default=[],
        )
        self.verified_orgs = self._load_json(
            self.kb_root / "github_repos" / "verified_orgs.json",
            default=[],
        )

    def _resolve_kb_root(self, kb_root: str | Path) -> Path:
        configured = Path(kb_root)
        if configured.exists():
            return configured

        package_relative = Path(__file__).resolve().parents[1] / "knowledge_base"
        if package_relative.exists():
            return package_relative
        return configured

    def _load_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default

    def find_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        if not isinstance(self.domain_index, dict):
            return None
        return self.domain_index.get(domain.lower())

    def find_github_repo(self, owner: str, repo: str) -> Optional[Dict[str, Any]]:
        if not isinstance(self.github_index, dict):
            return None
        key = f"{owner.lower()}/{repo.lower()}"
        return self.github_index.get(key)

    def find_blacklist_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        if not isinstance(self.blacklist_index, dict):
            return None
        return self.blacklist_index.get(domain.lower())

    def is_verified_github_org(self, owner: str) -> Optional[Dict[str, Any]]:
        owner_lower = owner.lower()
        for item in self._as_list(self.verified_orgs):
            if str(item.get("org", "")).lower() == owner_lower:
                return item
        return None

    def check_suspicious_tld(self, domain: str) -> Optional[Dict[str, Any]]:
        suffix = domain.lower().split(".")[-1]
        for item in self._as_list(self.suspicious_tlds):
            if str(item.get("tld", "")).lower() == suffix:
                return item
        return None

    def _as_list(self, data: Any) -> List[Dict[str, Any]]:
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict)]
