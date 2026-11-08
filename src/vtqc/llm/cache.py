"""On-disk deterministic cache for LLM responses."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from vtqc.models import LLMVerdict


class LLMCache:
    """Stores and retrieves serialized verdicts to avoid duplicate API calls."""

    def __init__(self, cache_dir: Path | str = ".vtqc_cache") -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _compute_key(self, window_summary: dict[str, Any], prompt_version: str, model: str) -> str:
        payload = json.dumps(
            {"window": window_summary, "prompt": prompt_version, "model": model},
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(
        self, window_summary: dict[str, Any], prompt_version: str, model: str
    ) -> tuple[LLMVerdict, dict[str, Any]] | None:
        key = self._compute_key(window_summary, prompt_version, model)
        cache_file = self.cache_dir / f"{key}.json"
        if not cache_file.exists():
            return None

        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            verdict = LLMVerdict(**data["verdict"])
            meta = data["metadata"]
            meta["cached"] = True
            return verdict, meta
        except Exception:
            return None

    def set(
        self,
        window_summary: dict[str, Any],
        prompt_version: str,
        model: str,
        verdict: LLMVerdict,
        metadata: dict[str, Any],
    ) -> None:
        key = self._compute_key(window_summary, prompt_version, model)
        cache_file = self.cache_dir / f"{key}.json"
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(
                    {"verdict": verdict.model_dump(), "metadata": metadata},
                    f,
                    indent=2,
                )
        except Exception:
            pass
