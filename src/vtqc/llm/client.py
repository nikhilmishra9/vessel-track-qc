"""LLM Client interface definition and provider factory."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol
from vtqc.errors import LLMError
from vtqc.models import LLMVerdict

if TYPE_CHECKING:
    from vtqc.llm.cache import LLMCache


class LLMClient(Protocol):
    """Protocol for LLM triage providers."""

    def triage_window(
        self,
        window_summary: dict[str, Any],
        system_prompt: str,
    ) -> tuple[LLMVerdict, dict[str, Any]]:
        """Submit a window context summary for anomaly triage.

        Returns:
            (verdict, metadata_dict_including_tokens_and_model)
        """
        ...


def create_llm_client(
    provider: str = "gemini",
    model: str | None = None,
    cache: LLMCache | None = None,
    max_retries: int = 2,
) -> LLMClient:
    """Instantiate the requested LLM client provider."""
    prov = provider.lower().strip()

    if prov in ("gemini", "google"):
        from vtqc.llm.gemini_client import GeminiLLMClient

        return GeminiLLMClient(
            model=model or "gemini-2.5-flash",
            cache=cache,
            max_retries=max_retries,
        )
    elif prov in ("claude", "anthropic"):
        from vtqc.llm.anthropic_client import AnthropicLLMClient

        return AnthropicLLMClient(
            model=model or "claude-sonnet-5-5",
            cache=cache,
            max_retries=max_retries,
        )
    elif prov in ("gpt", "openai"):
        from vtqc.llm.openai_client import OpenAILLMClient

        return OpenAILLMClient(
            model=model or "gpt-4o-mini",
            cache=cache,
            max_retries=max_retries,
        )
    elif prov in ("mock", "none", "rules"):
        from vtqc.llm.mock_client import MockLLMClient

        return MockLLMClient(model=model or "mock-model")
    else:
        raise LLMError(f"Unsupported LLM provider: '{provider}'. Supported providers: gemini, claude, gpt")
