"""Optional language model, reached through an OpenAI-compatible API.

Without ``OPENAI_API_KEY`` there is no client, and every command limits itself
to what it can find without one.
"""

from __future__ import annotations

from typing import Protocol

from serviceatlas.config import Config


class LLMError(RuntimeError):
    """Raised when the LLM layer cannot fulfil a request."""


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class OpenAIClient:
    """Thin wrapper over the OpenAI-compatible chat completions API."""

    def __init__(self, config: Config):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LLMError(
                "OPENAI_API_KEY is set, but the 'openai' package is not installed. "
                "Install serviceatlas with the 'llm' extra, or set SERVICEATLAS_LLM=off."
            ) from exc

        kwargs: dict = {"api_key": config.api_key}
        if config.base_url:
            kwargs["base_url"] = config.base_url
        self._client = OpenAI(**kwargs)
        self._model = config.model
        self._temperature = config.temperature

    def complete(self, system: str, user: str) -> str:
        try:
            resp = self._client.chat.completions.create(
                model=self._model,
                temperature=self._temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
        except Exception as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        return resp.choices[0].message.content or ""


def get_client(config: Config) -> LLMClient | None:
    """The configured model, or ``None`` when there is none."""
    if not config.api_key or config.llm_off:
        return None
    return OpenAIClient(config)
