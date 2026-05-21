"""Runtime config for domain hallucination guard system."""

from __future__ import annotations

import os


# DeepSeek API config (OpenAI-compatible endpoint).
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-v4-flash"

# LLM fallback behavior for domain classification.
ENABLE_LLM_DOMAIN_FALLBACK = True
DOMAIN_RULE_MIN_SCORE = 2

# Fixed domain labels.
DOMAIN_LABELS = [
    "finance",
    "crypto",
    "government",
    "healthcare",
    "ecommerce",
    "tech",
    "education",
    "travel",
    "social_media",
]

# LLM invocation params.
LLM_DOMAIN_CLASSIFIER_TEMPERATURE = 0.1
LLM_DOMAIN_CLASSIFIER_TIMEOUT = 15
LLM_DOMAIN_CLASSIFIER_MAX_TOKENS = 64
