"""LLM provider abstraction.

Uses Google Gemini when a key is configured. When ``llm_provider`` is
"offline" (default) or no key is present, returns a sentinel so callers fall
back to the deterministic template generator — the system always runs.
"""
from __future__ import annotations

import os
from dotenv import load_dotenv

from app.config import settings
from app.core.logging_config import get_logger

log = get_logger(__name__)
OFFLINE = "__OFFLINE__"


class LLMClient:
    def __init__(self) -> None:
        self.provider = settings.llm_provider.lower()
        self._client = None
        if self.provider == "gemini" and settings.gemini_api_key:
            self._init_gemini()
        else:
            self.provider = "offline"
        log.info("LLM provider = %s", self.provider)

    def _init_gemini(self) -> None:
        try:
            from google import genai  # type: ignore
            # Re-read .env so the key is always fresh (bypasses any stale OS env cache)
            load_dotenv(override=True)
            api_key = os.getenv("GEMINI_API_KEY") or settings.gemini_api_key
            self._client = genai.Client(api_key=api_key)
        except Exception as exc:
            log.warning("Gemini init failed (%s); falling back to offline.", exc)
            self.provider = "offline"

    @property
    def available(self) -> bool:
        return self.provider != "offline"

    def complete(self, system: str, user: str) -> str:
        if self.provider == "offline":
            return OFFLINE
        try:
            from google import genai  # type: ignore
            resp = self._client.models.generate_content(
                model=settings.gemini_model,
                contents=f"{system}\n\n{user}",
            )
            return resp.text or OFFLINE
        except Exception as exc:
            log.error("LLM call failed (%s); falling back to offline.", exc)
        return OFFLINE


_client: LLMClient | None = None


def get_llm() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
