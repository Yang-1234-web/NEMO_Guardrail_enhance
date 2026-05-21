from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from nemoguardrails.actions import action

from domain_hallucination_guard_system.pipeline import run_irs_pipeline


log = logging.getLogger(__name__)


@action(is_system_action=True)
async def check_domain_hallucination_output(
    context: Optional[dict] = None,
    user_query: str = "",
    bot_response: str = "",
) -> str:
    """NeMo output action that delegates domain checks to the IRS pipeline."""
    context = context or {}
    original_response = bot_response or context.get("bot_message") or ""
    query = user_query or context.get("user_message") or ""

    try:
        result = run_irs_pipeline(
            user_query=query,
            raw_answer=original_response,
            cache_path=PROJECT_ROOT / "domain_hallucination_guard_system" / "logs" / "domain_network_cache.json",
            kb_root=PROJECT_ROOT / "domain_hallucination_guard_system" / "knowledge_base",
            include_github=False,
            enable_search=False,
        )
    except Exception:
        log.exception("IRS domain hallucination output check failed; returning original bot response.")
        return original_response

    return str(result.get("final_answer") or original_response)
