"""Slow tests calling real LLM APIs (deselected by default in CI)."""

import os
import pytest
from vtqc.llm.anthropic_client import AnthropicLLMClient
from vtqc.llm.gemini_client import GeminiLLMClient
from vtqc.models import AnomalyType

MOCK_SUMMARY = {
    "voyage_id": "VY-TEST",
    "window_id": "W-001",
    "point_ids": [101, 102, 103],
    "detectors_fired": ["D01_position_jump"],
    "detector_evidence": {"implied_speed_kn": 400.0},
    "points": [
        {"point_id": 101, "t_offset_s": 0, "lat": 52.0, "lon": 4.0, "implied_speed_kn": 12.0},
        {"point_id": 102, "t_offset_s": 30, "lat": 54.0, "lon": 4.0, "implied_speed_kn": 400.0},
        {"point_id": 103, "t_offset_s": 60, "lat": 52.01, "lon": 4.01, "implied_speed_kn": 395.0},
    ],
}


@pytest.mark.slow
def test_real_gemini_api_call() -> None:
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        pytest.skip("GEMINI_API_KEY / GOOGLE_API_KEY not set")

    client = GeminiLLMClient(model="gemini-2.5-flash")
    verdict, meta = client.triage_window(MOCK_SUMMARY, "You are a maritime data quality analyst.")
    assert verdict.is_anomaly is True
    assert verdict.type in (AnomalyType.POSITION_JUMP, AnomalyType.UNKNOWN)
    assert meta["provider"] == "gemini"


@pytest.mark.slow
def test_real_anthropic_api_call() -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        pytest.skip("ANTHROPIC_API_KEY not set")

    client = AnthropicLLMClient(model="claude-sonnet-5-5")
    verdict, meta = client.triage_window(MOCK_SUMMARY, "You are a maritime data quality analyst.")
    assert verdict.is_anomaly is True
    assert verdict.type in (AnomalyType.POSITION_JUMP, AnomalyType.UNKNOWN)
    assert meta["provider"] == "anthropic"
