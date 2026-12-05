"""Provider-independent LLM abstraction supporting OpenAI, Gemini, Anthropic, and explicit local_dev mode."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.errors import AgentExecutionError
from app.core.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


def _extract_json_block(text: str) -> Dict[str, Any]:
    """Robustly parse JSON from an LLM completion, stripping markdown fences if present."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            raise ValueError("Top-level JSON value must be an object.")
        return data
    except Exception as exc:
        raise AgentExecutionError(
            message=f"LLM returned invalid JSON payload: {exc}",
            error_category="LLM_SCHEMA_ERROR",
            details={"raw_preview": cleaned[:300]},
        ) from exc


class BaseLLMProvider(ABC):
    """Abstract provider interface so agents remain decoupled from model vendors."""

    provider_name: str = "base"

    @property
    def is_local_dev(self) -> bool:
        return self.provider_name == "local_dev"

    @abstractmethod
    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        """Execute a structured JSON completion."""

    def complete_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
        temperature: float = 0.2,
    ) -> T:
        raw = self.complete_json(system_prompt=system_prompt, user_prompt=user_prompt, temperature=temperature)
        return schema.model_validate(raw)


class OpenAIProvider(BaseLLMProvider):
    provider_name = "openai"

    def __init__(self, api_key: str, model: str, base_url: str = "", timeout: int = 60) -> None:
        if not api_key:
            raise AgentExecutionError(
                message="OPENAI_API_KEY is not configured for LLM_PROVIDER=openai.",
                error_category="LLM_AUTH_ERROR",
            )
        self.api_key = api_key
        self.model = model
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.timeout = timeout

    def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise AgentExecutionError(
                    message=f"OpenAI API error ({resp.status_code}): {resp.text[:300]}",
                    error_category="LLM_PROVIDER_ERROR",
                )
            content = resp.json()["choices"][0]["message"]["content"]
            return _extract_json_block(content)


class GeminiProvider(BaseLLMProvider):
    provider_name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: int = 60) -> None:
        if not api_key:
            raise AgentExecutionError(
                message="GEMINI_API_KEY is not configured for LLM_PROVIDER=gemini.",
                error_category="LLM_AUTH_ERROR",
            )
        self.api_key = api_key
        self.model = model or "gemini-3.5-flash-lite"
        self.timeout = timeout

    def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Dict[str, Any]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, json=payload)
            if resp.status_code >= 400:
                raise AgentExecutionError(
                    message=f"Gemini API error ({resp.status_code}): {resp.text[:300]}",
                    error_category="LLM_PROVIDER_ERROR",
                )
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return _extract_json_block(text)


class AnthropicProvider(BaseLLMProvider):
    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout: int = 60) -> None:
        if not api_key:
            raise AgentExecutionError(
                message="ANTHROPIC_API_KEY is not configured for LLM_PROVIDER=anthropic.",
                error_category="LLM_AUTH_ERROR",
            )
        self.api_key = api_key
        self.model = model or "claude-3-5-sonnet-latest"
        self.timeout = timeout

    def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Dict[str, Any]:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 4096,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise AgentExecutionError(
                    message=f"Anthropic API error ({resp.status_code}): {resp.text[:300]}",
                    error_category="LLM_PROVIDER_ERROR",
                )
            text = resp.json()["content"][0]["text"]
            return _extract_json_block(text)


class LocalDevProvider(BaseLLMProvider):
    """Explicit local development mode when no external LLM API key is configured.

    Agents detect `provider.is_local_dev` and run deterministic AST/code-grounded
    synthesis while visibly labeling every produced artifact with `generation_mode='local_dev'`.
    """

    provider_name = "local_dev"

    def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Dict[str, Any]:
        raise AgentExecutionError(
            message="LocalDevProvider should be handled via explicit local_dev agent strategy.",
            error_category="LOCAL_DEV_DIRECT_CALL",
        )


def build_llm_provider(settings: Optional[Settings] = None) -> BaseLLMProvider:
    cfg = settings or get_settings()
    if cfg.llm_provider == "openai" and cfg.openai_api_key:
        return OpenAIProvider(
            api_key=cfg.openai_api_key,
            model=cfg.llm_model,
            base_url=cfg.llm_base_url,
            timeout=cfg.llm_timeout_seconds,
        )
    if cfg.llm_provider == "gemini" and cfg.effective_gemini_api_key:
        return GeminiProvider(
            api_key=cfg.effective_gemini_api_key,
            model=cfg.llm_model,
            timeout=cfg.llm_timeout_seconds,
        )
    if cfg.llm_provider == "anthropic" and cfg.anthropic_api_key:
        return AnthropicProvider(
            api_key=cfg.anthropic_api_key,
            model=cfg.llm_model,
            timeout=cfg.llm_timeout_seconds,
        )
    if cfg.llm_provider != "local_dev":
        logger.warning(
            "Configured LLM provider lacks API key; falling back to explicit local_dev mode.",
            extra={"extra_fields": {"configured_provider": cfg.llm_provider}},
        )
    return LocalDevProvider()
