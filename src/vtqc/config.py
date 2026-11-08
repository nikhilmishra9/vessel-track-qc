"""Configuration models and loader for vtqc."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
import yaml
from pydantic import BaseModel, Field


def load_dotenv_if_present() -> None:
    """Load key-value pairs from .env into os.environ if not already set."""
    for p in (Path(".env"), Path.cwd() / ".env"):
        if p.exists() and p.is_file():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        clean_line = line.strip()
                        if clean_line and not clean_line.startswith("#") and "=" in clean_line:
                            k, v = clean_line.split("=", 1)
                            key = k.strip()
                            val = v.strip().strip("'\"")
                            if key and key not in os.environ and val:
                                os.environ[key] = val
                break
            except Exception:
                pass


class InputConfig(BaseModel):
    sheet: int | str = 0
    assume_timezone: str = "UTC"
    dayfirst: str = "auto"  # "auto" | "true" | "false"


class CleanConfig(BaseModel):
    voyage_pattern: str = "VY-{year}-{seq:04d}"
    sentinel_values: list[float] = Field(default_factory=lambda: [999.0, -999.0, 9999.0, -9999.0])
    infer_blank_voyage: bool = True


class SegmentConfig(BaseModel):
    gap_factor: float = 5.0
    min_gap_s: float = 120.0
    stationary_kn: float = 0.5
    manoeuvring_kn: float = 5.0


class DetectConfig(BaseModel):
    max_speed_kn: float = 30.0
    hard_speed_kn: float = 60.0
    return_tol_km: float = 2.0
    gap_factor: float = 5.0
    min_gap_s: float = 120.0
    frozen_min_points: int = 5
    frozen_min_minutes: float = 10.0
    frozen_min_speed_kn: float = 3.0
    noise_sigma_k: float = 4.0
    precision_min_points: int = 20
    land_check: bool = True
    land_buffer_km: float = 3.0
    replay_min_points: int = 15
    osc_min_m: float = 800.0
    osc_min_points: int = 6
    circle_max_km: float = 3.0
    dup_conflict_m: float = 50.0
    merge_gap_points: int = 20
    context_pad_points: int = 15


class LLMConfig(BaseModel):
    enabled: bool = True
    provider: str = "gemini"  # "gemini" | "claude" | "gpt"
    model: str = "gemini-2.5-flash"
    max_concurrency: int = 4
    max_windows: int = 500
    max_retries: int = 2
    cache_dir: str = ".vtqc_cache"
    confidence_floor: float = 0.6


class ResolveConfig(BaseModel):
    review_policy: str = "exclude"  # "exclude" | "include_flagged"
    interpolate_gaps: bool = False
    keep_low_precision: bool = False


class VTQCConfig(BaseModel):
    input: InputConfig = Field(default_factory=InputConfig)
    clean: CleanConfig = Field(default_factory=CleanConfig)
    segment: SegmentConfig = Field(default_factory=SegmentConfig)
    detect: DetectConfig = Field(default_factory=DetectConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    resolve: ResolveConfig = Field(default_factory=ResolveConfig)

    @classmethod
    def load(cls, config_path: Path | str | None = None) -> VTQCConfig:
        """Load configuration from a path or default package resources."""
        load_dotenv_if_present()
        data: dict[str, Any] = {}
        default_res = Path(__file__).parent / "resources" / "default_config.yaml"
        if default_res.exists():
            with open(default_res, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
                if loaded:
                    data.update(loaded)

        if config_path:
            p = Path(config_path)
            if p.exists():
                with open(p, "r", encoding="utf-8") as f:
                    user_conf = yaml.safe_load(f)
                    if user_conf:
                        data.update(user_conf)

        return cls(**data)
