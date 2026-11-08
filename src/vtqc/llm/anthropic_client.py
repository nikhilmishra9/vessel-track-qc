"""Anthropic LLM client implementation with forced structured tool calling."""

from __future__ import annotations

import os
import time
from typing import Any
from vtqc.errors import LLMError
from vtqc.llm.cache import LLMCache
from vtqc.models import LLMVerdict

VERDICT_TOOL_SCHEMA: dict[str, Any] = {
    "name": "submit_verdict",
    "description": "Submit maritime data-quality anomaly verdict for the suspicious window.",
    "input_schema": {
        "type": "object",
        "properties": {
            "is_anomaly": {"type": "boolean"},
            "type": {
                "type": "string",
                "enum": [
                    "position_jump",
                    "frozen_gps",
                    "swapped_coords",
                    "gap",
                    "noise",
                    "low_precision",
                    "land_position",
                    "replayed_block",
                    "oscillation",
                    "circular_track",
                    "timestamp_shift",
                    "conflicting_duplicate",
                    "plausible_behaviour",
                    "unknown",
                ],
            },
            "affected_point_indices": {
                "type": "array",
                "items": {"type": "integer"},
            },
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "reason": {"type": "string"},
            "recommended_action": {
                "type": "string",
                "enum": [
                    "drop_points",
                    "interpolate",
                    "swap_back",
                    "shift_time",
                    "annotate_gap",
                    "review",
                    "ignore",
                ],
            },
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "metric": {"type": "string"},
                        "value": {"type": "number"},
                    },
                    "required": ["metric", "value"],
                },
            },
        },
        "required": [
            "is_anomaly",
            "type",
            "affected_point_indices",
            "confidence",
            "reason",
            "recommended_action",
        ],
    },
}


class AnthropicLLMClient:
    """Production LLM provider using Anthropic API."""

    def __init__(
        self,
        model: str = "claude-sonnet-5-5",
        cache: LLMCache | None = None,
        max_retries: int = 2,
    ) -> None:
        self.model = model
        self.cache = cache or LLMCache()
        self.max_retries = max_retries
        self.api_key = os.getenv("ANTHROPIC_API_KEY")

    def triage_window(
        self,
        window_summary: dict[str, Any],
        system_prompt: str,
    ) -> tuple[LLMVerdict, dict[str, Any]]:
        if not self.api_key:
            raise LLMError("ANTHROPIC_API_KEY environment variable is not set.")

        # Check cache
        prompt_version = "v1"
        cached_result = self.cache.get(window_summary, prompt_version, self.model)
        if cached_result is not None:
            return cached_result

        import anthropic  # lazy import

        client = anthropic.Anthropic(api_key=self.api_key)

        import json

        user_content = json.dumps(window_summary, indent=2)

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = client.messages.create(
                    model=self.model,
                    max_tokens=1024,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_content}],
                    tools=[VERDICT_TOOL_SCHEMA],  # type: ignore[arg-type]
                    tool_choice={"type": "tool", "name": "submit_verdict"},
                )

                tool_use_block = next((b for b in response.content if b.type == "tool_use"), None)
                if not tool_use_block:
                    raise LLMError("LLM response did not contain required submit_verdict tool call.")

                tool_input = tool_use_block.input
                verdict = LLMVerdict(**tool_input)  # type: ignore[arg-type]

                metadata = {
                    "model": self.model,
                    "provider": "anthropic",
                    "cached": False,
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                }

                # Store in cache
                self.cache.set(window_summary, prompt_version, self.model, verdict, metadata)
                return verdict, metadata
            except Exception as e:
                last_err = e
                if attempt < self.max_retries:
                    time.sleep(2**attempt)

        raise LLMError(f"Failed to triage window after {self.max_retries + 1} attempts: {last_err}")
