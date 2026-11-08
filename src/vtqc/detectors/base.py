"""Base class and interface for deterministic detectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence
from vtqc.config import DetectConfig
from vtqc.models import DetectorHit, TrackPoint


class BaseDetector(ABC):
    """Abstract base detector."""

    name: str

    def __init__(self, config: DetectConfig) -> None:
        self.config = config

    @abstractmethod
    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        """Inspect a sequence of points for this voyage and return candidate hits."""
