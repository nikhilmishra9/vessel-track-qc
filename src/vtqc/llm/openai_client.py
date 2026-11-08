"""OpenAI (GPT) LLM client implementation with structured Pydantic outputs."""

from __future__ import annotations

import json
import os
import time
from typing import Any
from vtqc.errors import LLMError
from vtqc.llm.cache import LLMCache
from vtqc.models import LLMVerdict


class OpenAILLMClient:
    """Production LLM provider using OpenAI (GPT) API."""

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        cache: LLMCache | None = None,
        max_retries: int = 2,
    ) -> None:
        self.model = model
        self.cache = cache or LLMCache()
        self.max_retries = max_retries
        self.api_key = os.getenv("OPENAI_API_KEY")

    def triage_window(
        self,
        window_summary: dict[str, Any],
        system_prompt: str,
    ) -> tuple[LLMVerdict, dict[str, Any]]:
        if not self.api_key:
            raise LLMError("OPENAI_API_KEY environment variable is not set.")

        prompt_version = "v1"
        cached_result = self.cache.get(window_summary, prompt_version, self.model)
        if cached_result is not None:
            return cached_result

        import openai

        client = openai.OpenAI(api_key=self.api_key)
        user_content = json.dumps(window_summary, indent=2)

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                completion = client.beta.chat.completions.parse(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    response_format=LLMVerdict,
                    temperature=0.0,
                )

                verdict = completion.choices[0].message.parsed
                if verdict is None:
                    raise LLMError("OpenAI response could not be parsed into LLMVerdict.")

                in_tokens = completion.usage.prompt_tokens if completion.usage else 0
                out_tokens = completion.usage.completion_tokens if completion.usage else 0

                metadata = {
                    "model": self.model,
                    "provider": "openai",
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

        raise LLMError(f"Failed to triage window with OpenAI after {self.max_retries + 1} attempts: {last_err}")
