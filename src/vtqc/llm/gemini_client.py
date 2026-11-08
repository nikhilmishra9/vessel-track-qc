"""Google Gemini LLM client implementation with structured JSON outputs."""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import time
from typing import Any
from vtqc.errors import LLMError
from vtqc.llm.cache import LLMCache
from vtqc.models import LLMVerdict

# Hard timeout for a single Gemini API call. If the network is slow or the
# model is busy, we give up after this many seconds and retry (or fail).
_CALL_TIMEOUT_S = 90

# JSON schema description embedded in the system prompt so the model knows
# exactly what fields to return.  It must remain in lockstep with
# ``LLMVerdict``: this provider cannot use response_schema on every API tier.
_VERDICT_SCHEMA_DESCRIPTION = """
Return ONLY a JSON object with these exact fields (no extra keys):
{
  "is_anomaly": <boolean>,
  "type": <one of: "position_jump", "frozen_gps", "swapped_coords", "gap", "noise",
           "low_precision", "land_position", "replayed_block", "oscillation", "circular_track",
           "timestamp_shift", "conflicting_duplicate", "plausible_behaviour", "unknown">,
  "affected_point_indices": [<list of point_id values from the window's points array>],
  "confidence": <float between 0.0 and 1.0>,
  "reason": "<one-sentence explanation>",
  "recommended_action": <one of: "drop_points", "interpolate", "swap_back", "shift_time",
                           "annotate_gap", "review", "ignore">,
  "evidence": [{"metric": "<name>", "value": <number>}]
}
"""

# Gemini can occasionally follow wording from an older prompt that used these
# labels.  They have unambiguous equivalents in the current public schema, so
# normalise only these known legacy values before strict Pydantic validation.
_LEGACY_TYPE_ALIASES = {
    "frozen_signal": "frozen_gps",
    "noise_cluster": "noise",
    "land_crossing": "land_position",
    "replay": "replayed_block",
    "circular_loop": "circular_track",
    "speed_violation": "position_jump",
    "other": "unknown",
}
_LEGACY_ACTION_ALIASES = {
    "drop": "drop_points",
    "flag": "review",
    "keep": "ignore",
}


def _clean_json_text(text: str) -> str:
    """Strip markdown code fences if present."""
    clean = text.strip()
    if clean.startswith("```"):
        clean = re.sub(r"^```(?:json)?\n?", "", clean)
        clean = re.sub(r"\n?```$", "", clean)
    return clean.strip()


def _parse_verdict_json(text: str) -> LLMVerdict:
    """Parse a Gemini JSON response into the canonical verdict schema."""
    payload = json.loads(_clean_json_text(text))
    if not isinstance(payload, dict):
        raise LLMError("Gemini response must be a JSON object.")

    response_type = payload.get("type")
    if isinstance(response_type, str):
        payload["type"] = _LEGACY_TYPE_ALIASES.get(response_type, response_type)

    action = payload.get("recommended_action")
    if isinstance(action, str):
        payload["recommended_action"] = _LEGACY_ACTION_ALIASES.get(action, action)

    return LLMVerdict.model_validate(payload)


def _call_with_timeout(fn: Any, timeout_s: float) -> Any:
    """Run *fn* in a thread with a hard wall-clock timeout.

    Raises ``LLMError`` if the call exceeds *timeout_s* seconds.
    Any exception raised inside *fn* is re-raised as-is.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(fn)
        try:
            return future.result(timeout=timeout_s)
        except concurrent.futures.TimeoutError:
            raise LLMError(
                f"Gemini API call timed out after {timeout_s:.0f}s — "
                "check your network or try again later."
            )


class GeminiLLMClient:
    """Production LLM provider using Google Gemini API."""

    def __init__(
        self,
        model: str = "gemini-2.5-flash",
        cache: LLMCache | None = None,
        max_retries: int = 2,
        request_timeout_s: float = _CALL_TIMEOUT_S,
    ) -> None:
        self.model = model
        self.cache = cache or LLMCache()
        self.max_retries = max_retries
        self.request_timeout_s = request_timeout_s
        self.api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

    def triage_window(
        self,
        window_summary: dict[str, Any],
        system_prompt: str,
    ) -> tuple[LLMVerdict, dict[str, Any]]:
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable is not set.")

        prompt_version = "v1"
        cached_result = self.cache.get(window_summary, prompt_version, self.model)
        if cached_result is not None:
            return cached_result

        # Embed the schema description in the system prompt so Gemini knows
        # what fields to return without needing response_schema (which causes
        # "additionalProperties" rejections on non-Enterprise API keys).
        enriched_system = system_prompt + "\n\n" + _VERDICT_SCHEMA_DESCRIPTION

        user_content = (
            "Analyze this candidate track window and return your verdict as valid JSON:\n"
            + json.dumps(window_summary, indent=2)
        )

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                # 1. Try google-genai (new unified SDK)
                try:
                    from google import genai
                    from google.genai import types

                    client = genai.Client(api_key=self.api_key)

                    def _do_call() -> Any:
                        return client.models.generate_content(
                            model=self.model,
                            contents=user_content,
                            config=types.GenerateContentConfig(
                                system_instruction=enriched_system,
                                response_mime_type="application/json",
                                temperature=0.0,
                            ),
                        )

                    response = _call_with_timeout(_do_call, self.request_timeout_s)

                    raw_text = response.text or ""
                    verdict = _parse_verdict_json(raw_text)

                    in_tokens = (
                        response.usage_metadata.prompt_token_count
                        if response.usage_metadata and response.usage_metadata.prompt_token_count
                        else 0
                    )
                    out_tokens = (
                        response.usage_metadata.candidates_token_count
                        if response.usage_metadata and response.usage_metadata.candidates_token_count
                        else 0
                    )

                except ImportError:
                    # 2. Fallback to google-generativeai legacy SDK
                    import google.generativeai as legacy_genai

                    legacy_genai.configure(api_key=self.api_key)
                    gen_model = legacy_genai.GenerativeModel(
                        model_name=self.model,
                        system_instruction=enriched_system,
                        generation_config={
                            "response_mime_type": "application/json",
                            "temperature": 0.0,
                        },
                    )

                    def _do_legacy_call() -> Any:
                        return gen_model.generate_content(user_content)

                    response = _call_with_timeout(_do_legacy_call, self.request_timeout_s)
                    raw_text = response.text or ""
                    verdict = _parse_verdict_json(raw_text)

                    in_tokens = (
                        response.usage_metadata.prompt_token_count
                        if hasattr(response, "usage_metadata") and response.usage_metadata
                        else 0
                    )
                    out_tokens = (
                        response.usage_metadata.candidates_token_count
                        if hasattr(response, "usage_metadata") and response.usage_metadata
                        else 0
                    )

                metadata = {
                    "model": self.model,
                    "provider": "gemini",
                    "cached": False,
                    "input_tokens": in_tokens,
                    "output_tokens": out_tokens,
                }

                self.cache.set(window_summary, prompt_version, self.model, verdict, metadata)
                return verdict, metadata

            except Exception as e:
                last_err = e
                if attempt < self.max_retries:
                    time.sleep(2**attempt)

        raise LLMError(f"Failed to triage window with Gemini after {self.max_retries + 1} attempts: {last_err}")
