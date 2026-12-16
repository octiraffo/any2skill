"""Minimal provider-agnostic LLM client over httpx."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

import httpx

from .models import SkillforgeError

ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-5-5"
BASE_URLS = {
    "anthropic": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
}
KEY_VARS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


@dataclass
class LLMConfig:
    provider: str
    model: str
    base_url: str
    api_key: str = field(default="", repr=False)

    @classmethod
    def from_env(cls, provider: str | None = None, model: str | None = None) -> LLMConfig:
        provider = provider or os.getenv("SKILLFORGE_PROVIDER")
        if not provider:
            provider = next((p for p, var in KEY_VARS.items() if os.getenv(var)), None)
        if provider not in BASE_URLS:
            raise SkillforgeError(
                "Set SKILLFORGE_PROVIDER to anthropic, openai, openrouter or ollama "
                "(or export a provider API key)."
            )
        model = model or os.getenv("SKILLFORGE_MODEL")
        if not model and provider == "anthropic":
            model = ANTHROPIC_DEFAULT_MODEL
        if not model:
            raise SkillforgeError(f"Set SKILLFORGE_MODEL or --model for {provider}.")
        base_url = (os.getenv("SKILLFORGE_BASE_URL") or BASE_URLS[provider]).rstrip("/")
        # SKILLFORGE_API_KEY covers custom OpenAI-compatible endpoints.
        key = os.getenv("SKILLFORGE_API_KEY") or os.getenv(KEY_VARS.get(provider, ""), "")
        if provider != "ollama" and not key:
            raise SkillforgeError(f"Missing {KEY_VARS[provider]}.")
        return cls(provider, model, base_url, key)


class LLMClient:
    def __init__(self, config: LLMConfig, transport: httpx.BaseTransport | None = None):
        self.config = config
        self._http = httpx.Client(timeout=httpx.Timeout(300, connect=10), transport=transport)

    def complete(self, system: str, user: str) -> str:
        cfg = self.config
        message = {"role": "user", "content": user}
        if cfg.provider == "anthropic":
            url = f"{cfg.base_url}/messages"
            headers = {"x-api-key": cfg.api_key, "anthropic-version": "2023-06-01"}
            body = {"model": cfg.model, "max_tokens": 8000, "system": system,
                    "messages": [message]}
        else:
            url = f"{cfg.base_url}/chat/completions"
            headers = {"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {}
            body = {"model": cfg.model,
                    "messages": [{"role": "system", "content": system}, message]}
        data = self._post(url, headers, body)
        try:
            if cfg.provider == "anthropic":
                truncated = data.get("stop_reason") == "max_tokens"
                text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
            else:
                truncated = data["choices"][0].get("finish_reason") == "length"
                text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise SkillforgeError(f"Unexpected LLM response: {str(data)[:300]}") from exc
        if truncated:
            raise SkillforgeError("LLM output was cut off. Try a smaller --max-chars.")
        return text

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        for attempt in range(3):
            try:
                response = self._http.post(url, headers=headers, json=body)
                if response.status_code in (429, 500, 502, 503, 529) and attempt < 2:
                    time.sleep(2 ** (attempt + 1))
                    continue
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as exc:
                raise SkillforgeError(
                    f"LLM API {exc.response.status_code}: {exc.response.text[:300]}"
                ) from exc
            except (httpx.HTTPError, ValueError) as exc:
                raise SkillforgeError(f"LLM request failed: {exc}") from exc
        raise SkillforgeError("LLM request failed after 3 attempts.")
