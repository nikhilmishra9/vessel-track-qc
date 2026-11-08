"""Unit tests for LLM provider factory and mock client."""

import pytest
from vtqc.errors import LLMError
from vtqc.llm.anthropic_client import AnthropicLLMClient
from vtqc.llm.client import create_llm_client
from vtqc.llm.gemini_client import GeminiLLMClient, _parse_verdict_json
from vtqc.llm.mock_client import MockLLMClient
from vtqc.llm.openai_client import OpenAILLMClient


def test_create_gemini_client() -> None:
    client = create_llm_client("gemini")
    assert isinstance(client, GeminiLLMClient)
    assert client.model == "gemini-2.5-flash"


def test_create_claude_client() -> None:
    client = create_llm_client("claude")
    assert isinstance(client, AnthropicLLMClient)
    assert client.model == "claude-sonnet-5-5"


def test_create_gpt_client() -> None:
    client = create_llm_client("gpt")
    assert isinstance(client, OpenAILLMClient)
    assert client.model == "gpt-4o-mini"


def test_create_mock_client() -> None:
    client = create_llm_client("mock")
    assert isinstance(client, MockLLMClient)


def test_invalid_provider_raises() -> None:
    with pytest.raises(LLMError, match="Unsupported LLM provider"):
        create_llm_client("unsupported-provider")


def test_gemini_legacy_labels_are_normalised() -> None:
    verdict = _parse_verdict_json(
        '''{
            "is_anomaly": false,
            "type": "circular_loop",
            "affected_point_indices": [],
            "confidence": 0.9,
            "reason": "A normal holding pattern.",
            "recommended_action": "keep",
            "evidence": []
        }'''
    )

    assert verdict.type.value == "circular_track"
    assert verdict.recommended_action.value == "ignore"
