"""LLM client abstraction.

Two implementations:

* :class:`OpenAIClient` — real OpenAI-compatible chat completions.
* :class:`MockClient` — deterministic, offline output used by tests, ``--dry-run``
  and ``SERVICEATLAS_LLM=mock``. It echoes back valid source IDs so the citation
  pipeline can be exercised without a network call.
"""

from __future__ import annotations

import re
from typing import Protocol

from serviceatlas.config import Config


class LLMError(RuntimeError):
    """Raised when the LLM layer cannot fulfil a request."""


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class OpenAIClient:
    """Thin wrapper over the OpenAI-compatible chat completions API."""

    def __init__(self, config: Config):
        if not config.api_key:
            raise LLMError(
                "No OPENAI_API_KEY found. Set it, or run with SERVICEATLAS_LLM=mock "
                "(or --dry-run) to generate deterministic placeholder output."
            )
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise LLMError(
                "The 'openai' package is required for live generation. "
                "Install it with: pip install openai"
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
        except Exception as exc:  # pragma: no cover - network/runtime guard
            raise LLMError(f"LLM request failed: {exc}") from exc
        return resp.choices[0].message.content or ""


_SOURCE_ID_RE = re.compile(r"\[S\d+\]")


class MockClient:
    """Deterministic offline client.

    Produces structured placeholder text and cites the first couple of source
    IDs present in the prompt, so citation validation succeeds end-to-end.
    """

    def complete(self, system: str, user: str) -> str:
        ids = _SOURCE_ID_RE.findall(user)
        cited = " ".join(dict.fromkeys(ids[:2])) or "(no sources provided)"
        return (
            "_(mock output — generated without an LLM)_\n\n"
            "This section was produced by ServiceAtlas's deterministic mock client. "
            "Run with a real `OPENAI_API_KEY` for substantive analysis.\n\n"
            f"Key evidence references: {cited}\n\n"
            "Uncertainty: this is placeholder content; treat all claims as unverified."
        )


def get_client(config: Config, dry_run: bool = False) -> LLMClient:
    """Pick the appropriate client based on config + flags."""
    if dry_run or config.use_mock:
        return MockClient()
    return OpenAIClient(config)
